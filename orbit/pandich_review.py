import pandas as pd
from pathlib import Path
p=Path(__file__).parent
a=pd.read_csv(p/'mix_shortlist.csv')
names=['ultra_signals','matematik_26','zigzag_signals','buy_sell_v1','panda_scanner','zone_rank','Sweep','Supertrend TP','Liquidity EZ']
a=a[a.variant.isin(names)].copy()
a['block']=a['set'].str[-1]
r=a.groupby(['variant','block'])[['n','wins','net_R','double_cost_R']].sum()
r['wr']=r.wins/r.n
r.round(5).to_csv(p/'pandich_blocks.csv')
print(r.net_R.unstack().round(2))
