"""Opt-in feed-neutral paper fleet scan. Requires timestamped local CSV feeds.
No live broker, subscription, scheduler, credential or exchange execution.
"""
import argparse,json,math
from pathlib import Path
import pandas as pd
from orbit.committee65 import clean_minutes,read_minutes
from orbit.fleet65 import rank_universe,rule_series,direction_snapshot,proposals,history_paths,evaluate_candidates,debate,FEE,TF

def scan_feed(directory,t,tick_path,minimum=20,call=None,balance=300):
    t=pd.Timestamp(t)
    if t.tzinfo is None or t!=t.floor('h') or minimum<20 or not math.isfinite(balance) or balance<=0:raise ValueError('Need aware full-hour timestamp, >=20 coins and positive paper balance')
    t=t.tz_convert('UTC');ticks=pd.read_csv(tick_path).set_index('symbol').tick
    markets={};observations=[];missing={}
    for f in sorted(Path(directory).glob('*.csv')):
        symbol=f.stem.upper()
        try:
            if symbol not in ticks or not math.isfinite(float(ticks[symbol])) or ticks[symbol]<=0:raise ValueError('missing venue tick')
            x=clean_minutes(read_minutes(f),t)
            if len(x)<30*1440:raise ValueError('need 30 days of contiguous prior-minute history')
            markets[symbol]=x
            q=x.tail(1440)
            observations.append(dict(symbol=symbol,prior_quote_volume=float(q[7].sum()),
                prior_range_pct=float((q[2].max()/q[3].min()-1)*100),prior_return_pct=float((q[4].iloc[-1]/q[1].iloc[0]-1)*100)))
        except (OSError,ValueError,KeyError,TypeError) as e:missing[symbol]=str(e)
    if 'BTC' not in markets:raise ValueError('BTC context unavailable')
    ranking=rank_universe(observations,minimum);reports=[]
    # Examine all tradable feed candidates; rank is research priority only.
    for r in ranking:
        symbol=r['symbol'];x=markets[symbol];b=markets['BTC'];common=x.index.intersection(b.index);x=x.loc[common];b=b.loc[common]
        if len(x)<30*1440:
            reports.append(dict(symbol=symbol,status='WAIT',reason='insufficient common history'));continue
        snap=direction_snapshot(rule_series(x,b,symbol,float(ticks[symbol])),t)
        plans=evaluate_candidates(proposals(snap,float(x[4].iloc[-1]),float(ticks[symbol])),history_paths(x,t)) if snap['qualified'] else []
        d=debate(plans,snap,call)
        result=dict(symbol=symbol,asof=t.isoformat(),ranking=r,direction=snap,decision=d,execution='PAPER_ONLY',status='WAIT')
        if d['status']=='JUDGE_PASS':
            p=d['winner'];cap=min(balance*.005/(p['risk_frac']+FEE),balance/3)
            if call is None:
                result['superbrain']=dict(status='RESEARCH_ONLY',notional_cap=cap,reason='No real model or portfolio-state review')
            else:
                ans=call(dict(task='Independent Superbrain paper risk review',role='SUPERBRAIN',allowed_actions=['APPROVE','WAIT'],
                  evidence={'plan':p,'opposition':d['alternatives'],'paper_notional_cap':cap},
                  instructions='No new price levels or orders; approve only fixed plan within this per-ticket cap; actual shared portfolio capacity must still be checked.'))
                result['superbrain']=dict(status='PAPER_REVIEW' if ans.get('action')=='APPROVE' and 'plan' in ans.get('evidence_ids',[]) else 'WAIT',notional_cap=cap,argument=str(ans.get('argument',''))[:1200])
            result['status']=result['superbrain']['status']
        reports.append(result)
    return dict(asof=t.isoformat(),screened=len(reports),missing=missing,reports=reports,
                note='Independent indicative paper candidates only; no shared-account activation or real orders.')
def main():
    a=argparse.ArgumentParser(description=__doc__);a.add_argument('--feeds',required=True);a.add_argument('--ticks',required=True);a.add_argument('--asof',required=True)
    a.add_argument('--out',required=True);a.add_argument('--minimum',type=int,default=20);a.add_argument('--balance',type=float,default=300.)
    a.add_argument('--astra',action='store_true');a.add_argument('--max-dollars',type=float);x=a.parse_args()
    model=None
    if x.astra:
        if x.max_dollars is None:raise ValueError('Explicit model spend cap required')
        from orbit.astra65 import Astra
        model=Astra(max_calls=1000,max_dollars=x.max_dollars)
    z=scan_feed(x.feeds,x.asof,x.ticks,x.minimum,model,x.balance)
    Path(x.out).write_text(json.dumps(z,indent=2,allow_nan=False)+'\n')
    print(json.dumps(dict(screened=z['screened'],missing=z['missing'],states={r['symbol']:r['status'] for r in z['reports']}),indent=2))
if __name__=='__main__':main()
