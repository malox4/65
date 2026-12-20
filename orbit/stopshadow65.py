"""Paper-only stop-removal diagnostic. Selection uses Aug-Oct; entry test is November.
Actual minute bars for TP/SL ordering and adverse excursions. No exchange orders.
"""
import argparse,json,math
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor,as_completed
import numpy as np,pandas as pd
from orbit.multitf65 import load_minute,aggregate,arr,contiguous,closed_values,trend
from orbit.repo50_channels import fifty,native_series
from orbit.repo50_individual import GRID,COST
ROOT='minute'; MONTHS=['2026-08','2026-09','2026-10','2026-11']
FIT=pd.Timestamp('2026-08-01',tz='UTC');VAL=pd.Timestamp('2026-10-01',tz='UTC');TEST=pd.Timestamp('2026-11-01',tz='UTC');END=pd.Timestamp('2026-12-01',tz='UTC')
FAV='1000PEPE'; NOTIONAL=400.; MARGIN=20.; START=300.; MM=.005
def calm(coin):
    z=load_minute(coin,MONTHS[:3],ROOT)
    if z is None or len(z)<.98*92*1440:return None
    a=aggregate(z,1,5);b=aggregate(z,1,60)
    v=z[7].resample('D').sum()
    r5=(a[2]-a[3])/a[1];r60=(b[2]-b[3])/b[1]
    return dict(coin=coin,days=len(v),median_daily_volume=float(v.median()),p99_5m=float(r5.quantile(.99)),p95_1h=float(r60.quantile(.95)),shock_1h_pct=float((r60>=.03).mean()*100),shock_5m_pct=float((r5>=.015).mean()*100))
def select_coins():
    coins=sorted(set(p.stem for p in Path('perp').glob('*.json'))|{FAV})
    with ProcessPoolExecutor(8) as p: rows=[x for x in p.map(calm,coins) if x]
    x=pd.DataFrame(rows);x['liquid']=x.median_daily_volume>=15e6
    x['calm_score']=sum(w*x[k].rank(pct=True,method='average') for k,w in [('p99_5m',.35),('p95_1h',.30),('shock_1h_pct',.25),('shock_5m_pct',.10)])
    x['rank']=x.calm_score.rank(method='min').astype(int)
    x=x.sort_values('calm_score');chosen=x[x.liquid & x.coin.ne(FAV)].head(19).coin.tolist()+[FAV]
    x['selected']=x.coin.isin(chosen);x.to_csv('orbit/stopshadow_universe.csv',index=False)
    print('CHOSEN',chosen,flush=True);print(x[x.selected].to_string(index=False),flush=True)
    return chosen
if __name__=='__main__':select_coins()

def frames_for(coin):
    from orbit.mixer65 import raw
    from orbit.multitf65 import TF
    m=load_minute(coin,MONTHS,ROOT);b=load_minute('BTC',MONTHS,ROOT)
    frames={k:aggregate(m,1,k) for k in TF if k<60}
    btc={k:aggregate(b,1,k) for k in TF if k<60}
    h1=aggregate(m,1,60) if coin==FAV else raw('perp',coin).loc[:END-pd.Timedelta(hours=1)].dropna()
    bh1=raw('perp','BTC').loc[:END-pd.Timedelta(hours=1)].dropna()
    frames.update({k:aggregate(h1,60,k) for k in (60,240)});btc.update({k:aggregate(bh1,60,k) for k in (60,240)})
    return frames,btc,h1,bh1

def pepe_matrix():
    from orbit.multitf65 import evaluate,buildlib,getlib
    buildlib();lib,paths=getlib()
    frames,btc,h1,bh1=frames_for(FAV)
    out=Path('orbit/stopshadow_pepe');out.mkdir(exist_ok=True)
    for k in sorted(frames,reverse=True):
        rows,_,_,cov=evaluate(FAV,k,frames[k],btc[k],h1,bh1,frames,[FIT,VAL,TEST,END],1e-7,lib,paths)
        if rows:pd.DataFrame(rows).to_csv(out/f'{FAV}_{k}m_matrix.csv.gz',index=False,compression='gzip')
        print('PEPE',k,len(rows),flush=True)

def choose_profiles(coin):
    base=Path('orbit/stopshadow_pepe' if coin==FAV else 'orbit/multitf_pilot')
    cols=['coin','tf','strategy','side','regime','mix','sl_atr','tp_R','fit_n','fit_wins','fit_mean_R','fit_score','validation_n','validation_wins','validation_mean_R','validation_score']
    x=pd.concat([pd.read_csv(p,usecols=cols) for p in base.glob(f'{coin}_*m_matrix.csv.gz')],ignore_index=True)
    # Independently choose best exit parameters per profile, using fit alone.
    k=['coin','tf','strategy','side','regime','mix']
    x=x[x.fit_n>=20].sort_values(['fit_score','sl_atr','tp_R'],ascending=[False,True,True],kind='stable').drop_duplicates(k)
    x=x[x.validation_n>=10].copy()
    x['validated']=(x.fit_n>=30)&(x.fit_score>.05)&(x.validation_mean_R>0)&(x.validation_score>-.10)
    x['quality']=np.minimum(x.fit_score,x.validation_score)
    # One exploratory profile per direction, never use November outcomes
    x=x.sort_values(['validated','quality','fit_n','tf','strategy'],ascending=[False,False,False,False,True]).drop_duplicates('side')
    return x

def candidates(coin):
    profiles=choose_profiles(coin)
    if profiles.empty:return [],[]
    frames,btc,h1,bh1=frames_for(coin)
    context=(native_series(arr(h1),60),native_series(arr(aggregate(h1,60,240)),240),native_series(arr(bh1),60))
    ratio=bh1[4]/bh1[4].rolling(48).mean()-1
    tick=float(pd.read_csv('orbit/universe100.csv').set_index('symbol').tick.get(coin,1e-7))
    out=[]
    for tf,g in profiles.groupby('tf'):
        tf=int(tf);x,b=contiguous(frames[tf],btc[tf],tf);ts=x.index
        dlt=2*x[10].to_numpy()/np.maximum(x[7].to_numpy(),1e-12)-1
        rules,A=fifty(arr(x),tick,coin,arr(b),dlt,context,tf)
        rg=closed_values(ts,bh1.index,np.sign(ratio.where(abs(ratio)>.005,0)).fillna(0).to_numpy(),60)
        for p in g.itertuples():
            d=int(p.side);ids=np.flatnonzero(rules[p.strategy][:-1]==d)+1
            ids=ids[(ts[ids]>=TEST)&(ts[ids]<END)&(rg[ids]==p.regime)]
            if p.mix!='solo':
                for kk in p.mix.replace('align_','').split('_'):
                    m=int(kk[:-1]);v=closed_values(ts,frames[m].index,trend(frames[m]),m);ids=ids[v[ids]==d]
            for i in ids:
                e=float(x[1].iloc[i]);r=max(.004*e,p.sl_atr*A[i-1]);s=e-d*r;t=e+d*r*p.tp_R
                if not math.isfinite(r) or s<=0 or t<=0 or r/e+COST>.015+1e-12 or (p.tp_R*r/e-COST)/(r/e+COST)<1.5:continue
                out.append(dict(coin=coin,tf=tf,strategy=p.strategy,side=d,regime=int(p.regime),mix=p.mix,t=ts[i],entry=e,stop=s,target=t,quality=p.quality,validated=bool(p.validated)))
    return profiles.to_dict('records'),out

def gen_candidates():
    pepe_matrix()
    univ=pd.read_csv('orbit/stopshadow_universe.csv');coins=univ.loc[univ.selected,'coin'].tolist();pp=[];ss=[]
    with ProcessPoolExecutor(7) as p:
        fs={p.submit(candidates,c):c for c in coins}
        for f in as_completed(fs):
            a,b=f.result();pp.extend(a);ss.extend(b);print('signals',fs[f],len(a),len(b),flush=True)
    pd.DataFrame(pp).to_csv('orbit/stopshadow_profiles.csv',index=False)
    pd.DataFrame(ss).sort_values(['t','quality'],ascending=[True,False]).to_csv('orbit/stopshadow_signals.csv',index=False)

def followup(coins):
    # Use only the shared contiguous daily archive through the last day available for every coin.
    days=[]
    for day in range(1,19):
        d=f'2026-12-{day:02d}'
        if not all((Path('minute_daily')/f'{c}USDT-1m-{d}.zip').exists() for c in coins):break
        days.append(d)
    def load(c):
        x=load_minute(c,['2026-11'],ROOT)
        if days:
            ds=[]
            for d in days:
                p=Path('minute_daily')/f'{c}USDT-1m-{d}.zip'
                f=pd.read_csv(p,header=0,usecols=[0,1,2,3,4,5,7,10]);f.columns=[0,1,2,3,4,5,7,10];f=f.astype(float);f.index=pd.to_datetime(f[0],unit='ms',utc=True);ds.append(f)
            x=pd.concat([x]+ds).sort_index()
        return x[~x.index.duplicated()]
    data={c:load(c) for c in coins}
    cutoff=END+pd.Timedelta(days=len(days));ix=pd.date_range(TEST,cutoff,freq='min',inclusive='left')
    for c,x in data.items():
        x=x.reindex(ix)
        if not np.isfinite(x[[1,2,3,4]].to_numpy()).all():raise ValueError('Gap in minute data '+c)
        data[c]=x[[1,2,3,4]].to_numpy(float)
    return ix,data,cutoff

def first(mask):
    k=np.flatnonzero(mask)
    return int(k[0]) if len(k) else None

def paired_path(r,ix,bars):
    i=int(ix.searchsorted(r.t));a=bars[i:];e=r.entry;d=r.side
    adverse=a[:,2] if d==1 else a[:,1]
    favorable=a[:,1] if d==1 else a[:,2]
    sl=first(d*(adverse-r.stop)<=0);tp=first(d*(favorable-r.target)>=0)
    stopped=sl is not None and (tp is None or sl<=tp)
    if stopped:
        k=sl;fill=min(a[k,0],r.stop) if d==1 else max(a[k,0],r.stop)
        baseline='SL'
    elif tp is not None:k=tp;fill=r.target;baseline='TP'
    else:k=len(a)-1;fill=a[-1,3];baseline='OPEN'
    upto=tp+1 if tp is not None else len(a)
    mae=max(0,float(np.max(-d*(adverse[:upto]/e-1))))
    stress=first(-d*(adverse[:upto]/e-1)>=.045)
    return dict(coin=r.coin,tf=r.tf,strategy=r.strategy,side=d,mix=r.mix,t=str(r.t),entry=e,stop=r.stop,target=r.target,validated=bool(r.validated),
      base_exit=baseline,base_end=str(ix[i+k]+pd.Timedelta(minutes=1)),base_net=NOTIONAL*(d*(fill/e-1)-COST),
      tp_time=str(ix[i+tp]+pd.Timedelta(minutes=1)) if tp is not None else None,
      after_stop=bool(stopped and tp is not None and tp>sl),same_minute=bool(stopped and tp==sl),
      recovery_hours=((tp-sl)/60 if stopped and tp is not None and tp>sl else None),
      mae_pct=100*mae,stress_45=stress is not None,shadow_net=NOTIONAL*(d*((r.target if tp is not None else a[-1,3])/e-1)-COST))

def paired(signals,ix,data):
    # Same-entry diagnostic, one hypothesis at a time per coin until baseline exits.
    rows=[];busy={}
    for r in signals.sort_values(['t','quality'],ascending=[True,False]).itertuples():
        if r.t<busy.get(r.coin,TEST):continue
        z=paired_path(r,ix,data[r.coin]);busy[r.coin]=pd.Timestamp(z['base_end']);rows.append(z)
    return pd.DataFrame(rows)

def portfolio(signals,ix,data,with_stop):
    by={}
    for r in signals.sort_values(['t','quality'],ascending=[True,False]).itertuples():
        by.setdefault(int(ix.searchsorted(r.t)),[]).append(r)
    cash=peak=START;maxdd=0.;active={};trades=[];reject=0;halt=False;liq=0
    def unreal(pos,px):return pos['q']*pos['side']*(px-pos['entry'])-NOTIONAL*COST/2
    def eq_at(k,col):return cash+sum(unreal(p,data[c][k,col]) for c,p in active.items())
    def close(c,k,price,why):
        nonlocal cash
        p=active.pop(c);cash+=unreal(p,price)
        trades.append(dict(coin=c,side=p['side'],tf=p['tf'],strategy=p['strategy'],mix=p['mix'],t=str(ix[p['i']]),end=str(ix[k]+pd.Timedelta(minutes=1)),entry=p['entry'],exit=price,stop=p['stop'],target=p['target'],status=why,pnl=p['q']*p['side']*(price-p['entry'])-NOTIONAL*COST,wallet=cash,mae_pct=100*p['mae']))
    for k in range(len(ix)):
        if halt:break
        for r in by.get(k,[]):
            e=eq_at(k,0);planned=NOTIONAL*(abs(r.entry-r.stop)/r.entry+COST)
            # Identical paper exposure gate, not an actual risk bound when SL is disabled.
            if r.coin in active or len(active)>=3 or e < MARGIN*(len(active)+1) or planned>e*.02+1e-9 or sum(p['planned'] for p in active.values())+planned>e*.03+1e-9:
                reject+=1;continue
            price=data[r.coin][k,0]
            if not np.isclose(price,r.entry,rtol=1e-7,atol=1e-10):reject+=1;continue
            cash-=NOTIONAL*COST/2;active[r.coin]=dict(i=k,entry=price,side=r.side,stop=r.stop,target=r.target,q=NOTIONAL/price,planned=planned,mae=0.,strategy=r.strategy,tf=r.tf,mix=r.mix)
        worst={}
        for c,p in active.items():
            a=data[c][k];w=a[2] if p['side']==1 else a[1]
            # In the stop run adverse excursion is bounded at stop unless a gap opens beyond it.
            if with_stop and p['side']*(w-p['stop'])<=0:w=min(a[0],p['stop']) if p['side']==1 else max(a[0],p['stop'])
            worst[c]=w;p['mae']=max(p['mae'],-p['side']*(w/p['entry']-1))
        eq_worst=cash+sum(unreal(p,worst[c]) for c,p in active.items())
        maxdd=max(maxdd,(peak-eq_worst)/peak)
        # Conservative OHLC worst-price cross-margin stress proxy. Not an exchange liquidation simulation.
        maintenance=MM*sum(p['q']*worst[c] for c,p in active.items())
        if active and eq_worst<=maintenance:
            liq+=1
            for c in list(active):close(c,k,worst[c],'CROSS_STRESS')
            halt=True;break
        for c,p in list(active.items()):
            a=data[c][k];d=p['side'];adv=a[2] if d==1 else a[1];fav=a[1] if d==1 else a[2]
            if with_stop and d*(adv-p['stop'])<=0:close(c,k,min(a[0],p['stop']) if d==1 else max(a[0],p['stop']),'SL')
            elif d*(fav-p['target'])>=0:close(c,k,p['target'],'TP')
        end_eq=eq_at(k,3);peak=max(peak,end_eq);maxdd=max(maxdd,(peak-end_eq)/peak)
    final=eq_at(len(ix)-1,3)
    out=[dict(coin=c,side=p['side'],entry=p['entry'],last=float(data[c][-1,3]),unrealized_net=unreal(p,data[c][-1,3])-NOTIONAL*COST/2,mae_pct=p['mae']*100) for c,p in active.items()]
    return dict(wallet=cash,equity=final,pnl=final-START,max_intraminute_stress_drawdown_pct=100*maxdd,closed=len(trades),wins=sum(x['pnl']>0 for x in trades),open=len(out),rejected=reject,cross_stress_events=liq,open_positions=out),pd.DataFrame(trades)

def report():
    coins=pd.read_csv('orbit/stopshadow_universe.csv').query('selected').coin.tolist()
    ix,data,cutoff=followup(coins)
    signals=pd.read_csv('orbit/stopshadow_signals.csv');signals['t']=pd.to_datetime(signals.t,utc=True)
    pairs=paired(signals,ix,data);pairs.to_csv('orbit/stopshadow_paired.csv',index=False)
    stopped=pairs[pairs.base_exit=='SL'];later=stopped[stopped.after_stop]
    summary=dict(coins=coins,cohort_start=str(TEST),cohort_end=str(END),followup_end=str(cutoff),raw_candidates=len(signals),paired=len(pairs),baseline_sl=len(stopped),baseline_tp=int((pairs.base_exit=='TP').sum()),baseline_open=int((pairs.base_exit=='OPEN').sum()),later_tp=len(later),same_minute=int(stopped.same_minute.sum()),later_tp_before_45=int((~later.stress_45).sum()),median_recovery_hours=float(later.recovery_hours.median()) if len(later) else None,median_mae_later_tp_pct=float(later.mae_pct.median()) if len(later) else None,max_mae_later_tp_pct=float(later.mae_pct.max()) if len(later) else None,stopped_not_later_tp=len(stopped)-len(later),by_coin={})
    for c,g in pairs.groupby('coin'):
        s=g[g.base_exit=='SL'];l=s[s.after_stop]
        summary['by_coin'][c]=dict(paired=len(g),sl=len(s),tp=int((g.base_exit=='TP').sum()),later_tp=len(l),later_tp_before_45=int((~l.stress_45).sum()),median_recovery_hours=float(l.recovery_hours.median()) if len(l) else None,max_mae_pct=float(g.mae_pct.max()))
    for mode in [True,False]:
        k='stop' if mode else 'tp_only';z,t=portfolio(signals,ix,data,mode);summary[k]=z;t.to_csv(f'orbit/stopshadow_{k}_trades.csv',index=False)
    Path('orbit/stopshadow_report.json').write_text(json.dumps(summary,indent=2,allow_nan=False,default=lambda x:x.item()))
    print(json.dumps({k:v for k,v in summary.items() if k!='by_coin'},indent=2,default=lambda x:x.item()),flush=True)

def reclaim_candidates(signals,ix,data):
    """Exploratory correction: old SL becomes observation level, not live stop removal.
    Wait for a fully closed 5m reclaim after initial sweep, then new entry and a
    structural SL beyond the observed extreme. Pending entries expire after 24h.
    Never enter after original TP; no fixed time exit after entry.
    """
    out=[]
    for r in signals.itertuples():
        i=int(ix.searchsorted(r.t));a=data[r.coin];d=r.side
        adverse=a[:,2] if d==1 else a[:,1];favorable=a[:,1] if d==1 else a[:,2]
        stop=first(d*(adverse[i:]-r.stop)<=0);tp=first(d*(favorable[i:]-r.target)>=0)
        if stop is None or (tp is not None and tp<=stop):continue
        j=i+stop
        # First complete UTC 5m bar after the touch, include touch bar if it closes later.
        last=min(len(ix)-2,j+1440,i+tp-1 if tp is not None else len(ix)-2)
        indices=np.arange(j+(4-j%5),last+1,5)
        reclaim=indices[d*(a[indices,3]-r.stop)>0]
        if not len(reclaim):continue
        k=int(reclaim[0])+1
        if ix[k]>=END:continue # comparable November entry cohort
        e=float(a[k,0]);ext=float(np.min(adverse[j:k]) if d==1 else np.max(adverse[j:k]))
        s=ext-d*.001*e
        risk=d*(e-s)/e+COST;reward=d*(r.target-e)/e-COST
        if s<=0 or risk<=COST or risk>.015+1e-12 or reward/risk<1.5:continue
        out.append(dict(coin=r.coin,tf=r.tf,strategy=r.strategy,side=d,regime=r.regime,mix=r.mix,t=ix[k],entry=e,stop=s,target=r.target,quality=r.quality,validated=r.validated,original_t=str(r.t),original_entry=r.entry,original_stop=r.stop))
    return pd.DataFrame(out)

def reclaim_report():
    coins=pd.read_csv('orbit/stopshadow_universe.csv').query('selected').coin.tolist()
    ix,data,cutoff=followup(coins)
    s=pd.read_csv('orbit/stopshadow_signals.csv');s.t=pd.to_datetime(s.t,utc=True)
    new=reclaim_candidates(s,ix,data);new.to_csv('orbit/stopshadow_reclaim_signals.csv',index=False)
    z,t=portfolio(new,ix,data,True);t.to_csv('orbit/stopshadow_reclaim_trades.csv',index=False)
    summary={'exploratory_same_test_period':True,'candidate_count':len(new),'portfolio':z}
    Path('orbit/stopshadow_reclaim_report.json').write_text(json.dumps(summary,indent=2,allow_nan=False,default=lambda x:x.item()))
    print(summary)
