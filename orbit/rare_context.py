from .rare_select import *
x=load(range(6,12))
for k,g in grid(x[x.s.isin(['XAU','XAG'])]):
 if k in ['momentum:10:0.04:btc','ema:3:0.02:wick','momentum:10:0:sell']:print('metals',k,len(g))
news=pd.read_csv(ROOT/'fast_events.csv',parse_dates=['local_time']).local_time
tg=pd.read_csv('top/alerts.csv',parse_dates=['entry'])
for k,g in pd.read_csv(ROOT/'rare_verified.csv',parse_dates=['time']).groupby('key'):
 g=g[g.time.dt.month>=8]
 for typ in ['news','tg']:
  hits=[]
  for row in g.itertuples():
   events=news if typ=='news' else tg[tg.symbol==row.s].entry
   delta=(row.time-events).dt.total_seconds()
   if delta.between(60,3600).any():hits.append(row.usd)
  print(k,typ,len(hits),sum(hits))
