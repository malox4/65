from .flow import *
from urllib.request import urlopen
from concurrent.futures import ThreadPoolExecutor
import zipfile,io
def fetch(args):
 s,d,k=args
 name=f'{s}USDT-{k}-2026-12-{d:02}.zip'
 path=Path('decflow')/name
 if path.exists():return
 area='metrics' if k=='metrics' else 'klines'
 sub='' if k=='metrics' else '1m/'
 for _ in range(2):
  try:
   data=urlopen(f'https://data.binance.vision/data/futures/um/daily/{area}/{s}USDT/{sub}{name}',timeout=45).read()
   with zipfile.ZipFile(io.BytesIO(data)) as z:z.read(z.namelist()[0])
   path.write_bytes(data);return
  except Exception as ex:err=str(ex)
 print(name,err,flush=True)
if __name__=='__main__':
 Path('decflow').mkdir(exist_ok=True)
 with ThreadPoolExecutor(16) as pool:list(pool.map(fetch,[(s,d,k) for d in range(1,18) for s in ['BTC','ETH','SOL'] for k in ['1m','metrics']]))
def december_test(s):
 import json
 base=Path('decflow')
 def read(k):
  return pd.concat([pd.read_csv(base/f'{s}USDT-{k}-2026-12-{d:02}.zip') for d in range(1,18)])
 a=read('1m')
 idx=pd.date_range('2026-12-01',periods=17*1440,freq='min')
 assert np.array_equal(pd.to_datetime(a.open_time,unit='ms'),idx)
 f=read('metrics').set_index('create_time')
 f.index=pd.to_datetime(f.index)
 oi=f.sort_index().reindex(idx).shift(4).sum_open_interest.values[14::15]
 oi=np.where(oi>0,oi,np.nan)
 ch=oi/lag(oi)-1
 funding=base/f'{s}.json'
 if not funding.exists() or not funding.stat().st_size:
  funding.write_bytes(urlopen(f'https://fapi.binance.com/fapi/v1/fundingRate?symbol={s}USDT&startTime=1796083200000&endTime=1797551999999&limit=1000').read())
 fees=json.loads(funding.read_text())
 ft=np.array([(int(x['fundingTime'])//1000-stamp(12))//60 for x in fees])
 rates=np.array([float(x['fundingRate']) for x in fees])
 assert np.diff(np.r_[0,ft,len(a)]).max()<=481
 o,h,l,c,q=a[['open','high','low','close','quote_volume']].values.T
 H=h.reshape(-1,15).max(1);L=l.reshape(-1,15).min(1);C=c[14::15];Q=q.reshape(-1,15).sum(1)
 prev=lag(C);prev[0]=C[0]
 tr=np.maximum(H,prev)-np.minimum(L,prev)
 tr[13]=np.mean(tr[:14])
 A=np.r_[[np.nan]*13,pd.Series(tr[13:]).ewm(alpha=1/14,adjust=False).mean().values]
 r=C/prev-1
 safe=(abs(C/lag(C,4)-1)<.03)&(abs(r)<.015)&(abs(C/lag(C,96)-1)<.10)&(roll(H,4,'max')/roll(L,4,'min')<1.04)&(Q<5*lag(roll(Q,20)))&(Q>=50000)&(roll(Q,96,'sum')>=1e7)
 rows=[];free=0
 for i in np.flatnonzero(safe&(abs(r)>.003)&(ch<-.002)):
  t=(i+1)*15
  if t<free or t+62>=len(c) or (t+300)%1440>=1379 or t>=len(c)-300:continue
  if any(-91<=t-((d-1)*1440+(1140 if d==9 else 810))<60 for d in [4,9,10,15]):continue
  start=t+1;free=start+60
  for mode in ['fade','unwind']:
   d=np.sign(r[i])*(-1 if mode=='fade' else 1)
   p=o[start];stop=C[i]-1.5*d*A[i];target=p+2*(p-stop)
   if (p-stop)*d<=0:continue
   for k in range(start,start+60):
    if (l[k]<=stop if d>0 else h[k]>=stop):out=min(o[k],stop) if d>0 else max(o[k],stop);break
    if (h[k]>=target if d>0 else l[k]<=target):out=target;break
    out=c[k]
   net=10000*d*(out/p-1-rates[(ft>start)&(ft<=k)].sum())-6*(1+out/p)
   rows.append([s,mode,idx[start]+pd.Timedelta(hours=5),d,r[i],ch[i],net,100*(h[start:k+1].max()/l[start:k+1].min()-1)])
 return rows
if __name__=='__main__':
 df=pd.DataFrame(sum([december_test(s) for s in ['BTC','ETH','SOL']],[]),columns='symbol rule entry side ret oi_change net_bp span'.split())
 df.to_csv(ROOT/'flow_dec.csv',index=False,float_format='%.7f')
 print(df.groupby(['rule','symbol']).net_bp.agg(['size','mean','sum']))
 print(df.groupby('rule').net_bp.agg(['size','mean','sum',lambda x:(x>0).mean()]))
