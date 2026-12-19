"""Paper-only snapshot. CSV files named <symbol>.csv, aligned, closed Binance UM M1 candles."""
from .rare_screen import scan,first,pairs,pd
from pathlib import Path
def watch(folder):
 rows=[];cut=None
 for s in sorted(pairs):
  df=pd.read_csv(Path(folder)/(s+'.csv'))
  if df.empty or not df.open_time.is_monotonic_increasing:raise ValueError(s)
  start=pd.Timestamp(df.open_time.iloc[0],unit='ms')
  end=pd.Timestamp(df.open_time.iloc[-1],unit='ms')
  if start!=end.to_period('M').start_time:raise ValueError('need current UTC month from start')
  if cut is None:cut=end
  if end!=cut:raise ValueError('unaligned')
  rows.extend(row for row in scan(df,s) if row['setup']=='ema')
 if not rows:return 'WAIT'
 x=first(rows);t=int(cut.timestamp()/60)+2
 x=x[(x.t==t)&(x.d==1)]
 if x.empty or (cut+pd.Timedelta(minutes=63)).month!=cut.month:return 'WAIT'
 row=x.iloc[0]
 return f'PAPER LONG {pairs[row.s]} | Tashkent {row.time} | SL 0.984 x fill | TP 1.012 x fill | 60 min'
if __name__=='__main__':
 import sys
 print(watch(sys.argv[1]))
