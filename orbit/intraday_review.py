"""Daily comparisons. These two series were selected retrospectively."""
from .intraday import *


def review():
    market={}
    coins=pd.read_csv(ROOT/'universe100.csv')
    for s in coins.symbol:
        a=np.concatenate([load(s),december(s)])
        market[s]=(int(a[0,0]),a[:,1:5],None,None)
    events=pd.read_csv(DIR/'intraday.csv',float_precision='round_trip')
    out=pd.DataFrame(index=pd.date_range('2026-08-12','2026-12-17'))
    for k in (0,2,5):
        rows=events[events['0']==k].itertuples(index=False,name=None)
        df=simulate(rows,8,market)
        name=['CHoCH','London_OB','Ultra'][(0,2,5).index(k)]
        daily=df.groupby(df.entry.dt.normalize()).agg(n=('R','size'),net_R=('R','sum'),stress_R=('stress','sum'))
        out=out.join(daily.add_prefix(name+'_')).fillna(0)
        print(name,metrics(df,'2026-08-12','2026-12-18'))
        part=df[df.entry>='2026-11-01']
        print(part.groupby('side').R.agg(['size','sum']))
        print((part.exit-part.entry).median(),part.exit.max(),part.entry.min())
    out.to_csv(ROOT/'intraday_comparison.csv',index_label='Tashkent',float_format='%.5f')

if __name__=='__main__':review()
