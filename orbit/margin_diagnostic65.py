"""Sizing sensitivity of prior candidate attempts; not a new council replay."""
import json
from pathlib import Path
import pandas as pd

def calculate(decisions,shadows):
    attempts=[]
    for row in decisions.itertuples():
        for rank,v in enumerate(json.loads(row.attempts)):
            if isinstance(v,dict):
                attempts.append(dict(t=row.t,coin=row.coin,variant=v['variant'],direction=v['direction'],blockers=v['blockers'],rank=rank))
    a=pd.DataFrame(attempts).merge(shadows,on=['t','coin','variant','direction'],validate='many_to_one')
    a['loss']=((a.entry-a.stop).abs()/a.entry+.0022)*400
    a['rr']=((a.target-a.entry).abs()/a.entry-.0022)/((a.entry-a.stop).abs()/a.entry+.0022)
    a['other_ok']=a.blockers.map(lambda b:len(b)==1 and b[0]=='Portfolio paper-risk limit or net payoff failed')
    results=[]
    for frac in (.01,.02,.03):
        equity=peak=300.;dd=0.;active={};closed=[];entered=0
        def settle(t):
            nonlocal equity,peak,dd
            for k,v in sorted(list(active.items()),key=lambda x:x[1]['end']):
                if v['end']<=t:
                    equity+=v['pnl'];peak=max(peak,equity);dd=max(dd,(peak-equity)/peak)
                    closed.append(v['pnl']);del active[k]
        for (t,coin),q in a.sort_values(['t','coin','rank']).groupby(['t','coin'],sort=True):
            ts=pd.Timestamp(t);settle(ts)
            if coin in active or len(active)>=3:continue
            for v in q.itertuples():
                if not v.other_ok or v.rr<1.5 or v.loss>equity*frac or sum(x['risk'] for x in active.values())+v.loss>equity*.03 or (len(active)+1)*20>equity*.5:continue
                end=pd.Timestamp(v.end) if v.status!='OPEN' and pd.notna(v.end) else pd.Timestamp.max.tz_localize('UTC')
                active[coin]=dict(end=end,pnl=(v.net-.06)*4,risk=v.loss);entered+=1;break
        settle(pd.Timestamp('2026-12-20T00:00Z'))
        gain=sum(x for x in closed if x>0);loss=-sum(x for x in closed if x<0)
        results.append(dict(risk_pct=frac*100,entries=entered,closed=len(closed),open=len(active),wins=sum(x>0 for x in closed),ending=equity,pnl=equity-300,realized_dd_pct=dd*100,pf=gain/loss if loss else None))
    return {'mode':'DIAGNOSTIC_ONLY_FIXED_PRIOR_ATTEMPTS_NO_NEW_COUNCIL','attempts':len(a),'risk_fail':int((a.loss>3).sum()),'net_rr_fail':int((a.rr<1.5).sum()),'risk_and_rr_fail':int(((a.loss>3)&(a.rr<1.5)).sum()),'median_planned_loss_usd':float(a.loss.median()),'min_planned_loss_usd':float(a.loss.min()),'max_planned_loss_usd':float(a.loss.max()),'risk_sensitivity':results,'note':'Same prior eligible candidates, one per symbol/timestamp ordered by original attempt rank. Other hard gates retained, new council/learner feedback not replayed, no actual funding/mark liquidation. Aggregate 3% cap fixed. Not a replacement for full replay.'}

if __name__=='__main__':
    result=calculate(pd.read_csv('orbit/margin65_decisions.csv'),pd.read_csv('orbit/year65_shadows.csv'))
    Path('orbit/margin65_diagnostic.json').write_text(json.dumps(result,indent=2,allow_nan=False))
    print(json.dumps(result,indent=2))
