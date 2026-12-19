"""July only. Rules and exits fixed in the Aug-Dec screen."""
from .universe100 import ROOT,Path,stamp,roll,lag,np,pd,quote
from .lab_market import PAIRS
from concurrent.futures import ThreadPoolExecutor
from urllib.request import urlopen
from bot.research.patterns import Market,detect
from .universe100 import agg
import io,zipfile
folder=Path('julycheck');folder.mkdir(exist_ok=True)
def getj(x):
 s,k=x
 p=s+'USDT' if k=='spot' else PAIRS[s]
 name=p+('-fundingRate' if k=='funding' else '-15m')+'-2026-07.zip'
 path=folder/name.replace('.zip','_'+k+'.zip')
 if path.exists():return
 prefix='spot/monthly/' if k=='spot' else 'futures/um/monthly/'
 section='fundingRate/'+p+'/' if k=='funding' else 'klines/'+p+'/15m/'
 for _ in range(2):
  try:
   b=urlopen('https://data.binance.vision/data/'+quote(prefix+section+name),timeout=25).read()
   with zipfile.ZipFile(io.BytesIO(b)) as z:assert z.testzip() is None
   path.write_bytes(b);return
  except Exception as e:err=str(e)
 print('missing',s,k,err,flush=True)
if __name__=='__main__':
 with ThreadPoolExecutor(15) as pool:list(pool.map(getj,[(s,k) for s in PAIRS.dropna().index for k in ['spot','perp','funding']]))
def spot(s):
 a=pd.read_csv(folder/f'{s}USDT-15m-2026-07_spot.zip',header=None).values[:,[0,1,2,3,4,5,7]].astype(float)
 a[:,0]//=1000000
 return a
def signal(a,btc,s):
 market=Market(s+'USDT',agg(a,1),agg(a,4),agg(a,16),agg(btc,1),agg(btc,4))
 t,o,h,l,c,v,q=a.T
 vol=q/np.maximum(1,lag(roll(q,20)))
 eligible=(q>10000)&(roll(q,96,'sum')>=1e6)
 rows=[]
 for e in detect(market):
  if e['pattern']!='btc_divergence':continue
  i=e['i'];d=e['side']
  if i<671 or i+5>=len(a) or not eligible[i] or d*(btc[i,4]-btc[i-4,4])<=0:continue
  ts=int(t[i+2])
  if (ts+18000-900)%86400>22*3600+2700:continue
  rows.append((i+2,s,vol[i],d,market.atr[i]/c[i]))
 return rows
def loadj(s):
 p=PAIRS[s]
 a=spot(s); b=pd.read_csv(folder/f'{p}-15m-2026-07_perp.zip')
 f=pd.read_csv(folder/f'{p}-fundingRate-2026-07_funding.zip')
 ix=np.arange(stamp(7),stamp(8),900)
 assert np.array_equal(a[:,0],ix) and np.array_equal(b.open_time.values//1000,ix)
 ft=f.calc_time.values//60000
 assert np.diff(np.r_[stamp(7)//60,ft,stamp(8)//60]).max()<=481
 return a,b[['open','high','low','close']].values,ft,f.last_funding_rate.values
def prior():
 btc=spot('BTC');rows=[];data={}
 for s in PAIRS.dropna().index:
  try:data[s]=loadj(s)
  except (AssertionError,FileNotFoundError,ValueError):print('excluded',s);continue
  rows.extend(signal(data[s][0],btc,s))
 print('coverage',len(data))
 free=0;trades=[]
 for i,s,v,d,risk in sorted(rows,key=lambda w:(w[0],-w[2],w[1])):
  if i<free:continue
  free=i+4
  a,b,ft,r=data[s]
  p=b[i,0];sl=p*(1-d*2*risk);tp=p*(1+d*3*risk)
  for k in range(i,i+4):
   o,h,l,out=b[k]
   if l<=sl if d>0 else h>=sl:out=min(sl,o) if d>0 else max(sl,o);break
   if h>=tp if d>0 else l<=tp:out=tp;break
  t=a[i,0]
  fee=r[(ft>t//60)&(ft<(a[k,0]+900)//60)].sum()
  net=1000*d*(out/p-1-fee)-.6*(1+out/p)
  trades.append([pd.Timestamp(int(t)+18000,unit='s'),s,d,p,sl,tp,net])
 x=pd.DataFrame(trades,columns='time symbol side entry stop target usd'.split())
 print(len(x),x.usd.sum(),(x.usd>0).sum(),x.usd.sum()-x.groupby(x.time.dt.date).usd.sum().max())
 x.to_csv(ROOT/'basket_july.csv',index=False)
if __name__=='__main__':prior()
