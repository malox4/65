from urllib.parse import quote
from .flow import *
from .lab_dec import series
from concurrent.futures import ThreadPoolExecutor
from urllib.request import urlopen
import json
base=Path('decflow')
base.mkdir(exist_ok=True)
def get(s,key,query):
 path=base/f'{s}-{key}.json'
 if not path.exists():
  for _ in range(3):
   try:
    with urlopen('https://fapi.binance.com/fapi/v1/'+query,timeout=15) as res:
     data=res.read()
     assert isinstance(json.loads(data),list)
     path.write_bytes(data)
    break
   except Exception:pass
 return json.loads(path.read_text())
def fetch(s):
 p=quote(PAIRS[s])
 try:
  for k in (0,1):
   get(s,'bars'+str(k),f'klines?symbol={p}&interval=15m&limit=1000&endTime={1797551999999-900000000*k}')
  get(s,'fees',f'fundingRate?symbol={p}&startTime=1796083200000&endTime=1797551999999&limit=1000')
 except Exception: print('missing',s,flush=True)
if __name__=='__main__':
 with ThreadPoolExecutor(16) as pool:list(pool.map(fetch,PAIRS.dropna().index))
names='tape order_block ob_inside ultra choch trend_pullback vwap_reclaim matic DR liq_ob'.split()
def test(s):
 p=quote(PAIRS[s])
 a=series(s)
 pages=sum([json.loads((DIR/f'{s}-dec{k}.json').read_text()) for k in [1,0]],[])
 buy=np.r_[pd.read_csv(DIR/f'{s}USDT-15m-2026-11.zip',header=None,usecols=[10]).values[:,0],[float(row[10]) for row in pages if row[0]>=stamp(12)*1000]]
 rules,_=extra(a,coins.set_index('symbol').loc[s,'tick'],s,series('BTC'),2*buy/np.maximum(a[:,6],1e-10)-1)
 bars=sum([get(s,'bars'+str(k),'') for k in [1,0]],[])
 b=np.array([[r[0]//1000,*map(float,r[1:5]),float(r[7])] for r in bars if r[0]>=stamp(12)*1000])
 t,O,H,L,C,Q=b.T
 assert np.array_equal(t,np.arange(stamp(12),stamp(12,18),900))
 fees=get(s,'fees','')
 ft=np.array([int(x['fundingTime'])//60000-stamp(12)//60 for x in fees])
 rates=np.array([float(x['fundingRate']) for x in fees])
 assert np.diff(np.r_[0,ft,len(C)*15]).max()<=481
 prev=lag(C);prev[0]=C[0]
 tr=np.maximum(H,prev)-np.minimum(L,prev)
 tr[13]=tr[:14].mean()
 A=np.r_[[np.nan]*13,pd.Series(tr[13:]).ewm(alpha=1/14,adjust=False).mean().values]
 safe=(abs(C/lag(C,4)-1)<.03)&(abs(C/prev-1)<.015)&(abs(C/lag(C,96)-1)<.10)&(roll(H,4,'max')/roll(L,4,'min')<1.04)&(Q<5*lag(roll(Q,20)))&(Q>=50000)&(roll(Q,96,'sum')>=1e7)
 for day in [4,9,10,15]:
  diff=(t+900-stamp(12,day))//60-(1140 if day==9 else 810)
  safe&=~((diff>=-91)&(diff<60))
 free=0;rows=[]
 events=sorted(sweep(H,L,C,A))
 setups={v[0]+1 for v in events}
 for i,d,price,stop in events:
  m=(i+1)*15
  if m<free or not safe[i] or (m+300)%1440>=1379:continue
  end=min(m+900,m+1379-(m+300)%1440,len(C)*15-362)
  free=end
  for j in range(i+1,(end+14)//15):
   if (L[j]>price if d==1 else H[j]<price):continue
   votes=[k for k in names if rules[k][2880+j-1]==d]
   # Skip minute download when cooldown cannot affect any subsequent setup.
   if len(votes)<2 and j>i+1 and j*15+15<=end and (O[j]-stop)*d>0 and safe[j-1] and j+4 not in setups:
    free=j*15+60
    break
   r=get(s,str(j),f'klines?symbol={p}&interval=1m&startTime={int(t[j])*1000}&limit=75')
   assert len(r)==75 and all(row[0]==(t[j]+60*u)*1000 for u,row in enumerate(r))
   o,h,l,c=np.array([list(map(float,row[1:5])) for row in r]).T
   hit=np.flatnonzero(l<=price if d==1 else h>=price)
   hit=hit[(hit<15)&(j*15+hit>m)&(j*15+hit<end)]
   if not len(hit):continue
   z=hit[0];start=j*15+z
   if not safe[j-1] or (o[z]-stop)*d<=0:break
   free=start+60
   if len(votes)<2:break
   target=price+2*(price-stop)
   for k in range(z,z+60):
    if (l[k]<=stop if d>0 else h[k]>=stop):out=min(o[k],stop) if d>0 else max(o[k],stop);break
    if k>z and (h[k]>=target if d>0 else l[k]<=target):out=target;break
    out=c[k]
   net=10000*d*(out/price-1-rates[(ft>start)&(ft<=j*15+k)].sum())-6*(1+out/price)
   rows.append([s,pd.Timestamp(int(t[j])+z*60+18000,unit='s'),d,'+'.join(votes),net,100*(max(h[z:k+1])/min(l[z:k+1])-1),z>0])
   break
 return rows
def check(s):
 try:return test(s)
 except Exception as ex:
  import traceback
  print(s,traceback.format_exc()[-260:],flush=True)
  return None
if __name__=='__main__':
 with ThreadPoolExecutor(16) as pool:parts=list(pool.map(check,PAIRS.dropna().index))
 print('coverage',sum(x is not None for x in parts),flush=True)
 df=pd.DataFrame(sum([x for x in parts if x is not None],[]),columns='symbol entry side votes net_bp span delayed'.split())
 df.to_csv(ROOT/'sweep_dec.csv',index=False)
 print(df.to_string(index=False))
