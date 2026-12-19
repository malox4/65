import pandas as pd,numpy as np,sys
from pathlib import Path
market=sys.argv[1]
root=Path(__file__).parent
from market_io import load
if len(sys.argv)>2:market+='_'+sys.argv[2]
a=pd.read_csv(root/(market+'_picked.csv'),parse_dates=['t','end'])
cache={}
out=[]
fee=.16 if market.startswith('perp') else .24
for x in a[a.reason=='stop'].itertuples():
 if x.coin not in cache:cache[x.coin]=load(x.coin)
 d=cache[x.coin]
 j=d.index.get_loc(x.t)
 side=int(x.rule.split('_')[0]);e=x.entry
 tr=pd.concat([d[2]-d[3],(d[2]-d[4].shift()).abs(),(d[3]-d[4].shift()).abs()],axis=1).max(axis=1)
 atr=tr.iloc[j-14:j].mean()
 bars=d.iloc[j:j+12]
 later=bars[bars.index>x.end]
 mx=2 if side==1 else 3
 mn=5-mx
 risk=abs(e-x.stop)+.5*atr
 pnl=side*(bars.iloc[-1][4]-e)
 reason='time'
 for _,r in bars.iterrows():
  if side*(r[mn]-e)<=-risk:
   pnl=min(-risk,side*(r[1]-e));reason='stop';break
  if side*(r[mx]-x.target)>=0:
   pnl=side*(x.target-e);reason='tp';break
 out.append([x.coin,x.t,x.part,int((x.end-x.t).total_seconds()/3600)+1,((later[mx]-x.target)*side>=0).any(),((later[4]-e)*side>0).any(),x.net,reason,100*pnl/e-fee])
b=pd.DataFrame(out,columns='coin utc part bar target_later close_recovered net wider_exit wider_net'.split())
b.round(6).to_csv(root/(market+'_stops.csv'),index=False)
print(b.groupby('part').agg(n=('bar','size'),first=('bar',lambda x:(x==1).sum()),target=('target_later','sum'),recover=('close_recovered','sum'),delta=('wider_net','sum')))
print((a.groupby('part').net.sum()+b.groupby('part').wider_net.sum()-b.groupby('part').net.sum())/a.groupby('part').size())
