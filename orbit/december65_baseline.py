"""Comparison of all original December signals and a risk-capped direct-entry account."""
import json,heapq
from pathlib import Path
from collections import Counter
import pandas as pd
from orbit.desk65 import Policy,risk
from orbit.council65 import Position
from orbit.december65 import END

def run(rows):
    base=rows[rows.variant=='original'].sort_values(['t','coin'])
    pol=Policy(equity=300,risk_fraction=.02,aggregate_risk_fraction=.03,max_notional_fraction=10,min_margin=20,extra_cost_rate=.0006)
    equity=peak=300.;dd=0.;active={};queue=[];trades=[];counts=Counter();seq=0
    def settle(t):
        nonlocal equity,peak,dd
        while queue and queue[0][0]<=t:
            end,_,r=heapq.heappop(queue)
            x=active.pop(r.coin);net=r.net-.06;pnl=x['notional']*net/100
            equity+=pnl;peak=max(peak,equity);dd=max(dd,(peak-equity)/peak)
            trades.append(dict(coin=r.coin,t=r.t,end=end.isoformat(),direction=r.direction,trigger=r.trigger,entry=r.entry,stop=r.stop,target=r.target,notional=x['notional'],net=net,pnl=pnl,equity=equity,exit_reason=r.exit_reason))
    for r in base.itertuples(index=False):
        t=pd.Timestamp(r.t);settle(t)
        if r.coin in active:counts['overlap']+=1;continue
        if equity<=0:counts['bankrupt']+=1;continue
        s=risk(Position.open(r.entry,r.stop,r.target),pol,list(active.values()),equity)
        if s['status']!='PASS':counts['risk_or_rr']+=1;continue
        active[r.coin]=s;seq+=1;counts['entered']+=1
        if r.status!='OPEN':heapq.heappush(queue,(pd.Timestamp(r.end),seq,r))
    settle(END)
    t=pd.DataFrame(trades);c=base[base.status!='OPEN'].copy();c['net']=c.net-.06
    def stats(q):
        n=len(q);p=q.net[q.net>0].sum();l=-q.net[q.net<0].sum()
        return dict(closed=n,wins=int((q.net>0).sum()),win_rate_pct=float(100*(q.net>0).mean()) if n else None,mean_net_pct=float(q.net.mean()) if n else None,pf=float(p/l) if l else None)
    return dict(independent_all_signals=dict(signals=len(base),open=int((base.status=='OPEN').sum()),**stats(c),by_trigger={k:stats(v) for k,v in c.groupby('trigger')},by_direction={str(k):stats(v) for k,v in c.groupby('direction')}),account=dict(start=300,ending_realized=equity,realized_return_pct=(equity/300-1)*100,realized_drawdown_pct=dd*100,open=len(active),open_symbols=sorted(active),counts=dict(counts))),t

if __name__=='__main__':
    rows=pd.read_csv('orbit/december65_shadows.csv')
    report,t=run(rows)
    a=report['account'];n=len(t);a.update(closed=n,wins=int((t.pnl>0).sum()) if n else 0,win_rate_pct=float(100*(t.pnl>0).mean()) if n else None,profit_factor=float(t.pnl[t.pnl>0].sum()/-t.pnl[t.pnl<0].sum()) if n and (t.pnl<0).any() else None)
    t.to_csv('orbit/december65_baseline_trades.csv',index=False)
    Path('orbit/december65_baseline_report.json').write_text(json.dumps(report,indent=2,allow_nan=False))
    print(json.dumps(report,indent=2))
