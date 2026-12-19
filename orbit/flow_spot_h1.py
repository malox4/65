from hour_data import *
import pandas as pd,json
def load(s):
 a=[pd.read_csv(f,header=None) for f in sorted(Path('bars').glob(s+'USDT-1h-*.zip'))]
 f=Path('bars/'+s+'.json')
 if f.exists():a.append(pd.DataFrame(json.loads(f.read_text())).iloc[:-1])
 d=pd.concat(a,ignore_index=True).astype(float)
 d.index=pd.to_datetime(d[0].where(d[0]<1e14,d[0]/1000),unit='ms',utc=True)
 return d[~d.index.duplicated()].sort_index().asfreq('h')
btc=load('BTC')[1]
rows=[]
for s in pairs:
 d=load(s)
 o=d[1];r=d[4]/o-1
 v=d[7]/d[7].shift().rolling(24).mean()
 q=d[10]/d[7]
 for name,mask in [('buy',(r>.01)&(q>=.6)),('sell',(r<-.01)&(q<=.4)),('other_up',(r>.01)&(q<.6))]:
  last=-100
  for i in ((v>=3)&(d[7]>=1e6)&mask).to_numpy().nonzero()[0]:
   if i-last<72:continue
   last=i
   j=i+2
   if j>=len(o):continue
   t=o.index[j]
   for h in (1,24,72):
    if j+h>=len(o):continue
    u=o.index[j+h]
    if (t.month<10<=u.month) or (t.month<12<=u.month):continue
    if o.iloc[j-25:j+h+1].isna().any() or t not in btc or u not in btc:continue
    gross=100*(o.iloc[j+h]/o.iloc[j]-1)
    rows.append((name,'early' if t.month<10 else 'later' if t.month<12 else 'dec',s,t,h,gross-.24,gross-100*(btc[u]/btc[t]-1)))
a=pd.DataFrame(rows,columns='flow period coin time hours net excess'.split()).dropna()
a['win']=a.net>0
a['day']=a.time.dt.date
g=a.groupby(['flow','period','hours'])
out=g.agg(n=('coin','size'),coins=('coin','nunique'),days=('day','nunique'),wr=('win','mean'),mean_pct=('net','mean'),median_pct=('net','median'),vs_btc_pp=('excess','mean'))
out['ex_best_day']=g.net.sum().sub(a.groupby(['flow','period','hours','day']).net.sum().groupby(level=[0,1,2]).max())
print(out.round(3).to_string())
out.round(5).to_csv(root/'flow_results.csv')
