"""H1 adaptation of repository feature/orbit-research M15 channel rules.
Uses actual H1, complete UTC H4, no simulated lower timeframes.
Original sources: universe100.py, lab_signals.py, basket.py, flow.py, mix.py.
"""
import numpy as np
import pandas as pd
from bot.research.indicators import Series, rsi
from bot.research.patterns import Market, detect
def confluence(a,b):
    # A fresh event must agree with the most recent other event on bars i-2..i.
    def recent(x):
        shifted=np.r_[0,x[:-1]]
        return np.where(x,x,np.where(shifted,shifted,np.r_[0,0,x[:-2]]))
    return np.where(recent(a)==recent(b),np.where(a,a,b),0)

def roll(x,n,op='mean'):
    return getattr(pd.Series(x).rolling(n),op)().to_numpy()
def ema(x,n):
    return pd.Series(x).ewm(span=n,adjust=False).mean().to_numpy()
def lag(x,n=1):
    return np.r_[np.full(n,np.nan),x[:-n]]
def agg(a,n):
    frame=pd.DataFrame(a[:,1:],index=pd.to_datetime(a[:,0],unit='s',utc=True),columns=['o','h','l','c','v','q'])
    if n>1:
        g=frame.resample(f'{n}h',label='left',closed='left')
        count=g.c.count()
        frame=g.agg({'o':'first','h':'max','l':'min','c':'last','v':'sum','q':'sum'}).loc[count==n]
    return Series(np.column_stack([frame.index.asi8//10**9,frame.values]).tolist(),n*3600)
def signed(a,b):
    return np.where(a,1,np.where(b,-1,0)).astype(np.int8)

def native_series(a,minutes):
    return Series(a.tolist(),minutes*60)

def channels(a,tick,symbol,context=None,minutes=60,market=None,events=None):
    t,o,h,l,c,v,_=a.T
    s=native_series(a,minutes)
    if market is None:market=Market(symbol+'USDT',s,*(context[:2] if context else (agg(a,1),agg(a,4))),None,None)
    A=market.atr
    rules={key:np.zeros(len(c),np.int8) for key in ('trend_pullback','order_block','sweep_fvg',
        'squeeze','bos_retest','choch','range_retest','volume_reversal','vwap_reclaim','rsi_divergence')}
    for e in (events if events is not None else detect(market)):
        if e['pattern'] in rules:
            rules[e['pattern']][e['i']]=e['side']
    h4=np.array([market.h4_trend(i) for i in range(len(c))])
    width=np.maximum(h-l,tick)
    bottom=(np.minimum(o,c)-l)/width
    top=(h-np.maximum(o,c))/width
    body=np.abs(o-c)/width
    mid=(h+l)/2
    vol=roll(v,20)
    def reversal(mask,wick):
        return signed(mask&(bottom>=wick)&(c>mid),mask&(top>=wick)&(c<mid))
    rules['brake']=reversal((v>1.5*vol)&(body<=.55),.40)
    rules['DR']=reversal((v>1.3*vol)&(body<=.90),.65)
    rules['tape']=reversal((v>1.3*vol)|(v/width>1.5*roll(v/width,20)),.30)
    lo=lag(roll(l,8,'min'))
    hi=lag(roll(h,8,'max'))
    rules['matic']=signed((l<lo)&(c>lo)&(bottom>=.35)&(c>mid)&(v>1.3*vol),
                          (h>hi)&(c<hi)&(top>=.35)&(c<mid)&(v>1.3*vol))
    inside=(lag(h)<lag(h,2))&(lag(l)>lag(l,2))
    up=(c-o>=1.2*A)&(c>lag(h))&(lag(c)<lag(o))
    dn=(o-c>=1.2*A)&(c<lag(l))&(lag(c)>lag(o))
    rules['ob_inside']=signed((inside&(c>lag(h,2))&(c>o))|(up&(np.minimum(l,lag(l))<lag(lo))),
        (inside&(c<lag(l,2))&(c<o))|(dn&(np.maximum(h,lag(h))>lag(hi))))
    flip=np.zeros(len(c),np.int8)
    ob=np.zeros_like(flip)
    d=1
    ext,j=c[0],0
    zone=0
    for i in range(len(c)):
        if d==1 and h[i]>=ext: ext,j=h[i],i
        if d==-1 and l[i]<=ext: ext,j=l[i],i
        if i-j>=5 and (ext-l[i] if d==1 else h[i]-ext)>=max(5*tick,.5*A[i]):
            d=-d
            flip[i]=d
            ext,j=(h[i] if d==1 else l[i]),i
        if up[i] and c[i]-o[i]>=1.3*A[i]: zone=1;z=i-1
        if dn[i] and o[i]-c[i]>=1.3*A[i]: zone=-1;z=i-1
        if (zone==1 and l[i]<=h[z] and c[i]>=l[z]) or (zone==-1 and h[i]>=l[z] and c[i]<=h[z]):
            ob[i]=zone
            zone=0
    rules['buy_sell_v1']=flip
    rules['liq_ob']=ob
    ph=lag(h,5)
    pivot=(ph>=lag(roll(h,5,'max'),6))&(ph>roll(h,5,'max'))
    base=pd.Series(np.where(pivot,ph,np.nan)).ffill().to_numpy()
    hit=np.full(len(c),np.nan)
    for k in [2,4,8]:
        z=base-k*A
        hit=np.where((l<=z+.12*A)&(h>=z-.12*A),z,hit)
    rules['sessions_margin']=signed((c>hit)&(c>o)&(c>lag(h))&(o<=lag(l)),
                                    (c<hit-.12*A)&(lag(c)>=hit-.12*A))
    ha=(o+h+l+c)/4
    haopen=ema(np.r_[(o[0]+c[0])/2,ha[:-1]],3)
    macd=ema(c,12)-ema(c,26)
    hist=macd-ema(macd,9)
    R=rsi(c,14)
    def run3(mask):
        return (roll(mask,3,'sum')==3)&(lag(mask,3)==0)
    long=run3((ha>haopen)&(h-ha<=.5*(ha-haopen)))&(R>50)&(hist>0)
    short=run3((ha<haopen)&(ha-l<=.5*(haopen-ha)))&(R<50)&(hist<0)
    slow=ema(c,200)
    rules['ultra']=signed((long|((R>60)&(lag(R)<=60)))&(c>slow),
                          (short|((R<40)&(lag(R)>=40)))&(c<slow))
    mean=lag(roll(c,16))
    std=np.sqrt(np.maximum(0,lag(roll(c*c,16))-mean**2))
    rules['orbit_momentum']=(c>mean+.45*std).astype(np.int8)
    rules['orbit_revert']=(c<mean-std).astype(np.int8)
    rules['orbit_breakout']=(c>lag(roll(c,16,'max'))).astype(np.int8)
    rules['orbit_volatility']=((c>lag(c))&(c-lag(c)>std)).astype(np.int8)
    return rules,h4,A


def past(s,n=3):
    x=s.copy()
    for i in range(1,n):x=np.where(x,x,np.r_[np.zeros(i,dtype=np.int8),s[:-i]])
    return x
def votes(values,n=3):
    x=np.array([past(v,n) for v in values])
    return (x==1).sum(0),(x==-1).sum(0)
def extra(a,tick,s,btc,delta,context=None,minutes=60):
    h1,h4,bh1=context if context else (agg(a,1),agg(a,4),agg(btc,1))
    market=Market(s+'USDT',native_series(a,minutes),h1,h4,native_series(btc,minutes),bh1)
    events=detect(market)
    rules,_,A=channels(a,tick,s,context,minutes,market,events)
    t,o,h,l,c,v,q=a.T
    for k in ['double','head_shoulders','flag','btc_divergence']:rules[k]=np.zeros(len(c),np.int8)
    for event in events:
        if event['pattern'] in ('double','head_shoulders','flag','btc_divergence'):
            rules[event['pattern']][event['i']]=event['side']
    for k in list(rules):
        if k.startswith('orbit_'):del rules[k]
    b=btc[:,4]
    br=pd.Series(b/lag(b)-1); cr=pd.Series(c/lag(c)-1)
    beta=(cr.rolling(192).cov(br)/br.rolling(192).var()).values
    corr=cr.rolling(192).corr(br).values
    residual=cr.values-beta*br.values
    sigma=lag(roll(residual,96,'std'))
    shock=br.values/lag(roll(br.values,96,'std'))
    trend=np.sign(ema(c,20)-ema(c,50))
    fast=ema(c,9);slow=ema(c,21)
    avg=lag(roll(q,20))
    hi=lag(roll(h,20,'max'));lo=lag(roll(l,20,'min'))
    up=c>hi;down=c<lo
    width=np.maximum(h-l,tick)
    r=rsi(c,14)
    mid=roll(c,20); sd=roll(c,20,'std')
    z=(c-mid)/np.maximum(sd,tick)
    base=rules.copy()
    rules['old_OB']=confluence(base['ob_inside'],base['order_block'])
    rules['old_CHoCH']=confluence(base['choch'],base['trend_pullback'])
    rules['beta_lag']=signed((corr>.5)&(shock>1.5)&(residual<-.5*sigma),(corr>.5)&(shock< -1.5)&(residual>.5*sigma))
    rules['residual_revert']=signed((corr>.4)&(residual< -2*sigma)&(delta>-.2),(corr>.4)&(residual>2*sigma)&(delta<.2))
    rules['flow_break']=signed(up&(delta>.2)&(q>avg),down&(delta<-.2)&(q>avg))
    rules['absorption']=signed((delta<-.25)&(c>o)&(q>1.5*avg),(delta>.25)&(c<o)&(q>1.5*avg))
    rules['failed_break']=signed((l<lo)&(c>lo)&(c>o),(h>hi)&(c<hi)&(c<o))
    rules['engulf']=signed((o<=lag(c))&(c>lag(o))&(lag(o)>lag(c)),(o>=lag(c))&(c<lag(o))&(lag(o)<lag(c)))
    rules['pinbar']=signed((np.minimum(o,c)-l>.66*width)&(l<lo),(h-np.maximum(o,c)>.66*width)&(h>hi))
    rules['ema_cross']=signed((fast>slow)&(lag(fast)<=lag(slow)),(fast<slow)&(lag(fast)>=lag(slow)))
    rules['bb_return']=signed((lag(z)<-2)&(z>=-2),(lag(z)>2)&(z<=2))
    rules['rsi_exit']=signed((r>=30)&(lag(r)<30),(r<=70)&(lag(r)>70))
    rules['donchian']=signed(up,down)
    triangle=(hi<lag(hi,10))&(lo>lag(lo,10))
    rules['triangle']=signed(triangle&up,triangle&down)
    rules['ascending_descending']=signed((abs(hi-lag(hi,10))<.2*A)&(lo>lag(lo,10))&up,
                                          (abs(lo-lag(lo,10))<.2*A)&(hi<lag(hi,10))&down)
    rules['momentum_1h']=signed((c/lag(c,4)-1>2*A/c)&(c>o),(c/lag(c,4)-1< -2*A/c)&(c<o))
    rules['reversal_1h']=-rules['momentum_1h']
    rules['trend_flow']=signed((trend>0)&(l<fast)&(c>fast)&(delta>.15),(trend<0)&(h>fast)&(c<fast)&(delta<-.15))
    rules['trap_flow']=confluence(rules['failed_break'],rules['absorption'])
    rules['sweep_tape']=confluence(rules['failed_break'],rules['tape'])
    rules['structure_flow']=confluence(rules['choch'],rules['flow_break'])
    rules['VWAP_tape']=confluence(rules['vwap_reclaim'],rules['tape'])
    rules['break_retest']=confluence(rules['donchian'],rules['bos_retest'])
    rules['ob_flow']=confluence(rules['order_block'],rules['trend_flow'])
    rules['sweep_rsi']=confluence(rules['failed_break'],rules['rsi_exit'])
    names='ob_inside liq_ob ultra DR tape matic brake buy_sell_v1 sessions_margin order_block'.split()
    for name,values in [('ten',[base[k] for k in names]),('repo',list(base.values()))]:
        for n in [1,3]:
            pos,neg=votes(values,n)
            for threshold in ([2,3,4,5,7,10] if name=='ten' else [3,5,7,10]):
                rules[f'{name}_{threshold}_bars{n}']=signed((pos>=threshold)&(pos>neg),(neg>=threshold)&(neg>pos))
    # Require independent families to agree, with abstention on a tie.
    families=[]
    for keys in ['choch order_block bos_retest range_retest','head_shoulders double flag triangle',
                 'DR tape matic brake','ultra trend_pullback ema_cross momentum_1h',
                 'absorption flow_break trend_flow','rsi_exit bb_return failed_break','beta_lag btc_divergence']:
        pos,neg=votes([rules[k] for k in keys.split()])
        families.append(signed(pos>neg,neg>pos))
    pos,neg=votes(families,1)
    for k in (2,3,4,5):
        rules[f'families_{k}']=signed((pos>=k)&(neg==0),(neg>=k)&(pos==0))
    return rules,A/c
def sweep(h,l,c,a):
    hh=roll(h,11,'max'); ll=roll(l,11,'min')
    for side in (1,-1):
        H,L,C=(h,l,c) if side==1 else (-l,-h,-c)
        hi=hh if side==1 else -ll
        lo=ll if side==1 else -hh
        high=low=np.nan;setup=None
        for i in range(20,len(c)):
            if H[i-5]==hi[i] and H[i-5]>max(H[i-4:i+1]):high=H[i-5]
            if L[i-5]==lo[i] and L[i-5]<min(L[i-4:i+1]):low=L[i-5]
            if setup is not None:
                j,bos=setup
                if i-j>60 or C[i]<L[j]:setup=None
                else:
                    if gap is None and i>=j+2 and L[i]-H[i-2]>=.3*a[i]:gap=(L[i],H[i-2])
                    if C[i]>bos:
                        top,bottom=gap if gap and gap[1]<=H[j]+.5*a[i] else (H[j],L[j])
                        if top<C[i]:yield i,side,side*top,side*(bottom-.1*a[i])
                        setup=None
            if L[i]<low<C[i]<high:setup=(i,high);low=np.nan;gap=None
bases='trend_pullback order_block sweep_fvg squeeze bos_retest choch range_retest volume_reversal vwap_reclaim rsi_divergence brake DR tape matic ob_inside buy_sell_v1 liq_ob sessions_margin ultra double head_shoulders flag btc_divergence old_OB old_CHoCH beta_lag residual_revert flow_break absorption failed_break engulf pinbar bb_return rsi_exit donchian triangle momentum_1h trend_flow repo_3_bars3 ten_3_bars3 families_2 families_3'.split()
def fifty(a,tick,symbol,btc,delta,context=None,minutes=60):
    z,ratio=extra(a,tick,symbol,btc,delta,context,minutes)
    t,o,h,l,c,v,q=a.T
    A=ratio*c
    rules={k:z[k] for k in bases}
    trend=np.sign(ema(c,20)-ema(c,50))
    rules['EMA2050']=np.where(trend!=lag(trend),trend,0)
    sw=np.zeros(len(c))
    for i,d,p,stop in sweep(h,l,c,A):
        if np.isfinite(p):sw[i]=d
    rules['SweepBOS']=sw
    mean=roll(c,20);sd=roll(c,20,'std')
    rules['orbit_momentum']=np.where(abs(c-mean)>.45*sd,np.sign(c-mean),0)
    rules['orbit_revert']=np.where(abs(c-mean)>sd,-np.sign(c-mean),0)
    rules['orbit_breakout']=np.where(c>lag(roll(c,16,'max')),1,np.where(c<lag(roll(c,16,'min')),-1,0))
    rules['orbit_volatility']=np.where(abs(c-lag(c))>sd,np.sign(c-lag(c)),0)
    rv=q/np.maximum(1,lag(roll(q,20)))
    rules['volume_shock']=np.where((rv>2)&(abs(delta)>.2),np.sign(delta),0)
    rules['relative_reversal']=-rules['volume_shock']
    assert len(rules)==50
    return {k:np.nan_to_num(v).astype(np.int8) for k,v in rules.items()},A

