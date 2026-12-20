"""Paper-only multi-view debate, closed-candle decisions, immutable entry.
No LLM calls, exchange orders, or forced duration exit. All roles are explicit rules.
"""
from dataclasses import dataclass, asdict
import numpy as np
import pandas as pd
from orbit.time_machine65 import load_bars

H=pd.Timedelta(hours=1)
ROLES=('H1','H4','D1','LONG','SHORT','SCALPER','SKEPTIC','RISK','STRUCTURE','NEWS_FLOW')

@dataclass(frozen=True)
class Position:
    entry:float
    initial_stop:float
    initial_target:float
    stop:float
    target:float
    revisions:int=0
    @property
    def direction(self): return 1 if self.initial_target>self.entry else -1
    @property
    def risk(self): return abs(self.initial_stop-self.entry)
    @classmethod
    def open(cls,e,s,t):
        if not np.isfinite([e,s,t]).all() or min(e,s,t)<=0 or (s-e)*(t-e)>=0:
            raise ValueError('Invalid initial plan')
        return cls(float(e),float(s),float(t),float(s),float(t))

def frame_features(bars, hours=1):
    """Index = moment a candle is available; incomplete aggregate bars are excluded."""
    if hours>1:
        agg=bars.resample(f'{hours}h',origin='start_day',label='left',closed='left')
        b=agg.agg(dict(open='first',high='max',low='min',close='last'))
        b.loc[agg.close.count()!=hours]=np.nan
    else: b=bars.copy()
    c=b.close
    fast=c.rolling(8,min_periods=8).mean()
    slow=c.rolling(21,min_periods=21).mean()
    tr=pd.concat([b.high-b.low,(b.high-c.shift()).abs(),(b.low-c.shift()).abs()],axis=1).max(axis=1,skipna=False)
    atr=tr.rolling(14,min_periods=14).mean()
    out=pd.DataFrame(dict(close=c,fast=fast,slow=slow,atr=atr,
        prior_high=b.high.shift().rolling(12,min_periods=12).max(),
        prior_low=b.low.shift().rolling(12,min_periods=12).min(),
        momentum=c/c.shift(3)-1))
    out.index+=hours*H
    return out

def features(bars):
    f=pd.concat({f'{h}h':frame_features(bars,h) for h in (1,4,24)},axis=1).sort_index()
    # Higher frames available only after closing; carry forward just until next expected close.
    for h in (4,24):
        key=f'{h}h'
        f[key]=f[key].ffill(limit=h-1)
    return f

def record(row,key):
    try:
        r=row[key]
        if not np.isfinite(r[['close','fast','slow','atr','momentum','prior_high','prior_low']]).all() or r.atr<=0:return None
        return r
    except (KeyError,AttributeError,TypeError):return None

def trend(r):
    if r is None:return 0
    return int(np.sign(r.fast-r.slow)) if abs(r.fast-r.slow)>.15*r.atr else 0

def council(pos, row, mark, scalp=None, news=None):
    """Role votes are directional for the existing position: +1 extend, -1 defend, 0 abstain.
    Optional scalp/news evidence must be validated timestamped inputs by caller; unused in historical run.
    """
    if not np.isfinite(mark) or mark<=0:raise ValueError('Invalid mark')
    d=pos.direction; risk=pos.risk; progress=d*(mark-pos.entry)/risk
    h=record(row,'1h'); h4=record(row,'4h'); day=record(row,'24h')
    votes=[]
    def say(role,v,arg):
        votes.append(dict(role=role,vote=int(v),argument=arg))
    for name,r in zip(('H1','H4','D1'),(h,h4,day)):
        v=trend(r)
        say(name,d*v, 'Insufficient closed candles' if r is None else f'8/21 MA trend {v:+d}; momentum {r.momentum:+.2%}')
    # Long and short advocates must produce evidence, not permanent direction votes.
    bull=sum(trend(r)==1 for r in (h,h4,day)); bear=sum(trend(r)==-1 for r in (h,h4,day))
    say('LONG',d if bull>=2 else 0,f'{bull}/3 frames bullish; advocates upside only when supported')
    say('SHORT',-d if bear>=2 else 0,f'{bear}/3 frames bearish; advocates downside only when supported')
    say('SCALPER',0 if scalp is None else d*int(np.sign(scalp)), 'No verified minute feed' if scalp is None else f'Validated minute directional input {scalp:+g}')
    conflict=bull>0 and bear>0
    say('SKEPTIC',-1 if conflict or (h is not None and d*h.momentum<0) else 0,
        f'Frame conflict={conflict}; checks countertrend momentum; abstains without contradiction')
    adverse=(progress<-.5 or (h is not None and h.atr>1.5*risk))
    say('RISK',-1 if adverse else 0,f'Open P&L {progress:+.2f}R; volatility veto={adverse}; no stop widening')
    structure=0 if h is None else (1 if d*(mark-(h.prior_high if d==1 else h.prior_low))>0 else -1 if d*(mark-h.fast)<-.5*h.atr else 0)
    say('STRUCTURE',structure,'No structure history' if h is None else f'Prior 12h range {h.prior_low:.8g}–{h.prior_high:.8g}; breakout/invalidation')
    say('NEWS_FLOW',0 if news is None else d*int(np.sign(news)), 'No timestamp-verified news/flow feed' if news is None else f'Validated event directional input {news:+g}')
    yes=[v['role'] for v in votes if v['vote']>0]; no=[v['role'] for v in votes if v['vote']<0]
    for v in votes:
        opposing=no if v['vote']>0 else yes if v['vote']<0 else []
        v['counterarguments']=[{'role':a['role'],'argument':a['argument']} for a in votes if a['role'] in opposing]
    s=pos.stop;t=pos.target;action='HOLD';why='Evidence insufficient to change existing plan'
    # Avoid duplicate-counting two advocates as independent confirmations; require trend frames and structure.
    aligned=sum(trend(r)==d for r in (h,h4,day))
    remaining=d*(t-mark)/risk
    if len(yes)>=4 and len(yes)-len(no)>=2 and aligned>=2 and not adverse and not conflict and progress>=.75 and 0<remaining<=1 and pos.revisions<3:
        candidate=t+d*risk
        if candidate>0:
            t=candidate
            # protect at least entry or 1R below the mark on extension.
            proposed=pos.entry+d*max(0,progress-1)*risk
            if d*(mark-proposed)>0 and d*(proposed-s)>0:s=proposed
            action='EXTEND_TP';why='Qualified consensus; protect gains; risk veto clear'
    elif len(no)>=3 and len(no)>len(yes):
        proposed=mark-d*.5*risk
        if proposed>0 and d*(proposed-s)>0 and d*(mark-proposed)>0:
            s=proposed;action='TIGHTEN_SL';why='Opposition consensus, reduce further downside'
        # Near target, opposition can bring target closer, but never behind current price.
        proposed_tp=mark+d*.75*risk
        if proposed_tp>0 and d*(t-proposed_tp)>0 and d*(proposed_tp-pos.entry)>0:
            t=proposed_tp;action='DEFEND';why='Opposition consensus, tighten target where possible'
    # A model stop can never be widened relative to current or original stop.
    assert d*(s-pos.stop)>=-1e-12 and d*(s-pos.initial_stop)>=-1e-12
    new=Position(pos.entry,pos.initial_stop,pos.initial_target,float(s),float(t),pos.revisions+int(action=='EXTEND_TP'))
    return new,dict(action=action,reason=why,mark=float(mark),profit_r=float(progress),
                    votes=votes,support=len(yes),opposition=len(no),risk_veto=bool(adverse),
                    old=asdict(pos),new=asdict(new))

def hit(pos,o,h,l):
    d=pos.direction
    adverse=l if d==1 else h;fav=h if d==1 else l
    if d*(adverse-pos.stop)<=0:return 'SL',o if d*(o-pos.stop)<=0 else pos.stop
    if d*(fav-pos.target)>=0:return 'TP',pos.target
    return None,None

def track(bars,f,t,initial,mode='council',until=None,fee=.0016,logs=False):
    """Only exits on stop/target (except explicit 12h comparison baseline).
    Data end/gap is OPEN, with marked P&L not a realized exit. Review after bar closes.
    """
    if mode not in ('council','fixed_open','fixed_12h'):raise ValueError('Unknown mode')
    pos=initial;last=initial.entry;cursor=t;events=[];reviews=0;changes=0;elapsed=0;reason='OPEN';fill=None
    for stamp,bar in bars.loc[bars.index>=t].iterrows():
        if until is not None and stamp+H>until:break
        if stamp!=cursor or not np.isfinite(bar).all():break
        elapsed+=1; cursor=stamp+H;last=float(bar.close)
        reason,fill=hit(pos,float(bar.open),float(bar.high),float(bar.low))
        if reason:break
        reason='OPEN'
        if mode=='fixed_12h' and elapsed==12:reason='TIME';fill=last;break
        if mode=='council':
            row=f.loc[cursor] if cursor in f.index else None
            new,event=council(pos,row,last)
            reviews+=1
            if event['action']!='HOLD':changes+=1
            if logs:events.append(dict(time=cursor.isoformat(),**event))
            pos=new
    return dict(status=reason,exit_price=fill,mark=last,hours=elapsed,reviews=reviews,changes=changes,
                net_pct=float((pos.direction*((fill if fill is not None else last)/pos.entry-1)-fee)*100),
                asof=cursor.isoformat(),position=asdict(pos),events=events)

def compare(trades,archive):
    out=[];cache={}
    for r in trades.sort_values('t').itertuples():
        if r.coin not in cache:
            try:
                b=load_bars(archive,r.coin);cache[r.coin]=(b,features(b))
            except ValueError:continue
        b,f=cache[r.coin]
        if r.t not in b.index or not np.isfinite(b.loc[r.t]).all():continue
        prior=b.loc[(b.index>=r.t-pd.Timedelta(days=60))&(b.index<r.t)]
        if prior.dropna().shape[0]<480:continue
        p=Position.open(r.entry,r.stop,r.target)
        for mode in ('fixed_12h','fixed_open','council'):
            z=track(b,f,r.t,p,mode)
            out.append(dict(coin=r.coin,t=r.t,group=r.group,mode=mode,**{k:z[k] for k in ('status','net_pct','hours','reviews','changes')}))
    return pd.DataFrame(out)

if __name__=='__main__':
    d=pd.read_csv('orbit/short24_far.csv',parse_dates=['t'])
    r=compare(d,'perp');r.to_csv('orbit/council65_results.csv',index=False)
    for (g,m),v in r.groupby(['group','mode']):
        print(g,m,len(v),int((v.status=='OPEN').sum()),round(v.net_pct.mean(),4),round((v.net_pct>0).mean()*100,2),round(v.hours.median(),1),int(v.changes.sum()))
    for m,v in r.groupby('mode'):
        print('ALL',m,len(v),int((v.status=='OPEN').sum()),round(v.net_pct.mean(),4),round((v.net_pct>0).mean()*100,2),round(v.hours.median(),1),int(v.changes.sum()),round(v.net_pct.min(),3))
