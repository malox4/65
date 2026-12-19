from pathlib import Path
import json,pandas as pd
def read(f):
 a=pd.DataFrame(json.loads(f.read_text())).astype(float).iloc[:-1]
 a.index=pd.to_datetime(a[0],unit='ms',utc=True)
 return a
b=read(Path('perp/BTC.json'))[4]
t=b.index[-1]
print('Last closed bar start',t,'BTC',b.iloc[-1],b.tail(48).mean())
n=0
for f in sorted(Path('perp').glob('*.json')):
 d=read(f)
 if t!=d.index[-1]:continue
 n+=1
 o,h,l,c,v=[d[k].iloc[-1] for k in [1,2,3,4,7]]
 top=d[2].iloc[-25:-1].max()
 if h>top and c<top and c<o and h-c>=.65*(h-l) and v>=500000 and v>=1.5*d[7].iloc[-25:-1].median() and d[10].iloc[-1]/v<=.45:
  print(f.stem,'BTC condition',b.iloc[-1]<=b.tail(48).mean())
print(n)
