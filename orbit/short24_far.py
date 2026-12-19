from sweep_data import *
import pandas as pd,numpy as np,json
def get(s):
 frames=[pd.read_csv(f,header=None,skiprows=1) for f in sorted(Path('perp').glob(s+'USDT-1h-*.zip'))]
 f=Path('perp',s+'.json')
 if f.exists():frames.append(pd.DataFrame(json.loads(f.read_text())).iloc[:-1])
 if not frames:return
 d=pd.concat(frames,ignore_index=True).astype(float)
 d.index=pd.to_datetime(d[0],unit='ms',utc=True)
 return d[~d.index.duplicated()].sort_index().asfreq('h')
btc=get('BTC')[4]
out=[]
for begin,end in [('2026-06','2026-07'),('2026-08','2026-12-19 06:00')]:
 b=btc.loc[begin:end]
 weak=b<=b.rolling(48).mean()
 for s in pairs:
  a=get(s)
  if a is None:continue
  d=a.loc[begin:end]
  if len(d)<48:continue
  o,h,l,c,v=[d[k] for k in (1,2,3,4,7)]
  atr=pd.concat([h-l,(h-c.shift()).abs(),(l-c.shift()).abs()],axis=1).max(axis=1).rolling(14).mean()
  edge=h.shift().rolling(24).max()
  signal=(h>edge)&(c<edge)&(c<o)&((h-c)>=.65*(h-l))&(v>=500000)&(v>=1.5*v.shift().rolling(24).median())&(d[10]/v<=.45)&weak.reindex(d.index,fill_value=False)
  last=-1
  for i in np.flatnonzero(signal):
   j=i+1
   if j<=last or j+11>=len(d) or d.index[j].month!=d.index[j+11].month or o.iloc[j:j+12].isna().any():continue
   e=o.iloc[j];sl=h.iloc[i]+.15*atr.iloc[i];risk=sl-e;tp=e-2.5*risk
   if e>=edge.iloc[i] or not .004<=risk/e<=.03:continue
   def sim(stop):
    for k in range(j,j+12):
     if h.iloc[k]>=stop:return k,max(stop,o.iloc[k]),'stop'
     if l.iloc[k]<=tp:return k,tp,'tp'
    return k,c.iloc[k],'time'
   last,z,why=sim(sl)
   _,zw,_=sim(sl+.5*atr.iloc[i])
   out.append([s,d.index[j],d.index[last],e,sl,tp,why,(1-z/e)*100-.16,(1-zw/e)*100-.16,(l.iloc[last+1:j+12]<=tp).any()])
x=pd.DataFrame(out,columns='coin t end entry stop target reason net wider_net later_tp'.split()).sort_values(['t','coin'])
x['group']=np.select([x.t.dt.month<8,x.t.dt.month<10,x.t.dt.month<12],['check','train','val'],'dec')
x['one_position']=False
last=None
for r in x.itertuples():
 if last is None or r.t>last:
  last=r.end
  x.loc[r.Index,'one_position']=True
x.round(10).to_csv(root/'short24_far.csv',index=False)
for a in [x,x[x.one_position]]:
 print(a.groupby('group').agg(n=('net','size'),wins=('net',lambda q:(q>0).sum()),avg=('net','mean'),total=('net','sum'),wide=('wider_net','mean')))
print(x[x.reason=='stop'].groupby('group').later_tp.agg(['size','sum']))
print(x.tail(5).to_string(index=False))
