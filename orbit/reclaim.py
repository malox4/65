from market_io import *
btc=load('BTC')[4]
ma=btc.rolling(48).mean()
trend=(btc>ma).where(ma.notna())
rows=[]
for s in pairs:
 d=load(s)
 if d is None:continue
 o,h,l,c=[d[k] for k in range(1,5)]
 atr=pd.concat([h-l,(h-c.shift()).abs(),(l-c.shift()).abs()],axis=1).max(axis=1).rolling(14).mean()
 vol=d[7]/d[7].shift().rolling(24).median()
 buys=d[10]/d[7]
 O,H,L,C=[x.to_numpy() for x in (o,h,l,c)]
 for side,k in itertools.product(([1,-1] if market=='perp' else [1]),[6,24,48]):
  up=side==1
  edge=l.rolling(k).min().shift() if up else h.rolling(k).max().shift()
  wick=l if up else h
  mask=((edge-wick)*side>0)&((c-edge)*side>0)&((c-o)*side>0)&(vol>=1.5)&(d[7]>=500000)&((c-l if up else h-c)>=.65*(h-l))
  for i in np.flatnonzero(mask):
   j=i+1
   if j+11>=len(d) or np.isnan(O[j:j+12]).any() or d.index[j].month!=d.index[j+11].month:continue
   entry=O[j]
   if side*(entry-edge.iloc[i])<=0:continue
   filters=[True,(buys.iloc[i]-.5)*side>=.05,trend.get(d.index[i])==up,(buys.iloc[i]-.5)*side>=.05 and trend.get(d.index[i])==up]
   for buf in [.15,.65]:
    risk=side*(entry-wick.iloc[i])+buf*atr.iloc[i]
    if not .004<=risk/entry<=.03:continue
    for target in [.8,1.5,2.5]:
     for a in range(j,j+12):
      pnl=side*(C[a]-entry);reason='time'
      if side*(O[a]-entry)<=-risk:pnl=side*(O[a]-entry);reason='stop';break
      if side*((L[a] if up else H[a])-entry)<=-risk:pnl=-risk;reason='stop';break
      if side*((H[a] if up else L[a])-entry)>=target*risk:pnl=target*risk;reason='tp';break
     for fi,ok in enumerate(filters):
      if ok:rows.append((f'{side}_{k}_{fi}_{buf}_{target}',s,d.index[j],d.index[a],entry,entry-side*risk,entry+side*target*risk,reason,pnl/entry*100))
a=pd.DataFrame(rows,columns='rule coin t end entry stop target reason gross'.split()).sort_values(['t','coin'])
fee=.16 if market=='perp' else .24
a['net']=a.gross-fee
a['win']=a.net>0
a['part']=np.select([a.t.dt.month<10,a.t.dt.month<12],['train','val'],'dec')
a['day']=a.t.dt.date
kept=[]
for _,x in a.groupby('rule'):
 last={}
 for z in x.itertuples():
  if z.coin in last and last[z.coin]>=z.t:continue
  last[z.coin]=z.end
  kept.append(z.Index)
a=a.loc[kept]
g=a.groupby(['rule','part'])
r=g.agg(n=('net','size'),coins=('coin','nunique'),days=('day','nunique'),mean=('net','mean'),wr=('win','mean'),total=('net','sum'))
r['stress']=r['mean']-fee
r['without_best_day']=r.total-a.groupby(['rule','part','day']).net.sum().groupby(level=[0,1]).max()
r.round(6).to_csv(root/(market+'_grid.csv'))
tr=r.xs('train',level=1)
rank=tr[tr.n>=40].sort_values(['without_best_day','mean'],ascending=False)
if rank.empty:sys.exit('no training data')
pick=rank.index[0] if len(sys.argv)<3 else rank.loc[rank.index.str.startswith(sys.argv[2]+'_')].index[0]
if len(sys.argv)>2:market+='_'+sys.argv[2]
print(market,len(r.index.levels[0]),pick,r.loc[pick].round(4),sep='\n')
print(r.groupby(level=1)['mean'].agg(['size',lambda x:(x>0).sum()]))
x=a[a.rule==pick]
x.round(8).to_csv(root/(market+'_picked.csv'),index=False)
print(x.groupby(['part','reason']).net.agg(['size','sum']).round(3))
print(x.tail(3).to_string(index=False))
