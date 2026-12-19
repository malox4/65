from .sweep_dec import *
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
 quiet=(abs(C/lag(C,4)-1)<.03)&(abs(C/prev-1)<.015)&(abs(C/lag(C,96)-1)<.10)&(roll(H,4,'max')/roll(L,4,'min')<1.04)&(Q<5*lag(roll(Q,20)))
 safe=(Q>=50000)&(roll(Q,96,'sum')>=1e7)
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
   if len(votes)<2 or z==0:break
   rows.append((s,start,d,price,stop,A[j-1],bool(quiet[i] and quiet[j-1]),votes,np.array([v[z:z+60] for v in [o,h,l,c]]),ft,rates,m))
   break
 return rows
if __name__=='__main__':
 import pickle
 with ProcessPoolExecutor(6) as pool:parts=list(pool.map(test,PAIRS.dropna().index))
 with open(base/'fast.pkl','wb') as f:pickle.dump(sum(parts,[]),f)
 print(len(sum(parts,[])))
