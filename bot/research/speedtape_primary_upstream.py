"""Reproduce the frozen upstream ABC+AMD+OB+strong D1 candidate chain.
Numeric routines extracted from the verified research, using prepared closed USD-M market data.
"""
from datetime import datetime, timezone
import numpy as np
from bot.execution import quote
from bot.research.indicators import Series, atr, ema
from bot.research.patterns import Market, detect
from bot.signal_quality import confirmed

def sec(s): return int(datetime.fromisoformat(s).replace(tzinfo=timezone.utc).timestamp())
def stamp(t): return datetime.fromtimestamp(t,timezone.utc).isoformat()
W=sec("2025-11-10")
PRE=sec("2024-11-11")
S=sec("2025-12-20")
SYMS=tuple(k+"USDT" for k in "BTC ETH BNB XRP SOL 1000PEPE DOGE ADA AVAX LINK LTC TRX".split())
AMD_ARMS={"RANGE_FAR_TP":("original","range_far")}
OB_ARMS={"AMD_FAR_OB_CAP":("wick_both","cap","either")}
def series(x,k):
    n=len(x)//k; o=x[:n*k].reshape((-1,k,x.shape[1]))
    a=np.column_stack((W+np.arange(len(o),dtype=np.int64)*k*60,o[:,0,0],o[:,:,1].max(axis=1),o[:,:,2].min(axis=1),o[:,-1,3],o[:,:,4].sum(axis=1),o[:,:,5].sum(axis=1)))
    return Series(list(map(tuple,a)),k*60)
def volprof(x,lo,hi):
    # 24 equal price bins; allocate base-asset volume of each closed 1m bar to HLC3 bin.
    # Grow contiguous value area (~70%) one bin at a time towards the bigger neighbouring bin; lower tie.
    n=24;step=(hi-lo)/n
    if step<=0:raise ValueError('no price range')
    where=np.floor(((x[:,1]+x[:,2]+x[:,3])/3-lo)/step).astype('int64')
    v=np.bincount(np.clip(where,0,n-1),weights=x[:,4],minlength=n)
    p=l=r=int(v.argmax());total=v.sum();have=v[p]
    if total<=0:return None
    while have<.7*total-1e-12 and (l>0 or r<n-1):
        if r==n-1 or (l>0 and v[l-1]>=v[r+1]):l-=1;have+=v[l]
        else:r+=1;have+=v[r]
    return (lo+(p+.5)*step,lo+l*step,lo+(r+1)*step)
def votes(series,x,start):
    s=series;a=atr(s,14);st=up=dn=None;V={name:np.zeros(len(s),dtype=np.int8) for name in ('sweep','supertrend')}
    for i in range(20,len(s)-1):
        c,o,h,l=s.close[i],s.open[i],s.high[i],s.low[i];A=a[i];m=(h+l)/2;u=m+2.5*A;dnx=m-2.5*A
        ev=[]
        if st is not None:
            u=u if u<up or s.close[i-1]>up else up
            dnx=dnx if dnx>dn or s.close[i-1]<dn else dn
            nxt=dnx if (st==up and c>u) or (st==dn and c>=dnx) else u
            if s.close[i-1]<=st and c>nxt:ev.append(('supertrend',1,c-1.5*A))
            if s.close[i-1]>=st and c<nxt:ev.append(('supertrend',-1,c+1.5*A))
        else:nxt=u
        up,dn,st=u,dnx,nxt
        lo=min(s.low[i-20:i]);hi=max(s.high[i-20:i]);v=s.volume[i]>np.mean(s.volume[i-19:i+1])
        if v and l<lo<c and c>o and c>=m:
            sl=min(l-.2*A,c-.5*A)
            if c-sl<=3*A:ev.append(('sweep',1,sl))
        if v and h>hi>c and c<o and c<=m:
            sl=max(h+.2*A,c+.5*A)
            if sl-c<=3*A:ev.append(('sweep',-1,sl))
        mid=x[((int(s.time[i])+900)-start)//60,3]
        for name,side,sl in ev:
            if quote(side,mid,sl,c+side*2*abs(c-sl)):V[name][i]=side
    return V
def recent(V,j):
    out={}
    for k,v in V.items():
        vv=v[max(0,j-2):j+1];nz=vv[vv!=0];out[k]=int(nz[-1]) if len(nz) else 0
    return out
def levels(p,x):
    # Compute each context exclusively from the minute prefix known before signal's modeled execution.
    sig=p['time']-60;known=(p['time']-W)//60;d=p['side'];m=p['mid']
    def build(tf):
        endpoint=(sig-W)//(tf*60)*tf
        # Enough past candles for 16 sweep-candidates + 8 range + 14 ATR; all closed.
        start=max(0,endpoint-64*tf);raw=x[start:endpoint];assert len(raw)%tf==0
        a=raw.reshape(-1,tf,x.shape[1]); n=len(a)
        hi=a[:,:,1].max(axis=1);lo=a[:,:,2].min(axis=1);c=a[:,-1,3]
        true=np.maximum(hi-lo,np.maximum(abs(hi-np.roll(c,1)),abs(lo-np.roll(c,1))));true[0]=hi[0]-lo[0]
        def avg(j):return float(np.mean(true[j-14:j]))
        def late_extreme(idx,stoplike):
            lower=(d==1)==stoplike
            if idx>=known:return None
            return float(np.min(x[idx:known,2]) if lower else np.max(x[idx:known,1]))
        def unbreached(q,idx,stoplike):
            vv=late_extreme(idx,stoplike)
            if vv is None:return True
            return (d*(vv-q)>0) if stoplike else (d*(q-vv)>0)
        def mk(price,source,i):
            return {'price':float(price),'source':source,'known_utc':stamp(W+(start+i*tf)*60)}
        if n<32:return {}
        atr=avg(n)
        cap=16 if tf==15 else 8
        sx=[];piv=[];rng=[];edge=[];poc=[]
        # Latest trailing 8 complete candles: causal range/VP regardless of whether they produced a sweep.
        a0=n-8;L=float(lo[a0:].min());H=float(hi[a0:].max());profile=volprof(x[start+a0*tf:endpoint],L,H) if H>L else None
        rng.append(mk((H if d==1 else L)-d*.05*atr,f'{tf}m_trailing8_range_near_boundary',n))
        if profile is not None:
            P,Vl,Vh=profile
            edge.append(mk((Vh if d==1 else Vl)-d*.025*atr,f'{tf}m_trailing8_VA_edge',n))
            poc.append(mk(P-d*.025*atr,f'{tf}m_trailing8_POC',n))
        # Sweep-reclaim of compact previous-8 range; one-sided only.
        for j in range(n-1,max(14,n-cap)-1,-1):
            A=avg(j);L=float(lo[j-8:j].min());H=float(hi[j-8:j].max())
            if A<=0 or H<=L or H-L>3*A or not L<c[j]<H:continue
            low=lo[j]<L-.05*A;high=hi[j]>H+.05*A
            if low==high or (d==1)!=bool(low):continue
            sl=float((lo[j] if d==1 else hi[j])-d*.1*A)
            after=start+(j+1)*tf
            # Invalidation cannot already have broken by the known entry instant (including execution quote minute).
            if not unbreached(sl,after,True):continue
            sx.append(mk(sl,f'{tf}m_sweep_reclaim',j+1))
            target=(H if d==1 else L)
            if unbreached(target,after,False):rng.append(mk(target-d*.05*A,f'{tf}m_unswept_opposite_boundary',j+1))
            prof=volprof(x[start+(j-8)*tf:start+j*tf],L,H)
            if prof:
                P,Vl,Vh=prof
                edge.append(mk((Vh if d==1 else Vl)-d*.025*A,f'{tf}m_sweep_fixed_value_edge',j+1))
                poc.append(mk(P-d*.025*A,f'{tf}m_sweep_fixed_POC',j+1))
        # Confirmed pivot: two bars either side, both right-wing bars completed before entry.
        # Unbroken structure only. Additional target liquidity pivots may be older than the recent stop context.
        for j in range(max(16,n-32),n-2):
            A=avg(j)
            for kind,values,is_low in [('pivot_low',lo,True),('pivot_high',hi,False)]:
                v=values[j];neigh=np.r_[values[j-2:j],values[j+1:j+3]]
                if not ((np.all(v<neigh) if is_low else np.all(v>neigh))):continue
                isstop=(d==1)==is_low
                if isstop:
                    if j<n-cap:continue
                    price=float(v-d*.1*A)
                    if unbreached(price,start+(j+1)*tf,True):piv.append(mk(price,f'{tf}m_{kind}_stop',j+3))
                elif unbreached(v,start+(j+1)*tf,False):
                    rng.append(mk(float(v-d*.05*A),f'{tf}m_untouched_{kind}_target',j+3))
        return dict(sweeps=sx,pivots=piv,ranges=rng,edges=edge,pocs=poc)
    m15=build(15);h1=build(60)
    return dict(sweep15=m15['sweeps'],sweep60=h1['sweeps'],pivot=m15['pivots']+h1['pivots'],
        ranges=m15['ranges']+h1['ranges'],edges=m15['edges']+h1['edges'],pocs=m15['pocs']+h1['pocs'])

def make_plan(p,arm,lv):
    d=p['side'];m=p['mid'];s=p['stop'];tp=p['target'];stop_mode,tp_mode=AMD_ARMS[arm]
    ret=dict(p,original_stop=s,original_target=tp,stop_source='ABC',target_source='ABC',stop_level_utc=None,target_level_utc=None)
    ss=[*lv['sweep15'],*lv['sweep60']]
    source={'original':[],'sweep15':lv['sweep15'],'sweep60':lv['sweep60'],'sweep_any':ss,'pivot':lv['pivot'],'any':[*ss,*lv['pivot']]}[stop_mode]
    # STOP cannot increase cash risk: tighten only; same original quantity. Leave original where incompatible.
    accepted=[a for a in source if d*(a['price']-s)>1e-10*m and quote(d,m,a['price'],tp)]
    if accepted:
        a=min(accepted,key=lambda a:(d*(m-a['price']),a['source'],a['known_utc']))
        s=a['price'];ret.update(stop=s,stop_source=a['source'],stop_level_utc=a['known_utc'])
    orig_dist=d*(tp-m);orig_risk=d*(m-p['stop'])
    pool={'original':[],'range_near':lv['ranges'],'range_far':lv['ranges'],'vp_edge':lv['edges'],'vp_poc':lv['pocs']}[tp_mode]
    # Far targets cap at 3x ORIGINAL geometric risk; not a blind increase after tightening stop.
    ok=[]
    for a in pool:
        q=a['price'];r=d*(q-m)
        if tp_mode=='range_far':
            if not (orig_dist+1e-10*m<r<=3*orig_risk):continue
        else:
            if not 0<r<orig_dist-1e-10*m:continue
        if quote(d,m,s,q):ok.append(a)
    if ok:
        a=min(ok,key=lambda a:((-1 if tp_mode=='range_far' else 1)*d*(a['price']-m),a['source'],a['known_utc']))
        ret.update(target=a['price'],target_source=a['source'],target_level_utc=a['known_utc'])
    assert d*(ret['stop']-p['stop'])>=-1e-10*m
    assert quote(d,m,ret['stop'],ret['target'])
    return ret

def zones(p,x):
    """All zone confirmation and untouched decisions come from the truncated minute prefix."""
    s=p['time']-60;known=(p['time']-W)//60;mid=p['mid']
    def tfzones(tf):
        ttl=96 if tf==15 else 72
        end=((s-W)//(tf*60))*tf
        start=max(0,end-(ttl+20)*tf)
        ar=x[start:end].reshape(-1,tf,x.shape[1]);n=len(ar)
        hi=ar[:,:,1].max(axis=1);lo=ar[:,:,2].min(axis=1);op=ar[:,0,0];cl=ar[:,-1,3]
        tr=np.maximum(hi-lo,np.maximum(abs(hi-np.roll(cl,1)),abs(lo-np.roll(cl,1))))
        tr[0]=hi[0]-lo[0]
        # An order block's role is established by directional displacement, without access to future pivots.
        out={'wick':[],'body':[]}
        for j in range(max(14,n-ttl),n):
            a=float(np.mean(tr[j-14:j]))
            if not a>0:continue
            body=float(cl[j]-op[j]);span=float(hi[j]-lo[j])
            if abs(body)<a or span<=0:continue
            d=1 if body>0 else -1
            if d==1:
                if cl[j]<=max(hi[j-5:j]) or (cl[j]-lo[j])/span<.75:continue
            else:
                if cl[j]>=min(lo[j-5:j]) or (hi[j]-cl[j])/span<.75:continue
            back=next((i for i in range(j-1,j-6,-1) if d*(cl[i]-op[i])<0),None)
            if back is None:continue
            # Every zone is known from completion of j. Store the opposing origin and prior BOS reference.
            after=start+(j+1)*tf;confirm=W+after*60;formed=W+(start+back*tf)*60
            assert confirm<=s and after<=known and formed<confirm
            post=x[after:known]
            # Price at the actual paper decision includes first minute close after signal.
            after_min=float(np.min(post[:,2])) if len(post) else mid
            after_max=float(np.max(post[:,1])) if len(post) else mid
            for kind,L,H in [('wick',float(lo[back]),float(hi[back])),('body',float(min(op[back],cl[back])),float(max(op[back],cl[back])))]:
                if d==1:
                    if cl[j]<=H or after_min<=H or mid<=H:continue
                else:
                    if cl[j]>=L or after_max>=L or mid>=L:continue
                assert H>L>0
                out[kind].append(dict(tf=tf,type=kind,side=d,lo=L,hi=H,atr=a,
                    formed_utc=stamp(formed),confirmed_utc=stamp(confirm),formed_ts=formed,confirmed_ts=confirm,
                    bos_level=float(max(hi[j-5:j]) if d==1 else min(lo[j-5:j])),displacement_close=float(cl[j]),
                    displacement_body=abs(body),post_min=after_min,post_max=after_max))
        return out
    a=tfzones(15);b=tfzones(60)
    return {'wick15':a['wick'],'wick60':b['wick'],'body15':a['body'],'body60':b['body']}
def changed_zone(z,price,role):
    return dict(price=float(price),source=f"OB_{z['tf']}m_{z['type']}_{'bull' if z['side']==1 else 'bear'}_{role}",known_utc=z['confirmed_utc'],zone=z)
def best_stop(p,zs):
    d=p['side'];m=p['mid'];s=p['stop']
    pp=[]
    for z in zs:
        if z['side']!=d:continue
        px=z['lo']-.1*z['atr'] if d==1 else z['hi']+.1*z['atr']
        if d*(px-s)<=1e-10*m or not quote(d,m,px,p['target']):continue
        pp.append(changed_zone(z,px,'SL'))
    return min(pp,key=lambda e:(d*(m-e['price']),-e['zone']['confirmed_ts'],e['source'])) if pp else None
def nearest_barrier(p,zs):
    # Never skip closer untouched supply/demand to claim a farther TP. Buffer is BEFORE nearest opposing zone.
    d=p['side'];m=p['mid']
    cc=[]
    for z in zs:
        if z['side']!=-d:continue
        near=z['lo'] if d==1 else z['hi']
        if d*(near-m)<=0:continue
        px=near-d*.05*z['atr']
        cc.append((d*(near-m),changed_zone(z,px,'TP')))
    return min(cc,key=lambda x:(x[0],-x[1]['zone']['confirmed_ts'],x[1]['source']))[1] if cc else None
def plan(p,k,lv,amd):
    d=p['side'];m=p['mid'];s=p['stop'];target=p['target']
    out=dict(p,original_stop=s,original_target=target,stop_source='ABC',target_source='ABC',stop_level_utc=None,target_level_utc=None,stop_ob=None,target_ob=None)
    if k=='ABC':return out
    if k=='AMD_FAR_TP':
        out.update(target=amd['target'],target_source=amd['target_source'],target_level_utc=amd['target_level_utc'])
        return out
    frame,mode,kind=OB_ARMS[k]
    zz=lv['wick15']+lv['wick60'] if frame=='wick_both' else lv[frame]
    if mode in ('sl','both'):
        chosen=best_stop(p,zz)
        if chosen:
            s=chosen['price'];out.update(stop=s,stop_source=chosen['source'],stop_level_utc=chosen['known_utc'],stop_ob=chosen['zone'])
    if mode=='cap':
        out.update(target=amd['target'],target_source=amd['target_source'],target_level_utc=amd['target_level_utc'])
        target=amd['target']
    if mode in ('tp','both','cap'):
        a=nearest_barrier(p,zz)
        if a:
            px=a['price'];delta=d*(px-p['target']);risk=d*(m-p['stop'])
            allow=True
            if mode=='cap':allow=d*(px-target)<-1e-10*m
            elif kind=='near':allow=delta<-1e-10*m
            elif kind=='far':allow=delta>1e-10*m
            if d*(px-m)>3*risk:allow=False
            if allow and abs(px-target)>1e-10*m and quote(d,m,s,px):
                out.update(target=px,target_source=a['source'],target_level_utc=a['known_utc'],target_ob=a['zone'])
    assert d*(out['stop']-p['stop'])>=-1e-10*m
    assert quote(d,m,out['stop'],out['target'])
    return out
def week(d):
    n=len(d)//7;v=d[:n*7].reshape((n,7,7))
    if n==0:return np.zeros((0,7))
    assert np.all(((v[:,0,0].astype('int64')-PRE)%(7*86400))==0)
    return np.column_stack((v[:,0,0],v[:,0,1],v[:,:,2].max(axis=1),v[:,:,3].min(axis=1),v[:,-1,4],v[:,:,5].sum(axis=1),v[:,:,6].sum(axis=1)))
def features_arrays(d):
    frames={}
    for name,z,fast,slow,unit in (('d',d,20,50,86400),('w',week(d),8,20,7*86400)):
        c=z[:,4];f=ema(c,fast);s=ema(c,slow);n=len(z)
        state=np.zeros(n,dtype='int8');valid=(np.arange(n)+1>=slow*2)&np.isfinite(f)&np.isfinite(s)
        state[valid&(f>s)&(c>s)]=1;state[valid&(f<s)&(c<s)]=-1
        frames[name]=dict(rows=z,fast=f,slow=s,trend=state,ready=valid,unit=unit)
        if name=='d':
            prev=np.roll(c,1);prev[0]=c[0];tr=np.maximum(z[:,2]-z[:,3],np.maximum(abs(z[:,2]-prev),abs(z[:,3]-prev)))
            stron=np.zeros(n,dtype=np.int8);ats=np.zeros(n)
            struct=np.zeros(n,dtype=np.int8);highs=[];lows=[];pivots={}
            for j in range(n):
                if j>=13:ats[j]=tr[j-13:j+1].mean()
                if j>=5 and valid[j] and ats[j]>0 and state[j]*(f[j]-f[j-5])>0 and abs(f[j]-s[j])>=.5*ats[j]:
                    stron[j]=state[j]
                i=j-2
                if i>=2:
                    h=z[:,2];l=z[:,3]
                    if np.all(h[i]>np.r_[h[i-2:i],h[i+1:i+3]]):highs.append((float(h[i]),int(z[i,0]),int(z[j,0]+86400)))
                    if np.all(l[i]<np.r_[l[i-2:i],l[i+1:i+3]]):lows.append((float(l[i]),int(z[i,0]),int(z[j,0]+86400)))
                if len(highs)>=2 and len(lows)>=2 and valid[j]:
                    a,b=highs[-2][0],highs[-1][0];x,y=lows[-2][0],lows[-1][0]
                    struct[j]=1 if b>a and y>x else -1 if b<a and y<x else 0
                pivots[j]={'highs':highs[-2:].copy(),'lows':lows[-2:].copy()}
            frames[name].update(struct=struct,strong=stron,atr=ats,pivots=pivots)
    return frames
def snapshot(fr,t):
    out={}
    for nm in ('d','w'):
        f=fr[nm];r=f['rows'];i=int(np.searchsorted(r[:,0]+f['unit'],t,side='right')-1)
        if i<0:out[nm]={'state':None,'ready':False,'bars':0,'closed_utc':None};continue
        ready=bool(f['ready'][i]);rec=dict(state=int(f['trend'][i]) if ready else None,ready=ready,bars=i+1,
                    closed_utc=stamp(int(r[i,0]+f['unit'])),closed_ts=int(r[i,0]+f['unit']),close=float(r[i,4]),
                    fast=float(f['fast'][i]) if np.isfinite(f['fast'][i]) else None,slow=float(f['slow'][i]) if np.isfinite(f['slow'][i]) else None)
        if nm=='d':rec.update(struct=int(f['struct'][i]) if ready else None,strong=int(f['strong'][i]) if ready else None,atr=float(f['atr'][i]),last_pivots=f['pivots'][i])
        out[nm]=rec
    return out
def snap(p,frames):
    sig=p['time']-60;side=p['side'];a=snapshot(frames[p['symbol']],sig);b=snapshot(frames['BTCUSDT'],sig)
    rel=lambda n:None if n is None else side*n
    return dict(signal_utc=stamp(sig),coin=a,btc_d1=b['d'],relative_d=rel(a['d']['state']),relative_w=rel(a['w']['state']),
                relative_struct=rel(a['d'].get('struct')),relative_strong=rel(a['d'].get('strong')),relative_btc_d=rel(b['d']['state']))
def rank(f):
    a,b,c,d=(f[k] for k in ('relative_d','relative_w','relative_struct','relative_btc_d'))
    # Missing data receive low score, known opposing state is an explicit negative. No filtering.
    n=lambda v:-1.5 if v is None else v
    return 2*n(a)+n(b)+.5*n(c)+.5*n(d)

def sortkey(p):
    return (p["time"],p["pattern"]=="double",-p["liquidity"],p["symbol"],p["pattern"],p["side"])

def rebuild_upstream(trade, daily, start, end):
    """Prepared arrays begin at fixed W; daily arrays begin at PRE, timestamp in column 0.
    Generate candidates on known closed bars only; use first completed minute after signal.
    Returns the ordered pre-Fib plans used by the primary adapter, and raw eligible stats.
    """
    if tuple(trade)!=SYMS or set(daily)!=set(SYMS): raise ValueError("unexpected frozen universe")
    btc=trade["BTCUSDT"];btc15=series(btc,15);btc60=series(btc,60)
    btc_frame=features_arrays(daily["BTCUSDT"])
    raw=[];qual=[]
    for sym,x in trade.items():
        s15,h1,h4=series(x,15),series(x,60),series(x,240)
        m=Market(sym,s15,h1,h4,s15 if sym=="BTCUSDT" else btc15,h1 if sym=="BTCUSDT" else btc60)
        V=votes(s15,x,W);frames={sym:features_arrays(daily[sym]),"BTCUSDT":btc_frame}
        for sig in detect(m):
            t=int(sig["entry_time"]);d=int(sig["side"])
            if not start<=t+60<end or not confirmed(sig):continue
            mid=float(x[(t-W)//60,3]);stop=float(sig["stop"]);target=float(sig["entry"]+d*2.0*sig["risk"])
            if not quote(d,mid,stop,target):continue
            vv=recent(V,(t-W)//900-1);i=(t-W)//60
            p=dict(symbol=sym,time=t+60,side=d,pattern=sig["pattern"],mid=mid,stop=stop,target=target,liquidity=float(np.sum(x[i-60:i,5])),veto=any(v*d<0 for v in vv.values()),sweep_vote=vv["sweep"],st_vote=vv["supertrend"])
            p["id"]=f"{sym}:{p['time']}:{d}:{p['pattern']}"
            if p["veto"]:continue
            raw.append(p)
            f=snap(p,frames)
            if f["relative_strong"]!=1:continue
            lv=levels(p,x);amd=make_plan(p,"RANGE_FAR_TP",lv)
            ob=zones(p,x);orig=plan(p,"AMD_FAR_OB_CAP",ob,amd)
            orig.update(stop_sr=None,target_sr=None,trend_score=rank(f),**{n:f[n] for n in ("relative_d","relative_w","relative_struct","relative_strong","relative_btc_d")})
            qual.append(orig)
    raw.sort(key=sortkey);qual.sort(key=sortkey);order={p["id"]:i for i,p in enumerate(raw)}
    for p in qual:p["original_order"]=order[p["id"]]
    return qual,{"abc_after_sweep_supertrend_veto":len(raw),"strong_d1":len(qual)}
