"""Offline, incremental paper experiments over frozen Fleet65 opportunities."""
from collections import defaultdict, Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import argparse
import csv
import json
import math
from statistics import median

import numpy as np
import pandas as pd
from orbit import fleet65 as fleet
from orbit.selector65 import dt, replay, load
from orbit.committee65 import enabled_rule_ids, load_strategy_profile

def count_votes(snapshot,active_rules=None):
    """One vote per legacy rule; conflicting timeframe votes abstain."""
    rules = defaultdict(list)
    for frame in snapshot["frames"].values():
        for key, value in frame["votes"].items():
            if key.startswith("legacy:"):
                rules[key].append(value)
    if len(rules) != 50:
        raise ValueError("Expected the full 50 original proxy rules")
    roster=set(rules) if active_rules is None else {"legacy:"+k for k in enabled_rule_ids(active_rules)}
    unique = [next(iter(seq)) if len(seq := {v for v in signs if v}) == 1 else 0
              for k,signs in rules.items() if k in roster]
    return dict(long=unique.count(1), short=unique.count(-1), abstain=unique.count(0))

def quorum(v, side, mode):
    n = v["long"] if side > 0 else v["short"]
    active = v["long"] + v["short"]
    return n >= math.ceil(.7*(active+v["abstain"])) if mode == "strict" else active >= 20 and 10*n >= 7*active

def zone_pick(plans, *, structural=False, entry_tol=.0025, target_tol=.004):
    """Find a compact entry/target cluster with support across >=2 timeframes.
    Retain a coherent existing tuple, not a synthetic mix of unrelated levels.
    """
    p = [x for x in plans if x["qualified"]]
    def levels(x):
        entry = 1 + x["offset"]
        return entry, entry*(1+x["direction"]*x["risk_frac"]*x["rr"])
    groups = []
    for center in p:
        e, t = levels(center)
        cluster = [x for x in p if x["entry_type"]==center["entry_type"]
                   and abs(levels(x)[0]-e)<=entry_tol/2 and abs(levels(x)[1]-t)<=target_tol/2]
        tf_count=len({x["tf"] for x in cluster})
        eligible=[x for x in cluster if not structural or x["stop_basis"]=="STRUCTURE"]
        if tf_count<2 or not eligible:
            continue
        anchors = (median([levels(x)[0] for x in cluster]), median([levels(x)[1] for x in cluster]))
        # Distance breaks ties in quality, never invents a price.
        winner = min(eligible,key=lambda x:(-x["quality"],sum(abs(a-b) for a,b in zip(levels(x),anchors)),x["id"]))
        groups.append((-tf_count,-winner["quality"],winner["id"],winner,cluster))
    if not groups:
        return None
    _,_,_,winner,cluster=min(groups,key=lambda row:row[:3])
    levels_=[levels(x) for x in cluster]
    return dict(plan=winner, support_tfs=sorted({x["tf"] for x in cluster}),
                entry_zone=[min(x[0] for x in levels_),max(x[0] for x in levels_)],
                target_zone=[min(x[1] for x in levels_),max(x[1] for x in levels_)])

def context_metrics(x, btc, t):
    i=x.index.get_loc(t)
    w=x.iloc[i-1440:i]
    a=np.log(x[4].iloc[i-241:i].to_numpy())[::5]
    j=btc.index.get_loc(t)
    b=np.log(btc[4].iloc[j-241:j].to_numpy())[::5]
    ar, br=np.diff(a),np.diff(b)
    corr=None if ar.std()==0 or br.std()==0 else float(np.corrcoef(ar,br)[0,1])
    return dict(prior_quote_volume=float(w[7].sum()),reference_close=float(w[4].iloc[-1]),btc_ret_4h=float(np.expm1(b[-1]-b[0])),
                btc_corr_5m_4h=corr)

def structure_at_planned_entry(plan,frame,ref,side):
    if plan["stop_basis"]!="STRUCTURE":
        return False
    bound=(frame["low"]-.15*frame["atr"])/ref if side==1 else (frame["high"]+.15*frame["atr"])/ref
    return (1+plan["offset"])*(1-side*plan["risk_frac"])*side <= bound*side

def zone_outcome(x,t,plan,snap,coin,end):
    outcome = fleet.prepare_trade(x,t,plan,snap,{"symbol":coin,"status":"JUDGE_PASS","opinions":[]},"COUNCIL")
    filled=bool(outcome["filled"])
    release=dt(outcome["exit_time"]) if filled else t.to_pydatetime()+pd.Timedelta(minutes=plan["wait"]).to_pytimedelta()
    return dict(t=t.to_pydatetime(),symbol=coin,id=plan["id"],plan=plan,release=release,filled=filled,
                net=outcome["net"],risk=plan["risk_frac"]+fleet.FEE,outcome=outcome,
                frames=snap["aligned_frames"],libraries=snap["aligned_libraries"])

def per_coin(args):
    root,coin,tick,start,end,opportunities,active_rules=args
    x=fleet.read_archive(root,coin,end)
    btc=x if coin=="BTC" else fleet.read_archive(root,"BTC",end)
    series=fleet.rule_series(x,btc,coin,tick)
    result=[]
    strict_scan=[]
    strict_trades=[]
    for day in pd.date_range(start,end-pd.Timedelta(days=1),freq="D"):
        # The caller sets the global start on every coin, even when its first
        # baseline candidate occurs much later. Four-hour scan = legacy cadence.
        for hour in range(0,24,4):
            t=day+pd.Timedelta(hours=hour)
            snap=fleet.direction_snapshot(series,t)
            v=count_votes(snap,active_rules)
            side=1 if quorum(v,1,"strict") else -1 if quorum(v,-1,"strict") else 0
            strict_scan.append(dict(symbol=coin,t=t.isoformat(),**v))
            if not side: continue
            # Quorum determines direction. Recompute supporting frames for it.
            snap["direction"]=side
            snap["qualified"]=True
            snap["aligned_frames"]=sum(f["side"]==side for f in snap["frames"].values())
            snap["aligned_libraries"]=sum(sum(f["by_library"][k]["vote"]==side for f in snap["frames"].values())>=2 for k in ("legacy","mentor","video"))
            ref=float(x.iloc[x.index.get_loc(t)-1][4])
            rated=fleet.evaluate_candidates(fleet.proposals(snap,ref,tick,window=(24-hour)*60),fleet.history_paths(x,t))
            z=zone_pick([p for p in rated if structure_at_planned_entry(p,snap["frames"][p["tf"]],ref,side)],structural=True)
            if z: strict_trades.append(zone_outcome(x,t,z["plan"],snap,coin,end))
    for orig in opportunities:
        t=pd.Timestamp(orig["t"])
        snap=fleet.direction_snapshot(series,t)
        side=int(orig["plan"]["direction"])
        # Preserve baseline direction to isolate the experimental filter.
        direction_agrees=side==snap["direction"] and snap["qualified"]
        v=count_votes(snap,active_rules)
        groups={}
        if direction_agrees:
            ref=float(x.iloc[x.index.get_loc(t)-1][4])
            paths=fleet.history_paths(x,t)
            proposals=fleet.proposals(snap,ref,tick,window=(24-t.hour)*60)
            for p in proposals:
                p["structural_anchor"]=structure_at_planned_entry(p,snap["frames"][p["tf"]],ref,side)
            rated=fleet.evaluate_candidates(proposals,paths)
            for name,struct in [("zones",False),("zones_structure",True)]:
                pool=[p for p in rated if not struct or p.get("structural_anchor",False)]
                z=zone_pick(pool,structural=struct)
                if z:
                    groups[name]=zone_outcome(x,t,z["plan"],snap,coin,end)
                    groups[name]["zone"]={k:v for k,v in z.items() if k!="plan"}
        result.append(dict(key=(orig["t"],coin,orig["id"]),strict=direction_agrees and quorum(v,side,"strict"),
                           active=direction_agrees and quorum(v,side,"active"),votes=v,context=context_metrics(x,btc,t),
                           zones=groups))
    return result,strict_scan,strict_trades

def macro_near(t,events):
    # Scheduled future events may be known today, but retrospective
    # confirmation alone cannot establish point-in-time availability.
    for e in events:
        if e.get("confirmed_scheduled") is not True or e.get("scope")!="market":
            continue
        try:
            if dt(e["known_by_utc"])<=t and abs((t-dt(e["event_utc"])).total_seconds())<=3600:
                return True
        except (KeyError,ValueError,TypeError,AttributeError):
            continue
    return False

def event_conflict(r,events):
    # Replay only events with published timestamps on/before decision and
    # explicit symbol matching; no inference that missing events are neutral.
    return any(e.get("scope")=="symbol" and r["symbol"] in e.get("symbols",[])
               and e.get("known_by_utc") and dt(e["known_by_utc"])<=r["t"]
               and 0<=(r["t"]-dt(e["event_utc"])).total_seconds()<=4*3600
               for e in events)

def with_context(r, meta, events, mode):
    c=meta["context"]
    price_data=c["prior_quote_volume"]>=20_000_000
    btc_conflict=c["btc_corr_5m_4h"] is not None and c["btc_corr_5m_4h"]>=.6 and r["plan"]["direction"]*c["btc_ret_4h"]<-.0075
    if mode=="liquidity": return price_data
    if mode=="btc_liquidity": return price_data and not btc_conflict
    return price_data and not btc_conflict and not macro_near(r["t"],events) and not event_conflict(r,events)

def key(r): return r["t"],r["symbol"],r["id"]

def run(root,source,out,start,end,workers,event_path,active_rules=None):
    base=load(source,start,end)
    ticks=pd.read_csv(Path(root)/"orbit/universe100.csv").set_index("symbol").tick
    events=json.loads(Path(event_path).read_text()) if event_path else []
    by=defaultdict(list)
    for r in base:
        by[r["symbol"]].append(r)
    audit=[]; strict_scan=[]; strict_trades=[]
    coins=sorted({p.name.split("USDT-")[0] for p in (Path(root)/"minute_daily").glob("*-2026-12-01.zip")})
    with ProcessPoolExecutor(max_workers=workers) as pool:
        futures={pool.submit(per_coin,(root,s,float(ticks.get(s,1e-8)),pd.Timestamp(start),pd.Timestamp(end),by[s],active_rules)):s for s in coins}
        from concurrent.futures import as_completed
        for f in as_completed(futures):
            result,scans,qualified=f.result()
            audit+=result; strict_scan+=scans; strict_trades+=qualified
            print(futures[f],len(result),flush=True)
    meta={r["key"]:r for r in audit}
    quota="strict_35" if active_rules is None else "strict_profile_70"
    arms={"baseline":base,"strict_full_scan_zone_structure":strict_trades,quota:[r for r in base if meta[key(r)]["strict"]],
          "active_70_min20":[r for r in base if meta[key(r)]["active"]]}
    for name in ("zones","zones_structure"):
        arms[name]=[m["zones"][name] for m in audit if name in m["zones"]]
        arms[quota+"_"+name]=[m["zones"][name] for m in audit if m["strict"] and name in m["zones"]]
    for name in ("liquidity","btc_liquidity","sourced_events"):
        arms[name]=[r for r in base if with_context(r,meta[key(r)],events,name)]
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    risk_rule="validation_win"
    summary=[]; trades=[]
    for arm,rows in arms.items():
        metrics,selected,_=replay(rows,risk_rule,end)
        summary.append(dict(arm=arm,candidates=len(rows),**metrics))
        trades.extend(dict(arm=arm,**r) for r in selected)
    def save(name, items):
        with (out/name).open("w") as f:
            w=csv.DictWriter(f,fieldnames=items[0]);w.writeheader();w.writerows(items)
    save("summary.csv",summary)
    save("strict_scan.csv",sorted(strict_scan,key=lambda row:(row["t"],row["symbol"])))
    if trades:save("selected.csv",trades)
    with (out/"signals.jsonl").open("w") as f:
        for m in sorted(audit,key=lambda m:m["key"]):f.write(json.dumps(m,default=str,allow_nan=False)+"\n")
    report=dict(start=start.isoformat(),end_exclusive=end.isoformat(),opportunity_count=len(base),
                max_agree_direction=max((m["votes"]["long"] if b["plan"]["direction"]>0 else m["votes"]["short"])
                                        for b in base for m in [meta[key(b)]]),
                strict_full_windows=len(strict_scan),strict_full_max_votes=max(max(m["long"],m["short"]) for m in strict_scan),
                strict_full_required=math.ceil(.7*len(enabled_rule_ids(active_rules))),
                strict_full_quorum_passes=sum(quorum(m,1,"strict") or quorum(m,-1,"strict") for m in strict_scan),
                event_coverage=events,macro_matched_candidates=sum(macro_near(r['t'],events) for r in base),limits=["diagnostic ablations replay upstream-approved opportunities; strict_full_scan also scans every market/window independently",
                "existing Python proxies, not TradingView execution or LLM debate","entry/target cluster members are native timeframe proposals, not independent analyst votes",
                "volume proxy is not live depth; no comprehensive point-in-time unlock/news/mentions feed",
                "scheduled macro rows require known_by_utc; zero matches does not establish a tested macro filter"],
                results=summary)
    (out/"summary.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    print(json.dumps(report,indent=2,allow_nan=False))

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("archive","source","out","start","end"):p.add_argument("--"+k,required=True)
    p.add_argument("--workers",type=int,default=5)
    p.add_argument("--events")
    p.add_argument("--strategy-profile")
    a=p.parse_args()
    run(a.archive,a.source,a.out,dt(a.start),dt(a.end),a.workers,a.events,load_strategy_profile(a.strategy_profile) if a.strategy_profile else None)

