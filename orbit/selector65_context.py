"""Point-in-time external research inputs. No connector or trade execution."""
from collections import Counter
from pathlib import Path
import argparse
import json
import math

from orbit.selector65 import dt, load, replay
from orbit.selector65_experiment import macro_near, with_context

KINDS={"whale_flow","sniper_flow","pump_dump","buyback","coin_mention","news","unlock","liquidation_map"}
FRESH_MINUTES={"whale_flow":30,"sniper_flow":30,"pump_dump":30,"buyback":120,
               "coin_mention":120,"news":240,"unlock":1440,"liquidation_map":30}

def known_context(rows, *, symbol, decision, direction, planned_target=None):
    """Apply only as-known evidence; no source or no timely row = ABSTAIN."""
    hits={kind:[] for kind in KINDS}
    for row in rows:
        kind=row.get("kind")
        if kind not in KINDS or row.get("symbol")!=symbol or not row.get("source_id"):
            continue
        observed=dt(row["event_utc"])
        known=dt(row["known_by_utc"])
        if kind=="unlock":
            # A known scheduled event may be in the future. Never turn into LONG/SHORT.
            ok=known<=decision and abs((observed-decision).total_seconds())<=86400
        else:
            ok=observed<=known<=decision and (decision-observed).total_seconds()<=60*FRESH_MINUTES[kind]
        if ok:hits[kind].append((known,row))
    result={}
    for kind, found in sorted(hits.items()):
        if not found:
            result[kind]={"status":"ABSTAIN"}
            continue
        _,row=max(found,key=lambda x:x[0])
        fact={"status":"OBSERVED","source_id":row["source_id"],"known_by_utc":row["known_by_utc"],
              "event_utc":row["event_utc"],"high_impact_verified":row.get("high_impact_verified") is True,
              "evidence_group":row.get("evidence_group") or row["source_id"]}
        if kind in {"whale_flow","sniper_flow","pump_dump","buyback"} and row.get("side") in {-1,1}:
            fact["agrees_with_plan"]=row["side"]==direction
        if kind=="liquidation_map":
            levels=[float(p) for p in row.get("levels",[]) if isinstance(p,(int,float)) and math.isfinite(p) and p>0]
            if planned_target and levels:
                nearest=min(levels,key=lambda p:abs(p-planned_target))
                fact["nearest_level_to_target"]=nearest
                fact["target_distance_pct"]=100*abs(nearest/planned_target-1)
        result[kind]=fact
    return result

def admissible_flow(info):
    # Only explicit, tagged direction; similar/duplicated sources share a group.
    conflict={v["evidence_group"] for v in info.values() if v.get("agrees_with_plan") is False}
    return len(conflict)<2

def evaluate(source, signals, macro, external, out, start, end):
    baseline=load(source,start,end)
    events=json.loads(Path(macro).read_text())
    rows=[json.loads(l) for l in Path(external).read_text().splitlines() if l.strip()] if external else []
    context={}
    for line in Path(signals).open():
        m=json.loads(line)
        t,s,p=m["key"]
        context[dt(t),s,p]=m
    groups={"base":baseline,"macro_only":[],"liquidity_only":[],"btc_liquidity":[],"liquidity_btc_and_sourced":[],"external_conflict_veto":[],"seen_map_target_proximity":[],"verified_unlock_news_guard":[]}
    report=[]
    hit_count=Counter(); confirmed_risk_count=0
    for r in baseline:
        m=context[r["t"],r["symbol"],r["id"]]
        p=r["plan"]; ref=m["context"].get("reference_close")
        target=ref*(1+p["offset"])*(1+p["direction"]*p["rr"]*p["risk_frac"]) if ref else None
        info=known_context(rows,symbol=r["symbol"],decision=r["t"],direction=p["direction"],planned_target=target)
        high_risk=any(info[k].get("high_impact_verified") and
                      abs((r["t"]-dt(info[k]["event_utc"])).total_seconds())<=3600
                      for k in ("unlock","news"))
        confirmed_risk_count+=int(high_risk)
        if not high_risk:groups["verified_unlock_news_guard"].append(r)
        if admissible_flow(info):groups["external_conflict_veto"].append(r)
        if info["liquidation_map"].get("target_distance_pct",math.inf)<=.5:groups["seen_map_target_proximity"].append(r)
        # Unknown data never boosts a rank or fabricates a news veto.
        hit_count.update(k for k,v in info.items() if v["status"]=="OBSERVED")
        if not macro_near(r["t"],events):groups["macro_only"].append(r)
        for mode,name in [("liquidity","liquidity_only"),("btc_liquidity","btc_liquidity"),("sourced_events","liquidity_btc_and_sourced")]:
            if with_context(r,m,events,mode):groups[name].append(r)
        report.append(dict(t=r["t"].isoformat(),symbol=r["symbol"],plan=r["id"],liquidity=m["context"],
                           scheduled_macro_window=macro_near(r["t"],events),external=info))
    metrics=[]
    for name, rs in groups.items():
        if name=="macro_only" and not any(m["scheduled_macro_window"] for m in report):
            metrics.append(dict(arm=name,status="UNTESTED_NO_POINT_IN_TIME_MACRO_MATCHES"))
            continue
        if name=="verified_unlock_news_guard" and not confirmed_risk_count:
            metrics.append(dict(arm=name,status="UNTESTED_NO_VERIFIED_MATCHING_EVENTS"))
            continue
        if name=="external_conflict_veto" and not any(hit_count[k] for k in ("whale_flow","sniper_flow","pump_dump","buyback")):
            metrics.append(dict(arm=name,status="UNTESTED_NO_TIMESTAMPED_FLOW"))
            continue
        if name=="seen_map_target_proximity" and not hit_count["liquidation_map"]:
            metrics.append(dict(arm=name,status="UNTESTED_NO_TIMESTAMPED_MAP"))
            continue
        s,_,_=replay(rs,"validation_win",end);metrics.append(dict(arm=name,candidates=len(rs),**s))
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    (out/"context_summary.json").write_text(json.dumps(dict(results=metrics,coverage={k:hit_count[k] for k in sorted(KINDS)},external_rows=len(rows),
         event_coverage=events,macro_matched_candidates=sum(m['scheduled_macro_window'] for m in report),external_role="Timestamp-gated experimental flow veto and map proximity. No guaranteed price attraction.",macro_window_minutes=60),indent=2)+"\n")
    with (out/"context_audit.jsonl").open("w") as f:
        for m in report:f.write(json.dumps(m,allow_nan=False)+"\n")

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for key in ("source","signals","macro","out","start","end"):p.add_argument("--"+key,required=True)
    p.add_argument("--external")
    a=p.parse_args()
    evaluate(a.source,a.signals,a.macro,a.external,a.out,dt(a.start),dt(a.end))

