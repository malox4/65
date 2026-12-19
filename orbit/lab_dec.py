"""Independent December spot-long extension of lab_audit."""
from .lab_market import *
from .universe100 import december
import json
def series(s):return np.vstack([load(s)[-2880:],december(s)])
def prep(rec):
    s,tick=rec
    a=series(s);b=series('BTC')
    pages=sum([json.loads((DIR/f'{s}-dec{k}.json').read_text()) for k in [1,0]],[])
    buy=np.r_[pd.read_csv(DIR/f'{s}USDT-15m-2026-11.zip',header=None,usecols=[10]).values[:,0],
              [float(row[10]) for row in pages if row[0]>=stamp(12)*1000]]
    rules,atr=extra(a,tick,s,b,2*buy/np.maximum(a[:,6],1e-10)-1)
    keep=['old_OB','head_shoulders','families_3','VWAP_tape','repo_10_bars3','ten_3_bars3']
    return a,atr,{k:rules[k] for k in keep}
def main():
    with ProcessPoolExecutor(6) as pool:parts=list(pool.map(prep,zip(coins.symbol,coins.tick)))
    c=np.array([a[:,4] for a,_,_ in parts]);hour=c/prev(c,4)-1
    breadth=np.mean(hour>0,axis=0)
    regime=np.where((breadth>=.7)&(hour[0]>0),1,np.where((breadth<=.3)&(hour[0]<0),-1,0))
    times=[stamp(12,d)+(19*3600 if d==9 else 13*3600+1800) for d in [4,9,10,15]]
    rows=[]
    for s,(a,atr,rules) in zip(coins.symbol,parts):
        t,o,h,l,cl,v,q=a.T
        e=t+900
        minutes=(e//60+300)%1440
        valid=(e>=stamp(12)-18000)&(e<stamp(12,18)-18000)&(roll(q,96,'sum')>=3e6)&(roll(q,4,'min')>=10000)
        valid&=(abs(cl/lag(cl)-1)<.015)&(abs(cl/lag(cl,4)-1)<.03)&(abs(cl/lag(cl,96)-1)<.1)
        valid&=(h/l<1.025)&(roll(h,4,'max')/roll(l,4,'min')<1.04)&(q<=5*lag(roll(q,20)))
        rules['head_shoulders_flat']=rules.pop('head_shoulders')*(regime==0)
        rules['VWAP_tape_aligned']=rules.pop('VWAP_tape')*(regime==1)
        for k,x in rules.items():
            n=180 if k=='head_shoulders_flat' else 60
            tp=1 if k=='VWAP_tape_aligned' else 2
            news=np.logical_or.reduce([(e+60*(1+n)>z-1800)&(e+60<z+3600) for z in times])
            free=0;deals=[]
            for i in np.flatnonzero(valid&~news&(x==1)):
                if i<free:continue
                p=o[i+1];risk=max(.006,1.5*atr[i])
                for _,op,hi,lo,close,*_ in a[i+1:i+1+min(n//15,(1440-int(minutes[i]))//15)]:
                    if lo<=p*(1-risk):out=min(op,p*(1-risk));break
                    if hi>=p*(1+tp*risk):out=p*(1+tp*risk);break
                else:out=close
                deals.append(1e4*(out/p-1)-11*(1+out/p));free=i+16
            rows.append([s,k,len(deals),sum(x>0 for x in deals),sum(deals)])
    df=pd.DataFrame(rows,columns='symbol signal n wins net_bp'.split())
    print(df.groupby('signal').sum(numeric_only=True))
    df.to_csv(ROOT/'lab_dec.csv',index=False,float_format='%.4f')
if __name__=='__main__':main()
