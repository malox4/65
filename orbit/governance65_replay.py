"""Budget-only replay on already selected Learner65 decisions; proxy feedback, NOT
a backtest of 21 LLM traders or the judge/superbrain's predictions."""
import heapq,json
from collections import Counter
import pandas as pd
from orbit.governance65 import tier
from orbit.council65 import Position
from orbit.desk65 import Policy,risk,FEE
def replay(rows,dynamic=True):
    equity=300.;active={};queue=[];seq=0;count=Counter();n=wins=0;sumR=0.;peak=equity;dd=0.
    def settle(t):
        nonlocal equity,n,wins,sumR,peak,dd
        while queue and queue[0][0]<=t:
            _,_,symbol,net,netR=heapq.heappop(queue)
            x=active.pop(symbol);equity+=x['notional']*net/100;n+=1;wins+=net>0;sumR+=netR
            peak=max(peak,equity);dd=max(dd,(peak-equity)/peak)
    for r in rows.sort_values(['t','coin']).itertuples():
        t=pd.Timestamp(r.t);settle(t)
        if r.coin in active:count['skipped']+=1;continue
        p=Position.open(r.entry,r.stop,r.target);cap=risk(p,Policy(),list(active.values()),equity)
        if cap['status']!='PASS':count['skipped']+=1;continue
        # One empirical history duplicated as proxy ONLY, not independent role evidence.
        s=dict(approved=n,approval_win_shrunk=(wins+2)/(n+4),sum_approved_R=sumR,influence=1.)
        a=dict(recommendation='PAPER_RESEARCH_ONLY',forecast=dict(effective_n=r.effective_n,score=r.score))
        budget=tier(dict(JUDGE=s,SUPERBRAIN=s),a,cap['notional']) if dynamic else (10 if cap['notional']>=10 else 0)
        if not budget:count['skipped']+=1;continue
        count[str(budget)]+=1;seq+=1
        active[r.coin]={'notional':budget,'risk_dollars':budget*(p.risk/p.entry+FEE)}
        if r.status!='OPEN':heapq.heappush(queue,(pd.Timestamp(r.end),seq,r.coin,r.net,r.net_R))
    settle(pd.Timestamp('2026-12-20T00:00:00Z'))
    return dict(start=300,realized_ending=equity,closed=n,wins=wins,open=len(active),allocations=dict(count),realized_drawdown_pct=dd*100,
        note='H1 prior candidate outcomes, $10/20/30 nominal paper exposure, no leverage or liquidation, proxy pooled feedback only')
if __name__=='__main__':
    rows=pd.read_csv('orbit/learner65_guarded_decisions.csv');rows=rows[rows.decision=='ENTER']
    z={'adaptive':replay(rows),'flat10':replay(rows,False)}
    open('orbit/governance65_replay.json','w').write(json.dumps(z,indent=2));print(json.dumps(z,indent=2))
