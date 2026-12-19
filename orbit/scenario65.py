"""Conditional historical scenarios and counterfactual exit plans. Research only."""
import numpy as np
import pandas as pd
from orbit.time_machine65 import H, load_bars

RULES = ('fixed', 'time_6h', 'breakeven_1r', 'trail_1r', 'half_1r')

def paths_from_history(bars, t, entry, horizon=12, n=10000, seed=19):
    t = pd.Timestamp(t)
    if t.tzinfo is None or t != t.floor('h') or not np.isfinite(entry) or entry <= 0 or not 1 <= horizon <= 48 or not 1 <= n <= 50000:
        raise ValueError('Invalid time, price or simulation size')
    t = t.tz_convert('UTC')
    hist = bars.loc[(bars.index >= t-pd.Timedelta(days=60)-H)&(bars.index<t)]
    rel = hist.div(hist.close.shift(), axis=0).iloc[1:]
    v = rel.to_numpy()
    valid = np.isfinite(v).all(axis=1)&(v>0).all(axis=1)
    if valid.sum()<480:
        raise ValueError('Fewer than 480 usable prior hours')
    rng = np.random.default_rng(seed)
    p = np.empty((n,horizon,4))
    base = np.full(n,entry,dtype=float)
    sizes=[]
    for offset in range(0,horizon,3):
        k=min(3,horizon-offset)
        shift=(np.asarray(rel.index.hour)-(t+offset*H).hour+12)%24-12
        complete=np.r_[np.convolve(valid.astype(int),np.ones(k,dtype=int),'valid')==k,np.zeros(k-1,dtype=bool)]
        idx=np.flatnonzero((abs(shift)<=2)&complete)
        if len(idx)<60:
            raise ValueError('Insufficient time-matched blocks')
        sizes.append(len(idx))
        draw=rng.choice(idx,n)
        for j in range(k):
            p[:,offset+j,:]=v[draw+j]*base[:,None]
            base=p[:,offset+j,3]
    return p, {'history_hours':int(valid.sum()),'min_blocks':min(sizes),'seed':seed}

def simulate(paths, entry, stop, target, rule='fixed', fee=.0016):
    if not np.isfinite([entry,stop,target,fee]).all() or min(entry,stop,target)<=0 or (target-entry)*(stop-entry)>=0 or fee<0 or rule not in RULES:
        raise ValueError('Invalid exit plan')
    n,h,_=paths.shape
    if not n or not h or not np.isfinite(paths).all() or (paths<=0).any():
        raise ValueError('Invalid OHLC paths')
    d=1 if target>entry else -1
    risk=abs(stop-entry)
    target_r=abs(target-entry)/risk
    if rule=='half_1r' and target_r<=1:
        raise ValueError('Partial plan requires target beyond 1R')
    # Express all prices in signed risk units; positive is favorable.
    x=(paths-entry)*d/risk
    s=np.full(n,-1.)
    rem=np.ones(n)
    pnl=np.zeros(n)
    when=np.zeros(n,dtype=int)
    why=np.full(n,'TIME',dtype='<U5')
    partial=np.zeros(n,dtype=bool)
    mfe=np.zeros(n); mae=np.zeros(n)
    last=np.zeros(n)
    limit=min(6,h) if rule=='time_6h' else h
    for j in range(limit):
        o,hi,lo,c=x[:,j,:].T
        a=np.minimum(hi,lo); f=np.maximum(hi,lo)
        active=rem>0
        # Entire final bar may include post-exit highs/lows. Treat as bounds.
        mfe[active]=np.maximum(mfe[active],f[active])
        mae[active]=np.minimum(mae[active],a[active])
        sl=active&(a<=s)
        tp=active&~sl&(f>=target_r)
        # For a target reached, 1R partial is credited first. Stop wins ambiguity.
        half=active&~sl&~partial&(f>=1)&(rule=='half_1r')
        pnl[half]+=.5; rem[half]=.5; partial[half]=True
        fill=np.where(sl,np.minimum(o,s),target_r)
        done=sl|tp
        pnl[done]+=rem[done]*fill[done]; rem[done]=0
        last[done]=fill[done]; when[done]=j+1
        why[sl]='STOP'; why[tp]='TP'
        active=rem>0
        # Tightening is based on completed bars and only applies next bar.
        if rule in ('breakeven_1r','trail_1r'):
            trigger=active&(c>=1)
            proposal=c-1 if rule=='trail_1r' else np.zeros(n)
            s[trigger]=np.maximum(s[trigger],proposal[trigger])
        if rule=='half_1r':
            s[active&partial]=np.maximum(s[active&partial],0)
        if j==limit-1:
            pnl[active]+=rem[active]*c[active]
            last[active]=c[active]; when[active]=j+1; rem[active]=0
    return dict(net=pnl*risk/entry-fee, hour=when, reason=why,
                last=entry+last*risk*d, partial=partial,mfe=mfe,mae=mae)

def stats(r, fee=.0016):
    v=r['net']; k=max(1,int(np.ceil(len(v)*.05)))
    return {'mean_net_pct':float(v.mean()*100),'positive':float((v>0).mean()),
      'p05_pct':float(np.quantile(v,.05)*100),'p50_pct':float(np.quantile(v,.5)*100),
      'p95_pct':float(np.quantile(v,.95)*100),'worst_sample_pct':float(v.min()*100),
      'best_sample_pct':float(v.max()*100),'cvar05_pct':float(np.sort(v)[:k].mean()*100),
      'tp':float((r['reason']=='TP').mean()),'stop':float((r['reason']=='STOP').mean()),
      'timeout':float((r['reason']=='TIME').mean()),'median_exit_hour':float(np.median(r['hour'])),
      'partial_probability':float(r['partial'].mean()),
      'mean_net_double_cost_pct':float((v-fee).mean()*100)}

def analyze_scenarios(bars,t,entry,stop,target,horizon=12,n=10000,seed=19,fee=.0016):
    p,meta=paths_from_history(bars,t,entry,horizon,n,seed)
    d=1 if target>entry else -1
    risk=abs(entry-stop)
    results={}
    examples={}
    for rule in RULES:
        if rule=='half_1r' and abs(target-entry)<=risk: continue
        r=simulate(p,entry,stop,target,rule,fee)
        results[rule]=stats(r,fee)
        order=np.argsort(r['net'],kind='stable')
        examples[rule]={}
        for name,q in [('worst_sample',0),('adverse_p05',.05),('median',.5),('favorable_p95',.95),('best_sample',1)]:
            i=order[round(q*(n-1))]
            j=int(r['hour'][i])
            examples[rule][name]={'net_pct':float(r['net'][i]*100),'exit_hour':j,
              'last_fill':float(r['last'][i]),'reason':str(r['reason'][i]),
              'partial_taken':bool(r['partial'][i]),
              'mfe_upper_r':float(r['mfe'][i]),'mae_lower_r':float(r['mae'][i]),
              'close_path':[float(entry)]+p[i,:j,3].tolist()}
    fan=[]
    for j in range(horizon):
        q=np.quantile(p[:,j,3],[.05,.25,.5,.75,.95])
        fan.append(dict(hour=j+1,**{k:float(v) for k,v in zip(('p05','p25','p50','p75','p95'),q)}))
    # Explicit out-of-sample hypothetical gap; no assigned probability.
    gap=max(entry*.001,entry-d*2*risk)
    rules={
       'fixed':{'initial_stop':stop,'target':target,'max_hours':horizon},
       'time_6h':{'initial_stop':stop,'target':target,'max_hours':min(horizon,6)},
       'breakeven_1r':{'initial_stop':stop,'target':target,'trigger_close':entry+d*risk,
                      'next_bar_stop':entry,'max_hours':horizon},
       'trail_1r':{'initial_stop':stop,'target':target,'trigger_close':entry+d*risk,
                   'trail_distance':risk,'update':'next bar; never loosen','max_hours':horizon},
       'half_1r':{'initial_stop':stop,'target':target,'partial_target':entry+d*risk,
                  'partial_fraction':.5,'next_bar_stop_after_partial':entry,'max_hours':horizon}}
    return {'paths':n,**meta,'horizon_hours':horizon,'price_fan':fan,'exit_plans':results,
       'exit_rules':{k:rules[k] for k in results},'initial_risk_pct':risk/entry*100,
       'entry_price_stop_net_pct':-fee*100,
       'representative_paths':examples,'stress':{'scenario':'instant adverse 2R gap; double costs',
       'fill':gap,'net_pct':float((d*(gap/entry-1)-2*fee)*100),'probability':None},
       'assumptions':['Historical resampling is not a calibrated prediction.',
       'Same-bar stop priority; stop gaps fill at worse opening price; limit fills assumed.',
       'MFE/MAE bounds include entire exit candle; close path may include post-exit movement.',
       'Funding, liquidity, slippage beyond gaps, margin liquidation and news not modeled.',
       'Price fan is unconditional on remaining in the position; plans use identical simulated paths.']}

def historical_compare(trades,archive):
    rows=[]; cache={}
    for r in trades.sort_values('t').itertuples():
        try:
            if r.coin not in cache: cache[r.coin]=load_bars(archive,r.coin)
            b=cache[r.coin]
            # Require past data as would have been available and the full evaluation horizon.
            p,_=paths_from_history(b,r.t,r.entry,12,1)
            future=b.reindex(pd.date_range(r.t,periods=12,freq='h')).to_numpy()[None,:,:]
            if not np.isfinite(future).all(): continue
            for rule in RULES:
                if rule=='half_1r' and abs(r.target-r.entry)<=abs(r.stop-r.entry): continue
                x=simulate(future,r.entry,r.stop,r.target,rule)
                rows.append(dict(coin=r.coin,t=r.t,group=r.group,rule=rule,net_pct=float(x['net'][0]*100),exit_hour=int(x['hour'][0]),reason=x['reason'][0]))
        except ValueError:
            continue
    return pd.DataFrame(rows)

if __name__=='__main__':
    t=pd.read_csv('orbit/short24_far.csv',parse_dates=['t'])
    r=historical_compare(t,'perp')
    r.to_csv('orbit/scenario65_results.csv',index=False)
    print(r.groupby(['group','rule']).net_pct.agg(n='size',mean='mean',positive=lambda v:(v>0).mean(),worst='min').round(3))
    print(r.groupby('rule').net_pct.agg(n='size',mean='mean',positive=lambda v:(v>0).mean(),worst='min').round(3))
