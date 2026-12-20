"""Controlled paper screen for the reversible 50-strategy electorate."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor, as_completed
import csv
import json
from pathlib import Path
import math

import numpy as np
import pandas as pd
from orbit import fleet65 as F
from orbit.committee65 import RULES

REF_START=pd.Timestamp("2026-11-10T00:00Z")
SPLIT=pd.Timestamp("2026-11-20T00:00Z")
SELECTION_END=pd.Timestamp("2026-12-01T00:00Z")
REFERENCE_END=pd.Timestamp("2026-12-20T00:00Z")
COST=F.FEE
PROTOCOLS=("fixed","atr")
MIN_TRADES=25
MIN_DAYS=5
MIN_COIN_GROUPS=5
# Independent exit/frequency methodology, same calendar by design can overlap:
# January–August fit-only parameter selection; September–November single H1
# validation. >=5 coins, both sides, >=100 outcomes, >=70% negative eligible
# profiles and weighted mean <= -.10R in matched Fleet19 and all 92 universe.
H1_CORROBORATION=frozenset(("DR","btc_divergence","buy_sell_v1","failed_break",
    "momentum_1h","ob_inside","orbit_revert","pinbar","tape","ten_3_bars3"))

def conservative_exclusions(rules):
    return {r["strategy"]: "negative_in_current_screen_and_historical_H1"
            for r in rules if r["strategy"] in H1_CORROBORATION and r["status"]=="disabled_repeated_negative"}


def legacy_series(x,btc,coin,tick):
    frames=F.frames_for(x)
    bf=frames if coin=="BTC" else F.frames_for(btc)
    ctx=(F.native_series(F.arr(frames[60]),60),F.native_series(F.arr(frames[240]),240),
         F.native_series(F.arr(bf[60]),60))
    out={}
    for tf in F.TF:
        z=frames[tf]
        delta=2*z[10].values/np.maximum(z[7].values,1e-12)-1
        ballots,_=F.fifty(F.arr(z),tick,coin,F.arr(bf[tf]),delta,ctx,tf)
        if set(ballots)!=set(RULES):raise ValueError("Expected 50 legacy rules")
        out[tf]=(z.index,ballots)
    return out

def pooled_votes(series,t):
    ballots=defaultdict(set)
    for tf,(index, signals) in series.items():
        i=index.searchsorted(t-pd.Timedelta(minutes=tf),side="right")-1
        if i<50:raise ValueError("Not enough closed bars")
        for k, v in signals.items():
            a=v[i-2:i+1]
            live=a[a!=0]
            if len(live):ballots[k].add(int(live[-1]))
    return {k:next(iter(ballots[k])) if len(ballots[k])==1 else 0 for k in RULES}

def segment(t):
    return "nov_fit" if t<SPLIT else "nov_check" if t<SELECTION_END else "dec_observed" if t<REFERENCE_END else "dec_forward"

def coin_worker(args):
    archive,s,tick,end=args
    x=F.read_archive(archive,s,end)
    btc=x if s=="BTC" else F.read_archive(archive,"BTC",end)
    series=legacy_series(x,btc,s,tick)
    a=x[[1,2,3,4]].values
    outcomes=[]
    for t in pd.date_range(REF_START,end-pd.Timedelta(hours=4),freq="4h"):
        i=x.index.get_loc(t)
        votes=pooled_votes(series,t)
        group=segment(t)
        window=a[i:i+240]
        # Scale ATR policy using only past completed minute values.
        h,l,c=a[i-61:i,1],a[i-61:i,2],a[i-61:i,3]
        atr60=float(np.maximum(h[1:]-l[1:],np.maximum(abs(h[1:]-c[:-1]),abs(l[1:]-c[:-1]))).mean())
        atr_stop=float(np.clip(atr60*3/c[-1],.0065,.0125))
        cache={}
        for side in {-1,1}.intersection(votes.values()):
            for variant,r,rr in [("fixed",.01,1.5),("atr",atr_stop,2.0)]:
                r=max(r,2*tick/c[-1])
                if r>.015:continue
                q=dict(direction=side,risk_frac=r,rr=rr,entry_type="MARKET",horizon=240,wait=0,mode="FIXED")
                o=F.simulate_batch((window/c[-1])[None,:,:],q)
                cache[side,variant]=float(o["net"][0]/(r+COST))
        outcomes.append(dict(symbol=s,t=t.isoformat(),segment=group,votes=votes,
                             references={f"{k[0]}:{k[1]}":v for k,v in cache.items()}))
    return outcomes

def metric(rows):
    if not rows:return dict(n=0,days=0,coins=0,mean_net_r=None,wins=0)
    return dict(n=len(rows),days=len({r[1] for r in rows}),coins=len({r[2] for r in rows}),
                mean_net_r=float(sum(r[0] for r in rows)/len(rows)),wins=sum(bool(r[0]>0) for r in rows))

def enough(x):
    return x["n"]>=MIN_TRADES and x["days"]>=MIN_DAYS and x["coins"]>=MIN_COIN_GROUPS

def state(train,check):
    m=[train[p] for p in PROTOCOLS]+[check[p] for p in PROTOCOLS]
    if all(enough(x) and x["mean_net_r"]<-.05 for x in m):
        return "disabled_repeated_negative"
    if all(enough(x) and x["mean_net_r"]>.05 for x in m):
        return "active_confirmed"
    return "shadow_inconclusive"

def assess(outcomes):
    buckets=defaultdict(list)
    activity=defaultdict(Counter)
    for r in outcomes:
        g=r["segment"]
        for k,d in r["votes"].items():
            if not d:continue
            activity[k][g]+=1
            for variant in PROTOCOLS:
                v=r["references"].get(f"{d}:{variant}")
                if v is not None:buckets[k,g,variant].append((v,r["t"][:10],r["symbol"]))
    rules=[]
    for k in RULES:
        parts={g:{v:metric(buckets[k,g,v]) for v in PROTOCOLS} for g in ("nov_fit","nov_check","dec_observed")}
        flag=state(parts["nov_fit"],parts["nov_check"])
        if not activity[k]["nov_fit"] and not activity[k]["nov_check"]:
            flag="disabled_silent_in_screen"
        rules.append(dict(strategy=k,status=flag,raw_nonzero=dict(activity[k]),**parts))
    return rules

def vote_replay(outcomes,rules,segment_name="dec_observed"):
    """Only direction opportunities. Uniform exits are not full council portfolio."""
    active={r["strategy"] for r in rules if r["status"]=="active_confirmed"}
    not_disabled={r["strategy"] for r in rules if not r["status"].startswith("disabled_")}
    groups={"all_50":set(RULES),"confirmed_only":active,"negative_filter":not_disabled,
            "corroborated_filter":set(RULES)-set(conservative_exclusions(rules))}
    report=[]
    for name,profile in groups.items():
        needed=math.ceil(.7*len(profile))
        all_passes=defaultdict(list)
        for row in outcomes:
            if row["segment"]!=segment_name or not profile:continue
            long=sum(row["votes"][k]==1 for k in profile);short=sum(row["votes"][k]==-1 for k in profile)
            side=1 if long>=needed else -1 if short>=needed else 0
            if side: all_passes[row["t"]].append((max(long,short),row["symbol"],side,row))
        # At most one coin per four-hour window. Uniform positions release before
        # the next window; all 4-hour future OHLC stays out of candidate ranking.
        selected=[sorted(x,key=lambda r:(-r[0],r[1]))[0] for x in all_passes.values()]
        nets=[r["references"][f"{side}:fixed"] for _,_,side,r in selected if f"{side}:fixed" in r["references"]]
        report.append(dict(profile=name,total=len(profile),required=needed if profile else None,
                           exact_windows=len(selected),matched_outcomes=len(nets),wins=sum(bool(x>0) for x in nets),
                           mean_net_r=float(sum(nets)/len(nets)) if nets else None))
    return report

def run(archive,out,workers,end=REFERENCE_END):
    if not REFERENCE_END<=end<=pd.Timestamp("2027-01-01T00:00Z") or end!=end.normalize():
        raise ValueError("Use an exclusive whole-UTC-day end from Dec 20 to Jan 1")

    archive=Path(archive);out=Path(out);out.mkdir(parents=True,exist_ok=True)
    ticks=pd.read_csv(archive/"orbit/universe100.csv").set_index("symbol").tick
    coins=sorted({p.name.split("USDT-")[0] for p in (archive/"minute_daily").glob("*-2026-12-01.zip")})
    if len(coins)!=20:raise ValueError("Expected frozen Fleet20 archive")
    rows=[]
    with ProcessPoolExecutor(max_workers=workers) as pool:
        fs={pool.submit(coin_worker,(archive,c,float(ticks.get(c,1e-8)),end)):c for c in coins}
        for f in as_completed(fs):
            result=f.result();rows.extend(result)
            snapshot=out/"market_checkpoints";snapshot.mkdir(exist_ok=True)
            file=snapshot/(fs[f]+".json")
            tmp=file.with_suffix(".tmp")
            tmp.write_text(json.dumps(result,separators=(",",":"),allow_nan=False))
            tmp.replace(file)
            print(fs[f],len(result),flush=True)
    with (out/"ballots.jsonl").open("w") as f:
        for row in rows:f.write(json.dumps(row,separators=(",",":"),allow_nan=False)+"\n")
    rules=assess(rows)
    summary=dict(periods=dict(nov_fit="[Nov 10, Nov 20)",nov_check="[Nov 20, Dec 01)",dec_observed="[Dec 01, Dec 20) UTC"),
        coverage=coins,scans=len(rows),criteria=dict(min_trades=MIN_TRADES,min_days=MIN_DAYS,min_coins=MIN_COIN_GROUPS,net_r_margin=.05,
        required_passing_protocols=list(PROTOCOLS),roundtrip_cost=COST),counts=dict(Counter(r["status"] for r in rules)),
        comparison=vote_replay(rows,rules),forward_comparison=vote_replay(rows,rules,"dec_forward") if end>REFERENCE_END else None,rules=rules)
    excluded=conservative_exclusions(rules)
    profile=dict(version=1,mode="PAPER_ONLY",source="Fleet20 November two-exit screen corroborated by the legacy January–November H1 matrix; no December selection",
                 active=[k for k in RULES if k not in excluded],excluded=excluded)
    (out/"strategy_profile.json").write_text(json.dumps(profile,indent=2)+"\n")
    (out/"strategy_screen.json").write_text(json.dumps(summary,indent=2,allow_nan=False)+"\n")
    with (out/"strategy_screen.csv").open("w") as f:
        flat=[]
        for r in rules:
            z={k:r[k] for k in ("strategy","status")}
            for a in ("nov_fit","nov_check","dec_observed"):
                z[f"{a}_signals"]=r["raw_nonzero"].get(a,0)
                for p in PROTOCOLS:
                    for k,v in r[a][p].items():z[f"{a}_{p}_{k}"]=v
            flat.append(z)
        w=csv.DictWriter(f,fieldnames=flat[0]);w.writeheader();w.writerows(flat)
    print(json.dumps({k:v for k,v in summary.items() if k!="rules"},indent=2))

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--archive",required=True);p.add_argument("--out",required=True);p.add_argument("--workers",type=int,default=5)
    p.add_argument("--evaluation-end",default=REFERENCE_END.isoformat())
    a=p.parse_args()
    end=pd.Timestamp(a.evaluation_end)
    run(a.archive,a.out,a.workers,end.tz_localize("UTC") if end.tzinfo is None else end.tz_convert("UTC"))
