from sweep_data import pairs,root,Path
import pandas as pd,numpy as np,json,itertools,sys
market=sys.argv[1]
folder=Path(market)
def load(s):
 frames=[pd.read_csv(f,header=None,skiprows=int(market=='perp')) for f in sorted(folder.glob(s+'USDT-1h-*.zip'))]
 f=folder/(s+'.json')
 if f.exists():frames.append(pd.DataFrame(json.loads(f.read_text())).iloc[:-1])
 if not frames:return
 d=pd.concat(frames,ignore_index=True).astype(float)
 d.index=pd.to_datetime(d[0].where(d[0]<1e14,d[0]/1000),unit='ms',utc=True)
 d=d[~d.index.duplicated()].sort_index().asfreq('h').loc['2026-08-01':'2026-12-19 06:00']
 return d
