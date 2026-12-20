"""Annual study plus chronological and explicitly hindsight-conditioned 2026 paper replay.
All 50 H1 adaptations; market regime from closed BTC H1 vs 48-hour SMA.
Only non-overlapping candidate shadow outcomes that closed in scope enter study.
Annual selection is frozen before replay; it is in-sample, not future performance.
"""
import json
from pathlib import Path
from collections import defaultdict,Counter
import numpy as np,pandas as pd
from orbit.repo50_replay import load_universe,run
from orbit.december65 import END
START=pd.Timestamp('2026-01-01T00:00Z')

def summary(seq,minimum=50):
    n=len(seq);a=np.array([v for _,v in seq]);mu=float(a.mean()) if n else 0.
    sd=float(a.std(ddof=1)) if n>1 else 0.;score=mu*n/(n+20)-.5*sd/max(1,np.sqrt(n))
    quarters={}
    for q in range(1,5):
        x=[v for t,v in seq if t.quarter==q]
        if len(x)>=8:quarters[str(q)]={'n':len(x),'mean_R':float(np.mean(x))}
    positive=sum(x['mean_R']>0 for x in quarters.values())
    passed=n>=minimum and score>.05 and len(quarters)>=2 and positive>=max(2,int(np.ceil(len(quarters)*2/3)))
    return dict(status='PASS' if passed else 'WEAK',n=n,mean_R=mu,score=float(score),win=float(np.mean(a>0)) if n else 0.,quarters=quarters)

def study(rows):
    mem=defaultdict(list);families=defaultdict(list);channels=defaultdict(list);regimes=defaultdict(list);busy={};admitted=0
    for r in sorted(rows,key=lambda r:(r['t'],r['coin'])):
        key=(r['coin'],r['d']);t=r['t']
        if t<START or t>=END or t<busy.get(key,START):continue
        end=r['shadow_end'];busy[key]=end if end is not None else END
        if end is None or end>END:continue
        admitted+=1;z=(t,r['R']);stem=f'{key[0]}:{key[1]}'
        mem[stem].append(z);mem[f"{stem}:{r['regime']}"].append(z)
        regimes[f"{r['regime']}:{r['d']}"].append(z)
        for k,v in r['groups'].items():
            if v==r['d']:families[f"{k}:{r['regime']}:{r['d']}"].append(z)
        for k,v in r['votes'].items():
            if v==r['d']:channels[k].append(z)
    knowledge={k:summary(v,minimum=40 if k.count(':')==2 else 50) for k,v in mem.items()}
    return knowledge,dict(nonoverlap_shadow_outcomes=admitted,regimes={k:summary(v) for k,v in regimes.items()},families={k:summary(v) for k,v in families.items()},channels_contextual={k:summary(v) for k,v in channels.items()},selected_coin_direction=sum(k.count(':')==1 and v['status']=='PASS' for k,v in knowledge.items()),selected_coin_direction_regime=sum(k.count(':')==2 and v['status']=='PASS' for k,v in knowledge.items()))

def save(mode,result,trades,coverage,counts):
    p='orbit/repo50_annual_'+mode
    result.update(mode=mode,independent_of_full_year_labels=(mode=='walkforward'),start_utc=str(START),end_utc=str(END),symbols=len(coverage),channel_count=50,active_channels=len(counts),risk_fraction=.02,leverage=20,min_margin=20,daily_limit=None,minute=False,news=False,fees_and_stress_rate=.0022)
    result['win_rate']=100*result['wins']/result['closed'] if result['closed'] else None
    result['profit_factor']=sum(x['pnl'] for x in trades if x['pnl']>0)/-sum(x['pnl'] for x in trades if x['pnl']<0) if any(x['pnl']<0 for x in trades) else None
    df=pd.DataFrame(trades)
    if len(df):
        df['month']=pd.to_datetime(df.end,utc=True).dt.strftime('%Y-%m')
        result['monthly']=df.groupby('month').agg(trades=('pnl','size'),pnl=('pnl','sum'),balance=('equity','last')).to_dict('index')
    else:result['monthly']={}
    Path(p+'_report.json').write_text(json.dumps(result,indent=2,allow_nan=False));df.to_csv(p+'_trades.csv',index=False)
    print(mode,json.dumps({k:v for k,v in result.items() if k not in ('role_scores','coin_status','monthly')},default=str),flush=True)

if __name__=='__main__':
    rows,cache,covers,counts=load_universe(data_start='2025-12-01',candidate_start='2025-12-01',start_at=START,end_at=END)
    print('annual candidates',sum(r['t']>=START for r in rows),'symbols',len(covers),flush=True)
    knowledge,meta=study(rows)
    meta.update(start_utc=str(START),end_utc=str(END),coverage={k:dict(bars=n,first=str(cache[k][0].index.min()),last=str(cache[k][0].index.max())) for k,n in covers.items()},knowledge=knowledge,signal_counts=dict(counts))
    Path('orbit/repo50_annual_knowledge.json').write_text(json.dumps(meta,indent=2,allow_nan=False))
    print('annual study', {k:v for k,v in meta.items() if k in ('nonoverlap_shadow_outcomes','selected_coin_direction','selected_coin_direction_regime')},flush=True)
    a,t,_=run(rows,cache,adaptive=True,start_at=START,end_at=END,save_decisions=False)
    save('walkforward',a,t,covers,counts)
    b,t,_=run(rows,cache,adaptive=True,retained_knowledge=knowledge,retained_mode='annual_regime',start_at=START,end_at=END,save_decisions=False)
    save('rewind',b,t,covers,counts)
