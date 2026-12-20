"""Separate 50 x symbol x side x BTC regime x exit settings.
No family voting or shared labels. Fit Jan-Aug, validate Sep-Nov, test Dec.
Historical H1 adaptations, paper only; fixed stops/targets match training and direct replay.
"""
import ctypes,heapq,json,sqlite3
from pathlib import Path
from collections import Counter
import numpy as np,pandas as pd
from orbit.repo50_channels import fifty
from orbit.mixer65 import raw
from orbit.council65 import Position,features,track,H
from orbit.desk65 import Policy,risk,review
from orbit.governance65 import record_feedback,trust
from orbit import year65
from orbit.december65 import START as TEST,END
TRAIN=pd.Timestamp('2026-01-01T00:00Z');VALID=pd.Timestamp('2026-09-01T00:00Z')
COST=.0022
GRID=[(s,t) for s in (.8,1.2,1.8) for t in (2.,2.5,3.)]
def kernel():
    path='/tmp/repo50_individual_kernel.so'
    import subprocess,os,tempfile
    fd,tmp=tempfile.mkstemp(suffix='.so',dir='/tmp');os.close(fd)
    try:
        subprocess.run(['g++','-O3','-shared','-fPIC','orbit/repo50_individual_kernel.cpp','-o',tmp],check=True)
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)
    lib=ctypes.CDLL(path)
    arr=np.ctypeslib.ndpointer(dtype=np.float64,ndim=1,flags='C_CONTIGUOUS')
    ints=np.ctypeslib.ndpointer(dtype=np.int32,ndim=1,flags='C_CONTIGUOUS')
    lib.paths.argtypes=[ctypes.c_int,arr,arr,arr,arr,ctypes.c_int,ctypes.c_double,ctypes.c_double,ctypes.c_double,ints,arr,arr,arr,arr]
    lib.paths.restype=None
    return lib
def outcomes(lib,o,h,l,A,d,s,t):
    n=len(o);e=np.full(n,-1,np.int32);rr,net,stop,target=[np.full(n,np.nan) for _ in range(4)]
    lib.paths(n,*[np.ascontiguousarray(x,dtype=np.float64) for x in (o,h,l,A)],d,s,t,COST,e,rr,net,stop,target)
    return e,rr,net,stop,target
def stats(ids,E,R,stop,start,end):
    # Independently replay each strategy/coin/direction/regime, without overlapping hypotheses.
    free=start;v=[];open_count=0;eligible=0
    for i in ids[(ids>=start)&(ids<end)]:
        if not np.isfinite(stop[i]):continue
        # Exclude risk-infeasible paths (finite stop itself is not enough).
        if i<free:continue
        if E[i]<0 or E[i]>end:
            # Caller uses masks to distinguish invalid paths (stop=nan) and unresolved.
            open_count+=1;break
        eligible+=1;free=E[i];v.append(R[i])
    a=np.asarray(v,float);n=len(a);mu=float(a.mean()) if n else 0.;sd=float(a.std(ddof=1)) if n>1 else 0.
    score=mu*n/(n+15)-.85*sd/max(1,np.sqrt(n))
    return dict(n=n,wins=int((a>0).sum()),mean_R=mu,score=float(score),sum_R=float(a.sum()),open=open_count,pf=float(a[a>0].sum()/-a[a<0].sum()) if (a<0).any() else None)
def selectable(a,b):
    return a['n']>=30 and a['score']>.05 and b['n']>=10 and b['mean_R']>0 and b['score']>-.10
def scan():
    lib=kernel();btc=raw('perp','BTC').loc['2025-12-01':];regime=np.sign((btc[4]/btc[4].rolling(48).mean()-1).where(lambda x:abs(x)>.005,0))
    ticks=pd.read_csv('orbit/universe100.csv').set_index('symbol').tick.to_dict()
    matrix=[];selected=[];signals=[];cache={};coverage={};counts=Counter()
    for p in sorted(Path('perp').glob('*.json')):
        coin=p.stem;x=raw('perp',coin).loc['2025-12-01':];b=btc.reindex(x.index)
        ok=np.isfinite(x[[1,2,3,4,5,7,10]]).all(axis=1)&np.isfinite(b[[1,2,3,4,5,7]]).all(axis=1)
        bad=np.flatnonzero(~ok.to_numpy());j=int(bad[-1]+1) if len(bad) else 0;x=x.iloc[j:];b=b.iloc[j:]
        if len(x)<500:continue
        def arr(z):return np.column_stack([z.index.asi8//10**9,z[[1,2,3,4,5,7]].values])
        a=arr(x);ba=arr(b);delta=2*x[10].to_numpy()/np.maximum(x[7].to_numpy(),1e-12)-1
        rules,A=fifty(a,float(ticks.get(coin,1e-8)),coin,ba,delta)
        ts=x.index;o,h,l,c=a[:,1:5].T;reg=regime.reindex(ts).fillna(0).astype(int).to_numpy()
        cuts=[max(301,int(ts.searchsorted(q))) for q in [TRAIN,VALID,TEST,END]];cuts[-1]=min(len(ts),cuts[-1])
        coverage[coin]={'first':ts[0].isoformat(),'last':ts[-1].isoformat(),'bars':len(ts)}
        bars=x[[1,2,3,4]].rename(columns={1:'open',2:'high',3:'low',4:'close'});cache[coin]=(bars,features(bars))
        for d in [-1,1]:
            books={}
            for s,tp in GRID:
                en,R,net,sl,target=outcomes(lib,o,h,l,A,d,s,tp)
                # distinguish infeasible from valid but unclosed. All entries use closed ATR.
                loss=np.abs(o-sl)/o+COST;reward=np.abs(target-o)/o-COST
                feasible=np.isfinite(loss)&(loss<=.015+1e-12)&(reward/loss>=1.5)
                sl=np.where(feasible,sl,np.nan)
                books[s,tp]=(en,R,net,sl,target)
            for name,v in rules.items():
                ids0=np.flatnonzero(v[:-1]==d)+1;counts[name]+=int(sum(ids0>=cuts[0]))
                for rg in [-1,0,1]:
                    ids=ids0[reg[ids0-1]==rg];variants=[]
                    for s,tp in GRID:
                        en,R,net,sl,target=books[s,tp]
                        A1=stats(ids,en,R,sl,cuts[0],cuts[1]);B=stats(ids,en,R,sl,cuts[1],cuts[2]);C=stats(ids,en,R,sl,cuts[2],cuts[3])
                        # Validation and December are recorded, but selection ranking uses fit only.
                        row=dict(coin=coin,strategy=name,d=d,regime=rg,sl_atr=s,tp_R=tp,raw_signals=int(sum(ids>=cuts[0])),
                                 **{f'{tag}_{k}':z for tag,st in [('fit',A1),('validation',B),('test',C)] for k,z in st.items()})
                        matrix.append(row)
                        if A1['n']>=30 and A1['score']>.05:variants.append((A1['score'],s,tp,A1,B,C,row))
                    if not variants:continue
                    # The best fit, not the best test/validation parameters. No second chances.
                    _,s,tp,a1,b1,c1,row=max(variants,key=lambda z:z[0])
                    if not selectable(a1,b1):continue
                    score=min(a1['score'],b1['mean_R']*b1['n']/(b1['n']+15))
                    selected.append({**row,'selection_score':score})
                    en,R,net,sl,target=books[s,tp]
                    for i in ids[(ids>=cuts[2])&(ids<cuts[3])]:
                        if not np.isfinite(sl[i]):continue
                        signals.append(dict(coin=coin,strategy=name,d=d,regime=rg,t=ts[i],entry=float(o[i]),stop=float(sl[i]),target=float(target[i]),
                            end=ts[en[i]-1]+H if en[i]>=0 else None,net=float(net[i]) if en[i]>=0 else None,
                            score=float(score),n=int(a1['n']+b1['n']),win=float((a1['wins']+b1['wins'])/(a1['n']+b1['n'])),flow=float(delta[i-1]),sl_atr=s,tp_R=tp))
        if len(coverage)%10==0:print('scanned',len(coverage),'selected',len(selected),'test signals',len(signals),flush=True)
    return matrix,selected,signals,cache,coverage,counts

def portfolio(signals,cache,council=False):
    equity=peak=300.;dd=0.;queue=[];active={};trades=[];c=Counter();db=sqlite3.connect(':memory:')
    def settle(t):
        nonlocal equity,peak,dd
        while queue and queue[0][0]<=t:
            end,seq,r,net,z,rep=heapq.heappop(queue);a=active.pop(r['coin']);pnl=a['notional']*net
            equity+=pnl;peak=max(peak,equity);dd=max(dd,(peak-equity)/peak)
            if rep:record_feedback(db,str(seq),rep,{'net_R':net/(abs(r['entry']-r['stop'])/r['entry']+COST),'net_pct':net*100},end.isoformat())
            trades.append(dict(**{k:r[k] for k in ('coin','strategy','d','regime','entry','stop','target','sl_atr','tp_R')},t=r['t'].isoformat(),end=end.isoformat(),pnl=pnl,equity=equity,notional=a['notional'],status=z))
    # One candidate per coin/time: choose highest pre-Dec score, never look at label.
    ordered=sorted(signals,key=lambda r:(r['t'],-r['score'],r['coin'],r['strategy']))
    seen=set()
    for seq,r in enumerate(ordered):
        t=r['t'];settle(t);key=(t,r['coin'])
        if key in seen:c['duplicate']+=1;continue
        seen.add(key);c['unique_candidates']+=1
        if r['coin'] in active:c['overlap']+=1;continue
        if equity<=0:c['risk']+=1;continue
        p=Position.open(r['entry'],r['stop'],r['target'])
        pol=Policy(equity=equity,risk_fraction=.02,aggregate_risk_fraction=.03,max_notional_fraction=10,min_margin=20,extra_cost_rate=.0006)
        s=risk(p,pol,list(active.values()))
        if s['status']!='PASS':c['risk']+=1;continue
        amount=min(s['notional'],400.);rep=None
        if council:
            b,f=cache[r['coin']];d=r['d'];advice=dict(symbol=r['coin'],direction=d,asof=t.isoformat(),variant=r['strategy'],forecast=dict(effective_n=r['n'],score=r['score'],win=r['win'],mean_R=r['score']),recommendation='PAPER_RESEARCH_ONLY',directional_confirmation=True)
            orig=year65.transport(dict(direction=d,variant='individual',trigger_match=1,flow=d*r['flow'],momentum=0))
            def call(req):
                role=req.get('role')
                if role=='SCANNER':return dict(action='APPROVE',argument=f"Independent validated channel {r['strategy']}",evidence_ids=['strategy_votes'],counterargument='Selection on multiple tests may overfit.')
                return orig(req)
            try:rep=review(b,r['coin'],t,p,policy=pol,active=list(active.values()),call=call,learning=advice,govern_db=db,strategy_votes={'strategy':r['strategy'],'score':r['score'],'n':r['n'],'regime':r['regime']})
            except ValueError:c['data']+=1;continue
            c['reviewed']+=1
            if rep['status']!='PAPER_REVIEW_PASS' or rep.get('governance',{}).get('state')!='PAPER_APPROVED':c['council_wait']+=1;continue
            amount=rep['governance']['allocation'];z=track(b,f,t,p,'council',until=END,logs=False)
            end=pd.Timestamp(z['asof']) if z['status']!='OPEN' else None;net=(z['net_pct']-.06)/100;status=z['status']
        else:end=r['end'];net=r['net'];status='TP' if net is not None and net>0 else 'SL'
        c['entered']+=1;active[r['coin']]=dict(symbol=r['coin'],notional=amount,risk_dollars=amount*(p.risk/p.entry+COST))
        if end is not None and end<=END:heapq.heappush(queue,(end,seq,r,net,status,rep))
    settle(END)
    pos=sum(x['pnl'] for x in trades if x['pnl']>0);neg=-sum(x['pnl'] for x in trades if x['pnl']<0)
    return dict(start=300,balance=equity,pnl=equity-300,return_pct=(equity/300-1)*100,drawdown_pct=dd*100,closed=len(trades),wins=sum(x['pnl']>0 for x in trades),win_rate=100*sum(x['pnl']>0 for x in trades)/len(trades) if trades else None,pf=pos/neg if neg else None,open=len(active),counts=dict(c)),trades

if __name__=='__main__':
    matrix,selected,signals,cache,coverage,counts=scan();print('done matrix',len(matrix),'selected',len(selected),'test',len(signals),flush=True)
    df=pd.DataFrame(matrix);df.to_csv('orbit/repo50_individual_matrix.csv.gz',index=False,compression='gzip')
    pd.DataFrame(selected).to_csv('orbit/repo50_individual_selected.csv',index=False)
    direct,dt=portfolio(signals,cache);council,ct=portfolio(signals,cache,True)
    for name,rows in [('direct',dt),('council',ct)]:pd.DataFrame(rows).to_csv(f'orbit/repo50_individual_{name}_trades.csv',index=False)
    report=dict(symbols=len(coverage),strategies=len(counts),evaluated_rows=len(matrix),selected=len(selected),test_signals=len(signals),train='2026-01-01 to 2026-09-01 exclusive',validation='2026-09-01 to 2026-12-01 exclusive',test_start=str(TEST),test_end=str(END),raw_signals=sum(counts.values()),selected_by_strategy=dict(Counter(r['strategy'] for r in selected)),selected_by_coin=dict(Counter(r['coin'] for r in selected)),direct=direct,council=council,coverage=coverage,grid=GRID,split_note='December excluded from selection for this run; previously examined in earlier research, not a pristine unseen holdout',cost=COST)
    Path('orbit/repo50_individual_report.json').write_text(json.dumps(report,indent=2,allow_nan=False))
    print(json.dumps({k:v for k,v in report.items() if k!='coverage'},indent=2),flush=True)
