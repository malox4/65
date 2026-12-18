"""Resample whole trading days including zero days. Descriptive intervals only."""
from .lab_market import *
def run():
    rng=np.random.default_rng(65)
    rows=[]
    for filename in ['lab_hs','lab_trades','lab_walk_trades']:
        f=pd.read_csv(ROOT/(filename+'.csv'))
        for group in ([15,60] if 'minutes' in f else [0]):
            sample=f[f.minutes==group] if group else f
            for start,end in [('2026-08-07','2026-10-01'),('2026-10-01','2026-12-01')]:
                days=pd.date_range(start,end,inclusive='left')
                y=sample.groupby(pd.to_datetime(sample.Tashkent).dt.normalize()).net_bp.agg(['sum','size']).reindex(days,fill_value=0)
                if not y['size'].sum():continue
                draw=rng.integers(len(days),size=(10000,len(days)))
                bp=y['sum'].values[draw].sum(1);n=y['size'].values[draw].sum(1)
                lo,hi=np.quantile(bp[n>0]/n[n>0],[.025,.975])
                rows.append([filename,group,start,len(days),y['size'].sum(),(y['sum']>0).sum(),(y['sum']<0).sum(),y['sum'].sum()/y['size'].sum(),lo,hi])
    out=pd.DataFrame(rows,columns='file horizon_if_model start days trades plus_days minus_days mean_bp low_bp high_bp'.split())
    print(out.to_string(index=False))
    out.to_csv(ROOT/'lab_uncertainty.csv',float_format='%.5f',index=False)
if __name__=='__main__':run()
