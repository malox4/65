"""Walk-forward contextual paper desk. Outcomes of shadow plans are learned ONLY once
their exits are observable. No exchange calls, no live signals, no LLM API costs.
"""
import argparse, heapq, json, math
from pathlib import Path
import numpy as np
import pandas as pd
from orbit.council65 import Position,features,record,trend,track,H
from orbit.mixer65 import raw,PERIODS
from orbit.pullback65 import signals
from orbit.desk65 import Policy
from orbit.desk65_replay import simulate

FEE=.0016
FEATURES=('trigger_match','trigger_pullback','h1','h4','d1','flow','momentum','btc','volume','atr')
# Gate and feature weights pre-specified before replay; no retrospective winner choice.
WEIGHTS=np.array([1.5,1.,1.5,1.2,1.,2.,1.,.8,.6,.6])
def vector(x):return np.asarray([x[k] for k in FEATURES],dtype=float)
def context(b,a,f,t,d,trigger,origin,btc):
    i=b.index.get_loc(t)-1
    row=f.loc[t]; h=record(row,'1h')
    if h is None or i<24:return None
    volume=a[7].iloc[i];median=a[7].iloc[i-24:i].median()
    if not np.isfinite([volume,median,a[10].iloc[i]]).all() or min(volume,median)<=0:return None
    btrend=btc.get(t,np.nan)
    if not np.isfinite(btrend):return None
    return dict(trigger_match=float(d==origin),trigger_pullback=float(trigger=='pullback'),
       h1=d*trend(h),h4=d*trend(record(row,'4h')),d1=d*trend(record(row,'24h')),
       flow=float(np.clip(d*(a[10].iloc[i]/volume-.5)*5,-1,1)),
       momentum=float(np.clip(d*h.momentum/(h.atr/h.close),-2,2)/2),
       btc=float(d*btrend),volume=float(np.clip(np.log(volume/median),-1,2)/2),
       atr=float(np.clip(h.atr/h.close/.03,0,2)))
def candidates(root,frozen,*,unlimited_pullback=False,start=None,end=None,symbols=None):
    btc=raw(root,'BTC')[4];btc=np.sign(btc-btc.rolling(48).mean());btc.index+=H
    out=[]
    groups=dict(tuple(frozen.groupby('coin')))
    for coin in (sorted(groups) if symbols is None else sorted(symbols)):
        group=groups.get(coin,frozen.iloc[:0])
        a=raw(root,coin);b=a[[1,2,3,4]].rename(columns={1:'open',2:'high',3:'low',4:'close'});f=features(b)
        # The existing sweep opportunities are frozen. Also select first independent
        # EMA-recross opportunity per UTC calendar month by default; replay may opt into every trigger.
        opportunities={}
        for r in group.itertuples():opportunities[r.t]=dict(origin=int(r.direction),trigger='sweep',entry=r.entry,stop=r.stop,target=r.target,group=r.group)
        pb=signals(b);seen=set()
        for i in np.flatnonzero(pb.dir.fillna(0).to_numpy()):
            j=i+1
            if j>=len(b):continue
            t=b.index[j];month=t.strftime('%Y-%m')
            if (start is not None and t<start) or (end is not None and t>=end):continue
            if (not unlimited_pullback and month in seen) or t in opportunities or not np.isfinite(b.open.iloc[j]):continue
            g=next((g for g,(s,e) in PERIODS.items() if pd.Timestamp(s,tz='UTC')<=t<pd.Timestamp(e,tz='UTC')),None)
            if not g:continue
            d=int(pb.dir.iloc[i]);entry=float(b.open.iloc[j]);risk=float(pb.atr.iloc[i])*1.2
            if not .004<=risk/entry<=.03:continue
            seen.add(month);opportunities[t]=dict(origin=d,trigger='pullback',entry=entry,stop=entry-d*risk,target=entry+d*2*risk,group=g)
        for t,o in sorted(opportunities.items()):
            if (start is not None and t<start) or (end is not None and t>=end):continue
            if t not in f.index or t not in b.index or not np.isfinite(b.loc[t,'open']):continue
            e=float(b.loc[t,'open']);i=b.index.get_loc(t)-1;h=record(f.loc[t],'1h')
            if h is None:continue
            # Ensure reported fills and archive agree; never substitute a future closing quote.
            if abs(e/o['entry']-1)>1e-6:continue
            plans=[('original',o['origin'],o['stop'],o['target'])]
            for d in [-1,1]:
                rr=1.2*float(h.atr)
                plans.append(('atr',d,e-d*rr,e+d*2*rr))
                previous=b.iloc[max(0,i-2):i+1]
                sl=float(previous.low.min()-.15*h.atr if d==1 else previous.high.max()+.15*h.atr)
                rr=d*(e-sl)
                plans.append(('structure',d,sl,e+d*2.5*rr))
            for variant,d,sl,tp in plans:
                risk=d*(e-sl)
                if not .004<=risk/e<=.035 or min(sl,tp)<=0:continue
                ctx=context(b,a,f,t,d,o['trigger'],o['origin'],btc)
                if ctx is None:continue
                p=Position.open(e,sl,tp)
                z=track(b,f,t,p,'council',until=end,logs=True)
                bars=b.loc[(b.index>=t)&(b.index<pd.Timestamp(z['asof']))]
                if len(bars):
                    fav=bars.high.max() if d==1 else bars.low.min();adv=bars.low.min() if d==1 else bars.high.max()
                    mfe=max(0.,d*(fav-e)/risk);mae=max(0.,-d*(adv-e)/risk)
                else:mfe=0.;mae=0.
                if z['status']=='SL':
                    initial=abs(z['position']['stop']-sl)<1e-10
                    reason='INITIAL_STOP' if initial else 'ADJUSTED_STOP'
                else:reason=z['status']
                # Terminal candle range is an envelope (intrabar ordering not known).
                last=z['events'][-1]['action'] if z['events'] else 'NONE'
                post='unresolved' if z['status']=='OPEN' else ('profitable' if z['net_pct']>0 else
                    'thesis_invalidated_before_1R' if mfe<1 else 'gave_back_favorable_excursion')
                out.append(dict(coin=coin,t=t.isoformat(),group=o['group'],trigger=o['trigger'],origin=o['origin'],
                    variant=variant,direction=d,entry=e,stop=sl,target=tp,**ctx,status=z['status'],end=z['asof'],
                    net=z['net_pct'],net_R=(z['net_pct']/100)/(risk/e+FEE),hours=z['hours'],
                    mfe_R=mfe,mae_R=mae,exit_reason=reason,postmortem=post,changes=z['changes'],last_action=last))
    return pd.DataFrame(out)

class Learner:
    """Nearest historical context, shrink toward zero; training uses shadow labels too."""
    def __init__(self,recent_days=None):self.history={};self.pending=[];self.seq=0;self.recent_days=recent_days;self.asof=None
    def register(self,row):
        if row.status=='OPEN':return
        self.seq+=1;heapq.heappush(self.pending,(pd.Timestamp(row.end),self.seq,row))
    def advance(self,t):
        self.asof=t
        while self.pending and self.pending[0][0]<=t:
            _,_,r=heapq.heappop(self.pending);self.history.setdefault(r.variant,[]).append((vector(r._asdict()),r.net_R,r.net>0,r.coin,pd.Timestamp(r.end)))
    def predict(self,r):
        hist=self.history.get(r.variant,[])
        if self.recent_days is not None:
            cutoff=self.asof-pd.Timedelta(days=self.recent_days)
            hist=[x for x in hist if x[4]>=cutoff]
        if len(hist)<35:return dict(n=len(hist),mean_R=0.,win=0.,score=-999.,effective_n=0.)
        vals=np.array([x[0] for x in hist]);x=vector(r._asdict())
        dist=np.sum((vals-x)**2*WEIGHTS,axis=1)
        ix=np.argsort(dist,kind='stable')[:60]
        weights=np.exp(-dist[ix]/2.5);ys=np.array([hist[j][1] for j in ix]);wins=np.array([hist[j][2] for j in ix])
        n_eff=weights.sum()**2/max(1e-12,np.sum(weights**2))
        if weights.sum()<1e-8:return dict(n=len(ix),mean_R=0.,win=0.,score=-999.,effective_n=0.)
        mu=float(np.average(ys,weights=weights));sd=float(np.sqrt(np.average((ys-mu)**2,weights=weights)))
        shrink=n_eff/(n_eff+15)
        mean=mu*shrink;win=float((np.average(wins,weights=weights)*n_eff+5)/(n_eff+10))
        # Heuristic uncertainty penalty, not a statistically calibrated confidence interval.
        score=mean-0.75*sd/math.sqrt(max(1,n_eff))
        return dict(n=len(ix),mean_R=mean,win=win,score=score,effective_n=float(n_eff))

def decisions(rows,guarded=False):
    learner=Learner(recent_days=45 if guarded else None);out=[];options=[]
    for (t,coin),q in rows.sort_values(['t','coin','variant','direction']).groupby(['t','coin'],sort=True):
        learner.advance(pd.Timestamp(t));scored=[]
        for r in q.itertuples(index=False):
            forecast=learner.predict(r)
            eligible=forecast['effective_n']>=20 and forecast['score']>.05 and forecast['win']>=.45
            if guarded:
                aligned=sum(getattr(r,k)>0 for k in ('h1','h4','d1'))
                # Countertrend reversal must have directional flow AND independently
                # observable multi-frame alignment; normal plans need either.
                confirmation=(r.flow>=.25 and aligned>=2) if r.direction!=r.origin else (r.flow>=.25 or aligned>=2)
                eligible=eligible and confirmation
            scored.append((r,forecast,eligible))
            options.append(dict(t=t,coin=coin,variant=r.variant,direction=r.direction,**forecast,eligible=eligible))
        chosen=max((x for x in scored if x[2]),key=lambda x:x[1]['score'],default=None)
        if chosen:
            r,forecast,_=chosen; out.append(dict(**r._asdict(),**forecast,decision='ENTER',reason='positive conservative contextual score from prior closed shadows'))
        else:
            best=max(scored,key=lambda x:x[1]['score'])
            out.append(dict(t=t,coin=coin,group=best[0].group,trigger=best[0].trigger,decision='WAIT',reason='no eligible prior-history option',
                variant=best[0].variant,direction=best[0].direction,**best[1]))
        # Register all hypothetical outcomes only after choosing. They settle at actual modeled exit.
        for r,_,_ in scored:learner.register(r)
    return pd.DataFrame(out),pd.DataFrame(options)

def report(rows,chosen):
    out={}
    for g,(_,end) in PERIODS.items():
        cutoff=pd.Timestamp(end,tz='UTC')
        a=chosen[chosen.group==g];q=a[a.decision=='ENTER'];baseline=rows[(rows.group==g)&(rows.variant=='original')]
        c=q[(q.status!='OPEN')&(pd.to_datetime(q.end,utc=True)<=cutoff)]
        base=baseline[(baseline.status!='OPEN')&(pd.to_datetime(baseline.end,utc=True)<=cutoff)]
        # Independent paper account per period; decisions learned continuously across periods.
        out[g]=dict(opportunities=len(a),wait=int((a.decision=='WAIT').sum()),chosen=len(q),closed=len(c),
           reversed=int((c.direction!=c.origin).sum()),win_pct=100*(c.net>0).mean() if len(c) else None,
           avg_net_R=float(c.net_R.mean()) if len(c) else None,
           base_closed=len(base),base_win=100*(base.net>0).mean() if len(base) else None,
           base_R=float(base.net_R.mean()) if len(base) else None,
           account=simulate(q,Policy(),cutoff),baseline_account=simulate(baseline,Policy(),cutoff))
    return out
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--archive',default='perp');a.add_argument('--reuse',action='store_true');a.add_argument('--guarded',action='store_true');x=a.parse_args()
    path='orbit/learner65_shadows.csv'
    if x.reuse:r=pd.read_csv(path)
    else:
        r=candidates(x.archive,pd.read_csv('orbit/mixer65_trades.csv',parse_dates=['t']));r.to_csv(path,index=False)
    prefix='orbit/learner65_guarded' if x.guarded else 'orbit/learner65'
    c,d=decisions(r,guarded=x.guarded);c.to_csv(prefix+'_decisions.csv',index=False);d.to_csv(prefix+'_forecasts.csv',index=False)
    out=report(r,c);out['coverage']=dict(shadows=len(r),opportunities=len(c),coins=r.coin.nunique(),triggers=r.groupby('trigger').size().to_dict())
    Path(prefix+'_report.json').write_text(json.dumps(out,indent=2,allow_nan=False));print(json.dumps(out,indent=2))
