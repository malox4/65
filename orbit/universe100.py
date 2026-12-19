"""Spot M15 mix comparison. Run in a checkout of feature/orbit-research."""
import itertools, json, zipfile, io, csv, hashlib, sys
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime,timezone
from urllib.request import urlopen
from urllib.parse import quote
import numpy as np
import pandas as pd
from .mix import confluence
from bot.research.indicators import Series,atr,rsi
from bot.research.patterns import Market,detect

ROOT=Path(__file__).parent
DIR=Path('top')
def stamp(month,day=1):
    return int(datetime(2026,month,day,tzinfo=timezone.utc).timestamp())
DATES=[stamp(8,12),stamp(10),stamp(11),stamp(12)]
PROFILES={'base':(1.5,2,32),'swing':(3,3,96)}
def load(symbol):
    parts=[]
    for month in range(8,12):
        pair=symbol+'USDT'
        filename=f'{pair}-15m-2026-{month:02d}.zip'
        file=DIR/filename
        if not file.exists():
            url='https://data.binance.vision/data/spot/monthly/klines/'+quote(pair+'/15m/'+filename)
            with urlopen(url,timeout=50) as response:
                file.write_bytes(response.read())
        with zipfile.ZipFile(file) as z:
            raw=z.read(filename[:-3]+'csv')
        parts.append(np.loadtxt(io.BytesIO(raw),delimiter=',',usecols=(0,1,2,3,4,5,7)))
    a=np.concatenate(parts)
    a[:,0]//=1000000
    t,o,h,l,c,v,q=a.T
    if not (np.array_equal(t,np.arange(stamp(8),stamp(12),900)) and
            np.isfinite(a).all() and np.all((h>=np.maximum(o,c))&(l<=np.minimum(o,c))&(l>0)&(v>=0))):
        raise ValueError(symbol+' invalid bars')
    return a

def roll(x,n,op='mean'):
    return getattr(pd.Series(x).rolling(n),op)().to_numpy()
def ema(x,n):
    return pd.Series(x).ewm(span=n,adjust=False).mean().to_numpy()
def lag(x,n=1):
    return np.r_[np.full(n,np.nan),x[:-n]]
def agg(a,n):
    t,o,h,l,c,v,q=a.T
    reduce=lambda x,op:getattr(x.reshape(-1,n),op)(axis=1)
    return Series(np.column_stack([t[::n],o[::n],reduce(h,'max'),reduce(l,'min'),
        c[n-1::n],reduce(v,'sum'),reduce(q,'sum')]).tolist(),n*900)
def signed(a,b):
    return np.where(a,1,np.where(b,-1,0)).astype(np.int8)

def channels(a,tick,symbol):
    t,o,h,l,c,v,_=a.T
    s=agg(a,1)
    market=Market(symbol+'USDT',s,agg(a,4),agg(a,16),None,None)
    A=market.atr
    rules={key:np.zeros(len(c),np.int8) for key in ('trend_pullback','order_block','sweep_fvg',
        'squeeze','bos_retest','choch','range_retest','volume_reversal','vwap_reclaim','rsi_divergence')}
    for e in detect(market):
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


def fills(a,A,profile):
    mult,tp,hold=PROFILES[profile]
    t,o,h,l,c,v,_=a.T
    entry=np.roll(o,-1)
    risk=np.maximum(.005*entry,mult*A)
    result={}
    for d in (1,-1):
        end=np.zeros(len(o),int)
        gross=np.zeros(len(o))
        for j in range(1,hold+1):
            stop=(np.roll(l if d==1 else h,-j)-entry)*d<=-risk
            target=(np.roll(h if d==1 else l,-j)-entry)*d>=tp*risk
            active=(end==0)&(stop|target|(j==hold))
            ids=np.flatnonzero(active)
            end[ids]=ids+j
            gross[ids]=np.where(stop[ids],np.minimum(-1,(np.roll(o,-j)[ids]-entry[ids])*d/risk[ids]),
                      np.where(target[ids],tp,(np.roll(c,-j)[ids]-entry[ids])*d/risk[ids]))
        result[d]=(end,gross,.001*entry/risk)
    return result


def evaluate(ids,x,book,hold,start,end,trades=None):
    n=w=0
    equity=peak=dd=costs=0.
    free=start
    for i in ids:
        if i<free:continue
        if i+hold>=end:break
        d=int(x[i])
        exits,raw,cost=book[d]
        free=exits[i]
        pnl=float(raw[i]-cost[i])
        costs+=float(cost[i])
        n+=1
        w+=pnl>0
        equity+=pnl
        peak=max(peak,equity)
        dd=max(dd,peak-equity)
        if trades is not None: trades.append((i+1,free,d,pnl,cost[i]))
    return n,w,equity,dd,equity-costs


def variants(rules,h4,t):
    hours=(t//3600)%24
    gates={'all':None,'London':(hours>=7)&(hours<16),'NY':(hours>=13)&(hours<22),
           'Tokyo':hours<9,'Sydney':(hours>=21)|(hours<6),'H4':h4}
    for f,g in itertools.combinations(sorted(rules),2):
        if f.startswith('orbit_') and g.startswith('orbit_'):continue
        x=confluence(rules[f],rules[g])
        idx=np.flatnonzero(x)
        for key,gate in gates.items():
            subset=idx if gate is None else idx[(x[idx]==gate[idx]) if key=='H4' else gate[idx]]
            yield f+' + '+g+' / '+key,x,subset


def experiment(record):
    symbol,tick=record
    a=load(symbol)
    path=DIR/(symbol+'.npz')
    rules,h4,A=channels(a,tick,symbol)
    np.savez_compressed(DIR/(symbol+'-rules.npz'),h4=h4,A=A,**rules)
    names=[]
    results=[]
    t=a[:,0]
    splits=np.searchsorted(t,DATES)
    books={p:fills(a,A,p) for p in PROFILES}
    for key,x,ids in variants(rules,h4,t):
        for p,book in books.items():
            names.append(key+' / '+p)
            results.append([evaluate(ids,x,book,PROFILES[p][2],i,j) for i,j in zip(splits,splits[1:])])
    np.savez_compressed(path,values=results,names=names)
    return symbol


def run():
    records=pd.read_csv(ROOT/'universe100.csv',keep_default_na=False)
    DIR.mkdir(exist_ok=True)
    with ProcessPoolExecutor(6) as pool:
        for s in pool.map(experiment,zip(records.symbol,records.tick)):
            print(s,flush=True)

if __name__=='__main__' and 'run' in sys.argv:run()


def assess(values):
    n,w,net,dd,stress=values.transpose(2,0,1)
    active=(n>0).sum(axis=0)
    total=n.sum(axis=0)
    # Trim extreme symbols on both sides. Downweight strategies with deep drawdowns.
    robust=np.sort(net,axis=0)[10:-10].mean(axis=0)
    score=robust/(1+dd.mean(axis=0))
    return pd.DataFrame(dict(active=active,trades=total,wins=w.sum(axis=0),positive=(net>0).sum(axis=0),
        net=net.sum(axis=0),median=np.median(net,axis=0),avg_dd=dd.mean(axis=0),
        stress=stress.sum(axis=0),score=score))


def rank():
    coins=pd.read_csv(ROOT/'universe100.csv')
    arrays=[]
    for s in coins.symbol:
        with np.load(DIR/f'{s}.npz') as data:
            if arrays: assert np.array_equal(names,data['names'])
            names=data['names']
            arrays.append(data['values'])
    a=np.array(arrays)
    assert a.shape==(100,2964,3,5) and np.isfinite(a).all()
    train,valid=[assess(a[:,:,i]) for i in (0,1)]
    first=(train.active>=80)&(train.trades>=300)
    eligible=first&(valid.active>=80)&(valid.trades>=300)
    scores=np.minimum(train.score,valid.score).where(eligible,-np.inf)
    order=scores.sort_values(ascending=False,kind='stable').index
    print('Covered',first.sum(),eligible.sum(),'positive net on both',sum(eligible&(train.net>0)&(valid.net>0)))
    print('winner',names[order[0]])
    frame=pd.concat([pd.Series(names,name='strategy'),train.add_prefix('train_'),valid.add_prefix('validation_')],axis=1)
    selected=frame.loc[order[eligible[order]]]
    selected.to_csv(DIR/'selection.csv',index=False)
    print(selected[['strategy','train_trades','train_net','train_positive','validation_trades','validation_net','validation_positive']].head(10).to_string(index=False))
    return coins,names,a,selected

if __name__=='__main__' and 'rank' in sys.argv:rank()


def december(s):
    pages=[]
    for i in (1,0):
        file=DIR/f'{s}-dec{i}.json'
        if not file.exists():
            url=('https://api.binance.com/api/v3/klines?symbol='+quote(s)+'USDT&interval=15m&limit=1000&endTime='+str(1797551999999-900000000*i))
            with urlopen(url,timeout=45) as r:
                file.write_bytes(r.read())
        pages.extend(json.loads(file.read_text()))
    data=np.array([[r[0]//1000,*map(float,r[1:6]),float(r[7])] for r in pages if r[0]>=stamp(12)*1000])
    t,o,h,l,c,v,q=data.T
    assert np.array_equal(t,np.arange(stamp(12),stamp(12,18),900))
    assert np.isfinite(data).all() and np.all((h>=np.maximum(o,c))&(l<=np.minimum(o,c))&(l>0)&(v>=0))
    return data


def confirm(args):
    symbol,tick,expected,key=args
    a=load(symbol)
    assert hashlib.sha256(a.astype('<f8').tobytes()).hexdigest()==expected
    a=np.concatenate([a,december(symbol)])
    t=a[:,0]
    rules,h4,A=channels(a,tick,symbol)
    with np.load(DIR/(symbol+'-rules.npz')) as old:
        for k,v in dict(rules,h4=h4,A=A).items():
            np.testing.assert_allclose(v[:len(old[k])],old[k],equal_nan=True)
    pair,gate,profile=key.split(' / ')
    book=fills(a,A,profile)
    variant=next(x for x in variants(rules,h4,t) if x[0]==pair+' / '+gate)
    splits=np.searchsorted(t,DATES+[stamp(12,18)])
    rows=[]
    for stage,(i,j) in enumerate(zip(splits,splits[1:])):
        trades=[]
        evaluate(variant[2],variant[1],book,PROFILES[profile][2],i,j,trades)
        for entry,exit_,d,pnl,cost in trades:
            rows.append((symbol,stage,t[entry],t[exit_]+900,d,pnl,pnl-cost,a[entry-96:entry,6].sum()))
    return rows


def finish():
    coins,names,a,selected=rank()
    key=selected.iloc[0].strategy
    shortlist=selected.iloc[:15].copy()
    for k,v in assess(a[:,:,2]).items():
        shortlist['nov_'+k]=v
    shortlist.to_csv(ROOT/'universe_leaders.csv',index=False,float_format='%.5f')
    with ProcessPoolExecutor(6) as pool:
        batches=pool.map(confirm,[(r.symbol,r.tick,r.sha256,key) for r in coins.itertuples()])
        df=pd.DataFrame([r for batch in batches for r in batch],
            columns=['symbol','stage','enter','exit','side','R','stress','volume'])
    df=df.sort_values(['enter','volume','symbol'],ascending=[True,False,True]).reset_index(drop=True)
    df['kept']=False
    active=[]
    for r in df.itertuples():
        active=[x for x in active if x>r.enter]
        if len(active)<5:
            df.at[r.Index,'kept']=True
            active.append(r.exit)
    by=coins.set_index('symbol')[['rank','name']].copy()
    for i,title in enumerate(['train','oct','nov','dec','nov_dec','all']):
        part=df[df.stage==i] if i<4 else (df[df.stage>=2] if i==4 else df)
        group=part.groupby('symbol')
        by[title+'_n']=group.size().reindex(by.index,fill_value=0)
        by[title+'_R']=group.R.sum().reindex(by.index,fill_value=0.)
        by[title+'_stress']=group.stress.sum().reindex(by.index,fill_value=0.)
        for capped in (False,True):
            sub=part[part.kept] if capped else part
            curve=np.r_[0,sub.groupby('exit').R.sum().cumsum().values]
            print(title,'cap5' if capped else 'all',len(sub),sum(sub.R>0),sub.R.sum().round(2),
                  sub.stress.sum().round(2),sum(sub.groupby('symbol').R.sum()>0),sub.symbol.nunique(),
                  'DD',round(max(np.maximum.accumulate(curve)-curve),2),
                  'PF',round(sub.R.clip(lower=0).sum()/-sub.R.clip(upper=0).sum(),3))
    for i in range(3):
        np.testing.assert_allclose(by.iloc[:,3+3*i],a[:,selected.index[0],i,2],atol=1e-9)
    by.to_csv(ROOT/'universe_by_coin.csv',float_format='%.5f')
    df.drop(columns='volume').to_csv(DIR/'ledger.csv',index=False)
    for col in ['enter','exit']:
        df[col]=pd.to_datetime(df[col],unit='s',utc=True).dt.strftime('%Y-%m-%d %H:%M')
    df[(df.stage>=2)&df.kept].drop(columns=['volume','stage','kept']).to_csv(ROOT/'universe_trades.csv',index=False,float_format='%.6f')

if __name__=='__main__' and 'finish' in sys.argv:finish()


def global_screen():
    """Separate price-only diagnostic, never used to rank the M15 rules."""
    source=DIR/'spark2'
    if not source.exists():
        DIR.mkdir(exist_ok=True)
        with urlopen('https://api.coingecko.com/api/v3/coins/markets?vs_currency=usd&order=market_cap_desc&per_page=100&page=1&sparkline=true',timeout=45) as response:
            source.write_bytes(response.read())
    coins=json.loads(source.read_text())
    assert len(coins)==100 and len({r['id'] for r in coins})==100
    rows=[]
    for r in coins:
        c=np.asarray(r['sparkline_in_7d']['price'])
        assert (c>0).all() and np.isfinite(c).all()
        fast,slow=ema(c,20),ema(c,50)
        trend=np.sign(fast-slow)
        prior=lag(c)
        avg=lag(roll(c,16))
        sd=np.sqrt(np.maximum(0,lag(roll(c*c,16))-avg**2))
        conditions={
            'pullback':signed((prior<=lag(fast))&(c>fast),(prior>=lag(fast))&(c<fast)),
            'breakout':signed(c>lag(roll(c,16,'max')),c<lag(roll(c,16,'min'))),
            'momentum':signed(c>avg+.45*sd,c<avg-.45*sd)}
        row=[r['market_cap_rank'],r['symbol'].upper(),r['id'],len(c)]
        for key,x in conditions.items():
            results=[]
            free=50
            for i in range(50,len(c)-9):
                if i>=free and x[i]!=0 and x[i]==trend[i]:
                    results.append(10000.0*x[i]*(c[i+9]/c[i+1]-1)-10)
                    free=i+9
            row.extend([len(results),sum(results)])
        rows.append(row)
    g=pd.DataFrame(rows,columns=['rank','symbol','id','points']+[k+s for k in conditions for s in ('_n','_bps')])
    g.to_csv(ROOT/'global100.csv',index=False,float_format='%.3f')
    for k in conditions:
        x=g[k+'_bps']
        n=g[k+'_n']
        print(k,'active',sum(n>0),'positive',sum(x>0),'count',n.sum(),'mean bps/trade',round(x.sum()/n.sum(),2),'median bps/coin',round(x.median(),2))
if __name__=='__main__' and 'global' in sys.argv:global_screen()
