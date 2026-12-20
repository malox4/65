"""Matched fixed-plan portfolio ablation of causal paper exits, no live orders."""
from collections import defaultdict, Counter
from datetime import timedelta
from pathlib import Path
import argparse
import csv
import json

import pandas as pd
from orbit import fleet65 as fleet
from orbit.selector65 import dt, load, replay
from orbit.selector65_exit import simulate_stall_exit

def run(archive,source,out,start,end):
    fixed=[r for r in load(source,start,end) if r["plan"]["mode"]=="FIXED"]
    by=defaultdict(list)
    for r in fixed:by[r["symbol"]].append(r)
    arms={k:[] for k in ("fixed_original","no_time_limit","fee_be_only","stall_next_open","stall_60m","stall_120m","stall_with_fee_be","stall_or_invalidation")}
    rejected=Counter()
    for sym, rows in by.items():
        x=fleet.read_archive(archive,sym,pd.Timestamp(end))
        for r in rows:
            if not r["filled"]:
                for arm in arms.values():arm.append(r)
                continue
            o=r["outcome"]; p=r["plan"]
            entry=dt(o["entry_time"])
            ei=x.index.get_loc(entry)
            path=x.iloc[ei:][[1,2,3,4]]
            levels=dict(entry_price=float(o["entry"]),direction=p["direction"],
                        stop_price=float(o["sl"]),target_price=float(o["tp3"]),
                        entry_at_open=p["entry_type"]=="MARKET")
            o0,h0,l0,_=path.iloc[0]
            if levels["entry_price"] < l0-1e-10 or levels["entry_price"] > h0+1e-10:
                rejected["legacy limit fill outside observed bar"]=rejected["legacy limit fill outside observed bar"]+1
                continue
            arms["fixed_original"].append(r)
            for name, extras in (
                ("no_time_limit",dict(stall_window=None)),
                ("fee_be_only",dict(stall_window=None,break_even_after_r=1.0)),
                ("stall_next_open",dict(stall_window=30)),
                ("stall_60m",dict(stall_window=60)),
                ("stall_120m",dict(stall_window=120)),
                ("stall_or_invalidation",dict(stall_window=30,invalidation_price=levels["entry_price"]+.75*(levels["stop_price"]-levels["entry_price"]))),
                ("stall_with_fee_be",dict(stall_window=30,break_even_after_r=1.0)),
            ):
                test=simulate_stall_exit(path.itertuples(index=False,name=None),timestamps=path.index,**levels,**extras)
                closed=test["status"]=="CLOSED"
                # Reserve through close of the exit bar, including an opening
                # gap; never assume another plan can fill on that same open.
                release=entry+timedelta(minutes=test["exit_i"]+1) if closed else end+timedelta(minutes=1)
                status=test["reason"]
                outcome=dict(o,exit_time=release.isoformat() if closed else "",
                             reason=status,net=test["net"],duration=test["bars_seen"],
                             exit_price=test["exit_price"],unrealized_net=test["unrealized_net_at_last_close"])
                arms[name].append(dict(r,release=release,net=test["net"] if closed else 0.,outcome=outcome))
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    output=[]; details=[]
    for name,rs in arms.items():
        stats,trades,log=replay(rs,"validation_win",end)
        unrealized=None
        for event in log:
            if event["selection"]!="SELECTED" or event["outcome"] is not None:continue
            z=next(r for r in rs if r["symbol"]==event["symbol"] and r["t"].isoformat()==event["t"])
            un=z["outcome"].get("unrealized_net")
            wallet=stats["end_wallet"]
            if un is not None:unrealized=un*min(wallet*.005/z["risk"],wallet)
        output.append(dict(arm=name,candidates=len(rs),fees_only_break_even=sum(abs(r["pnl_usd"])<1e-9 for r in trades),
                           exits=dict(Counter(r["reason"] for r in trades)),unrealized_usd_at_cutoff=unrealized,**stats))
        details.extend(dict(arm=name,**r) for r in trades)
    (out/"exit_summary.json").write_text(json.dumps(dict(rejected=rejected,results=output),indent=2)+"\n")
    if details:
        with (out/"exit_trades.csv").open("w") as f:
            w=csv.DictWriter(f,fieldnames=list(dict.fromkeys(k for r in details for k in r)))
            w.writeheader();w.writerows(details)
    for x in output:
        print(x["arm"],x["closed"],x["wins"],x["pnl_usd"],x["exits"])

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("archive","source","out","start","end"):p.add_argument("--"+k,required=True)
    a=p.parse_args()
    run(a.archive,a.source,a.out,dt(a.start),dt(a.end))
