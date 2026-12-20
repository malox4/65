"""Paper account replay of precomputed council exits. No intrabar mark-to-market or liquidation."""
import argparse
import heapq
import json
import pandas as pd
from orbit.desk65 import Policy,risk
from orbit.council65 import Position

def simulate(rows,policy,cutoff=None):
    equity=policy.equity; live={};queue=[];seq=0;closed=0;wins=0;peak=equity;dd=0.; skipped=0; accepted=0;out=[]
    def settle(cutoff):
        nonlocal equity,closed,wins,peak,dd
        while queue and queue[0][0]<=cutoff:
            _,_,symbol,net=heapq.heappop(queue)
            x=live.pop(symbol);pnl=x['notional']*net/100
            equity+=pnl;closed+=1;wins+=pnl>0;peak=max(peak,equity);dd=max(dd,(peak-equity)/peak)
            out.append(dict(symbol=symbol,entry_time=x['t'],status='CLOSED',pnl=pnl,equity=equity))
    for r in rows.sort_values(['t','coin']).itertuples():
        t=pd.Timestamp(r.t);settle(t)
        if r.coin in live:skipped+=1;continue
        p=Position.open(r.entry,r.stop,r.target)
        s=risk(p,policy,list(live.values()),equity)
        if s['status']!='PASS':skipped+=1;continue
        seq+=1;accepted+=1; live[r.coin]=dict(t=t.isoformat(),**s)
        if r.status!='OPEN':
            end=pd.Timestamp(r.end)
            if end<=t:raise ValueError('Nonpositive holding duration')
            heapq.heappush(queue,(end,seq,r.coin,r.net))
    settle(pd.Timestamp(cutoff) if cutoff is not None else pd.Timestamp.max.tz_localize('UTC'))
    return dict(start=policy.equity,ending_realized=equity,realized_return_pct=(equity/policy.equity-1)*100,
                closed=closed,wins=wins,win_pct=100*wins/closed if closed else None,open=len(live),
                admitted=accepted,skipped=skipped,realized_drawdown_pct=dd*100,
                note='Realized equity only, open P&L excluded, no liquidation/funding/slippage; simulated risk budget, not actual leverage.')
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--trades',default='orbit/mixer65_trades.csv');a.add_argument('--out',default='orbit/desk65_replay.json');x=a.parse_args()
    r=pd.read_csv(x.trades);policy=Policy()
    results={}
    for scope,q in [('all',r),('flow_volume',r[r.flow&r.strong_volume])]:
        ends={'check':'2026-08-01T00:00:00Z','train':'2026-10-01T00:00:00Z','val':'2026-12-01T00:00:00Z','dec':'2026-12-20T00:00:00Z'}
        results[scope]={g:simulate(q[q.group==g],policy,ends[g]) for g in ends}
    with open(x.out,'w') as f:json.dump(results,f,indent=2,allow_nan=False)
    print(json.dumps(results,indent=2))
