"""Coin x 50 channels x native 1/5/15/30/60/240m + closed higher-frame filters.
Paper replay only. Real minute OHLCV aggregation, incomplete bars rejected.
Default pilot: Aug-Sep fit, Oct validation, Nov holdout. All selection ignores holdout.
"""
import argparse, ctypes, json, os, heapq, subprocess, tempfile
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor, as_completed
import numpy as np
import pandas as pd
from orbit.repo50_individual import GRID,COST,kernel,outcomes,selectable
from orbit.repo50_channels import fifty,native_series,ema
from orbit.mixer65 import raw
from orbit.council65 import Position
from orbit.desk65 import Policy,risk
TF=(1,5,15,30,60,240)
KEYS=['n','wins','mean_R','score','sum_R','open','pf']
def utc(s):return pd.Timestamp(s,tz='UTC')
def load_minute(coin,months,root):
    files=[Path(root)/f'{coin}USDT-1m-{m}.zip' for m in months]
    if not all(f.is_file() for f in files):return None
    x=pd.concat([pd.read_csv(f,header=0,usecols=[0,1,2,3,4,5,7,10]) for f in files],ignore_index=True)
    x.columns=[0,1,2,3,4,5,7,10];x=x.astype(float)
    x.index=pd.to_datetime(x[0],unit='ms',utc=True)
    x=x[~x.index.duplicated()].sort_index()
    return x
def aggregate(x,source,target):
    if source>target or target%source:raise ValueError('cannot synthesize finer bars')
    cols=[1,2,3,4,5,7,10]
    x=x[cols]
    if target==source:return x.dropna()
    g=x.resample(f'{target}min',origin='epoch',label='left',closed='left')
    count=g[4].count()
    a=g.agg({1:'first',2:'max',3:'min',4:'last',5:'sum',7:'sum',10:'sum'})
    return a.loc[count==target//source].dropna()
def arr(x):
    return np.column_stack([x.index.asi8//10**9,x[[1,2,3,4,5,7]].values])
def contiguous(x,b,step):
    j=x.index.intersection(b.index)
    x=x.loc[j].dropna();b=b.loc[x.index].dropna();x=x.loc[b.index]
    bad=np.flatnonzero(np.diff(x.index.asi8)!=step*60*10**9)
    if len(bad):x=x.iloc[bad[-1]+1:];b=b.loc[x.index]
    return x,b
def closed_values(index,source_index,values,minutes):
    # At an entry open or signal close, last fully closed higher candle only.
    position=np.searchsorted(source_index.asi8+minutes*60*10**9,index.asi8,side='right')-1
    return np.where(position>=0,values[np.maximum(position,0)],0) if len(values) else np.zeros(len(index))
def trend(x):
    c=x[4].to_numpy();a=ema(c,20);b=ema(c,50)
    a[:49]=np.nan
    return np.nan_to_num(np.sign(a-b)).astype(np.int8)
def buildlib():
    fd,tmp=tempfile.mkstemp(suffix='.so',dir='/tmp');os.close(fd)
    try:
        subprocess.run(['g++','-O3','-shared','-fPIC','orbit/multitf_kernel.cpp','-o',tmp],check=True)
        os.replace(tmp,'/tmp/multitf_metrics.so')
    finally:
        if os.path.exists(tmp):os.unlink(tmp)
    kernel()
def getlib():
    lib=ctypes.CDLL('/tmp/multitf_metrics.so');i=np.ctypeslib.ndpointer(dtype=np.int32,ndim=1,flags='C_CONTIGUOUS');f=np.ctypeslib.ndpointer(dtype=np.float64,ndim=1,flags='C_CONTIGUOUS')
    lib.metrics.argtypes=[ctypes.c_int,i,i,f,f,ctypes.c_int,ctypes.c_int,f];lib.metrics.restype=None
    paths=ctypes.CDLL('/tmp/repo50_individual_kernel.so');paths.paths.argtypes=[ctypes.c_int,f,f,f,f,ctypes.c_int,ctypes.c_double,ctypes.c_double,ctypes.c_double,i,f,f,f,f];paths.paths.restype=None
    return lib,paths
def metrics(lib,ids,en,R,sl,lo,hi):
    out=np.empty(7);lib.metrics(len(ids),ids,en,R,sl,lo,hi,out)
    return dict(zip(KEYS,out.tolist()))
def evaluate(coin,minutes,x,b,h1,bh1,frames,cuts,tick,lib,paths):
    x,b=contiguous(x,b,minutes)
    if len(x)<500 or x.index[-1]+pd.Timedelta(minutes=minutes)<cuts[-1] or x.index[0]>cuts[0]:return [],[],[],None
    h4=aggregate(h1,60,240)
    context=(native_series(arr(h1),60),native_series(arr(h4),240),native_series(arr(bh1),60))
    dlt=2*x[10].to_numpy()/np.maximum(x[7].to_numpy(),1e-12)-1
    a=arr(x);b_arr=arr(b);ts=x.index
    rules,A=fifty(a,tick,coin,b_arr,dlt,context,minutes)
    o,h,l=a[:,1:4].T;split=[max(301,int(ts.searchsorted(q))) for q in cuts]
    if split[0]>=split[1]:return [],[],[],None
    # Common BTC regime: previous 48 closed hourly candles, not 48 lower bars.
    ratio=bh1[4]/bh1[4].rolling(48).mean()-1
    rg=closed_values(ts,bh1.index,np.sign(ratio.where(abs(ratio)>.005,0)).fillna(0).to_numpy(),60)
    higher=[m for m in TF if m>minutes and m in frames and len(frames[m])>=50]
    modes={'solo':np.zeros(len(ts),np.int8)}
    if higher:
        next_tf=higher[0];v=closed_values(ts,frames[next_tf].index,trend(frames[next_tf]),next_tf)
        modes[f'align_{next_tf}m']=v
        if len(higher)>1:
            far=higher[-1];w=closed_values(ts,frames[far].index,trend(frames[far]),far)
            modes[f'align_{next_tf}m_{far}m']=np.where(v==w,v,0)
    matrix=[];selected=[];signals=[]
    for d in (-1,1):
        books={}
        for s,t in GRID:
            en,R,net,sl,tp=outcomes(paths,o,h,l,A,d,s,t)
            loss=np.abs(o-sl)/o+COST;reward=np.abs(tp-o)/o-COST
            sl=np.where(np.isfinite(loss)&(loss<=.015+1e-12)&(reward/loss>=1.5)&(sl>0)&(tp>0),sl,np.nan)
            books[s,t]=(en,R,net,sl,tp)
        for name,v in rules.items():
            ii=np.flatnonzero(v[:-1]==d)+1
            for regime in (-1,0,1):
                base=ii[rg[ii]==regime]
                for mode,fil in modes.items():
                    ids=np.ascontiguousarray(base if mode=='solo' else base[fil[base]==d],dtype=np.int32)
                    variants=[]
                    for s,t in GRID:
                        en,R,net,sl,tp=books[s,t]
                        A1,B,C=[metrics(lib,ids,en,R,sl,split[k],split[k+1]) for k in range(3)]
                        row=dict(coin=coin,tf=minutes,strategy=name,side=d,regime=regime,mix=mode,sl_atr=s,tp_R=t,raw_signals=int(np.count_nonzero(ids>=split[0])),**{f'{tag}_{key}':val for tag,st in [('fit',A1),('validation',B),('test',C)] for key,val in st.items()})
                        matrix.append(row)
                        if A1['n']>=30 and A1['score']>.05:variants.append((A1['score'],s,t,A1,B,row))
                    if not variants:continue
                    _,s,t,A1,B,row=max(variants,key=lambda z:z[0])
                    if not selectable(A1,B):continue
                    score=min(A1['score'],B['mean_R']*B['n']/(B['n']+15))
                    selected.append({**row,'selection_score':score})
                    en,R,net,sl,tp=books[s,t]
                    for i in ids[(ids>=split[2])&(ids<split[3])&np.isfinite(sl[ids])]:
                        signals.append(dict(coin=coin,tf=minutes,strategy=name,side=d,regime=regime,mix=mode,t=ts[i],entry=o[i],stop=sl[i],target=tp[i],end=(ts[en[i]-1]+pd.Timedelta(minutes=minutes)) if en[i]>=0 else None,net=net[i] if en[i]>=0 else None,score=score))
    return matrix,selected,signals,dict(first=str(ts[0]),last=str(ts[-1]),bars=len(ts),modes=list(modes))
def process(task):
    coin,root,months,period,output,frames_only=task
    lib,paths=getlib();cuts=[utc(q) for q in period]
    m=load_minute(coin,months,root) if not frames_only else None
    b=load_minute('BTC',months,root) if m is not None else None
    if m is not None and b is not None:
        frames={k:aggregate(m,1,k) for k in TF if k<60};btc={k:aggregate(b,1,k) for k in TF if k<60}
        h1=raw('perp',coin).loc[:cuts[-1]-pd.Timedelta(hours=1)].dropna();bh1=raw('perp','BTC').loc[:cuts[-1]-pd.Timedelta(hours=1)].dropna()
        frames.update({k:aggregate(h1,60,k) for k in (60,240)});btc.update({k:aggregate(bh1,60,k) for k in (60,240)})
    else:
        if not frames_only:return coin,{}
        h1=raw('perp',coin).dropna();bh1=raw('perp','BTC').dropna()
        frames={k:aggregate(h1,60,k) for k in (60,240)};btc={k:aggregate(bh1,60,k) for k in (60,240)}
    tick=pd.read_csv('orbit/universe100.csv').set_index('symbol').tick.get(coin,1e-8)
    out=Path(output);out.mkdir(exist_ok=True,parents=True)
    coverage={}
    for k in sorted(frames,reverse=True):
        prefix=out/f'{coin}_{k}m'
        mat,sel,sig,cov=evaluate(coin,k,frames[k],btc[k],h1,bh1,frames,cuts,float(tick),lib,paths)
        if cov is None:continue
        pd.DataFrame(mat).to_csv(str(prefix)+'_matrix.csv.gz',index=False,compression='gzip')
        pd.DataFrame(sel,columns=list(mat[0])+['selection_score']).to_csv(str(prefix)+'_selected.csv',index=False)
        pd.DataFrame(sig,columns=['coin','tf','strategy','side','regime','mix','t','entry','stop','target','end','net','score']).to_csv(str(prefix)+'_signals.csv.gz',index=False,compression='gzip')
        coverage[k]={**cov,'rows':len(mat),'selected':len(sel),'signals':len(sig)}
        Path(str(prefix)+'_coverage.json').write_text(json.dumps(coverage[k]))
        print(coin,k,'complete',len(mat),len(sel),len(sig),flush=True)
    return coin,coverage
def replay(signals,cutoff,mix):
    equity=peak=300.;dd=0;active={};q=[];trades=[];rejected=0
    def settle(t):
        nonlocal equity,peak,dd
        while q and q[0][0]<=t:
            e,i,r=heapq.heappop(q);active.pop(r.coin);pnl=400*r.net
            equity+=pnl;peak=max(peak,equity);dd=max(dd,(peak-equity)/peak)
            trades.append(dict(coin=r.coin,tf=r.tf,strategy=r.strategy,mix=r.mix,t=str(r.t),end=str(e),side=r.side,pnl=pnl,equity=equity))
    s=signals[signals.mix.ne('solo') if mix else signals.mix.eq('solo')].sort_values(['t','score','coin','tf','strategy'],ascending=[True,False,True,True,True])
    seen=set()
    for i,r in enumerate(s.itertuples()):
        settle(r.t)
        if (r.coin,r.t) in seen:continue
        seen.add((r.coin,r.t))
        if r.coin in active or equity<=0:rejected+=1;continue
        p=Position.open(r.entry,r.stop,r.target)
        z=risk(p,Policy(equity=equity,risk_fraction=.02,aggregate_risk_fraction=.03,max_notional_fraction=10,min_margin=20,extra_cost_rate=.0006),list(active.values()))
        if z['status']!='PASS' or z['notional']<400-1e-6:rejected+=1;continue
        active[r.coin]=dict(symbol=r.coin,notional=400,risk_dollars=400*(abs(r.entry-r.stop)/r.entry+COST))
        if pd.notna(r.end) and r.end<=cutoff:heapq.heappush(q,(r.end,i,r))
    settle(cutoff)
    pnl=[r['pnl'] for r in trades]
    return dict(balance=equity,pnl=equity-300,win_rate=100*sum(p>0 for p in pnl)/len(pnl) if pnl else None,closed=len(pnl),open=len(active),closed_drawdown_pct=100*dd,rejected=rejected),trades
def summarise(root,period):
    out=Path(root);cov={p.name.removesuffix('_coverage.json'):json.loads(p.read_text()) for p in out.glob('*_coverage.json')}
    sels=[pd.read_csv(p) for p in out.glob('*_selected.csv')];sigs=[pd.read_csv(p) for p in out.glob('*_signals.csv.gz')]
    if not sels:return {}
    s=pd.concat(sels,ignore_index=True);v=pd.concat(sigs,ignore_index=True)
    v['t']=pd.to_datetime(v.t,utc=True);v['end']=pd.to_datetime(v.end,utc=True)
    s.to_csv(out/'selected_all.csv',index=False)
    r={'period':period,'coverage':cov,'matrix_rows':sum(c['rows'] for c in cov.values()),'profile_count':len(s),'per_tf':{},'portfolio':{}}
    for k in TF:
        coverage=[z for n,z in cov.items() if n.endswith(f'_{k}m')]
        if not coverage:continue
        r['per_tf'][k]={'coins':len(coverage),'rows':sum(c['rows'] for c in coverage),'selected_solo':int(((s.tf==k)&(s.mix=='solo')).sum()),'selected_mix':int(((s.tf==k)&(s.mix!='solo')).sum())}
        for is_mix in (False,True):
            z,trades=replay(v[v.tf==k],utc(period[-1]),is_mix);r['per_tf'][k]['mix' if is_mix else 'solo']=z
    # Equal universe for comparison: only coins with all six processed.
    required=[k for k in TF if any(n.endswith(f'_{k}m') for n in cov)]
    complete=sorted(coin for coin in {n.rsplit('_',1)[0] for n in cov} if all(f'{coin}_{k}m' in cov for k in required))
    r['portfolio_required_tf']=required
    for is_mix in (False,True):
        z,tt=replay(v[v.coin.isin(complete)],utc(period[-1]),is_mix)
        r['portfolio']['mix' if is_mix else 'solo']=z
        pd.DataFrame(tt).to_csv(out/('portfolio_mix.csv' if is_mix else 'portfolio_solo.csv'),index=False)
    r['complete_coins']=complete
    (out/'report.json').write_text(json.dumps(r,indent=2,allow_nan=False))
    print('SUMMARY',json.dumps({k:v for k,v in r.items() if k!='coverage'},allow_nan=False),flush=True)
    return r
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--months',nargs='+',default=['2026-08','2026-09','2026-10','2026-11']);p.add_argument('--period',nargs=4,default=['2026-08-01','2026-10-01','2026-11-01','2026-12-01']);p.add_argument('--root',default='minute');p.add_argument('--out',default='orbit/multitf_pilot');p.add_argument('--coins',nargs='+');p.add_argument('--workers',type=int,default=6);p.add_argument('--hourly-only',action='store_true');p.add_argument('--summary-only',action='store_true');a=p.parse_args()
    if not a.summary_only:
        buildlib();coins=a.coins or sorted(p.stem for p in Path('perp').glob('*.json'))
        with ProcessPoolExecutor(a.workers) as pool:
            for f in as_completed([pool.submit(process,(c,a.root,a.months,a.period,a.out,a.hourly_only)) for c in coins]):
                try:print('FINISHED',*f.result(),flush=True)
                except Exception as e:print('ERROR',repr(e),flush=True)
    summarise(a.out,a.period)
