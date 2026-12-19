from .flow import *
names='tape order_block ob_inside ultra choch trend_pullback vwap_reclaim matic DR liq_ob'.split()
def audit():
 x=pd.read_csv(DIR/'flow.csv').query("rule=='Sweep' and tf==15 and limit==60 and votes>=2").sort_values('entry').copy()
 def votes(row):
    i=int((pd.Timestamp(row.entry)-pd.Timestamp('2026-08-01 05:00')).total_seconds()//900)-1
    with np.load(DIR/f'lab_{row.symbol}.npz') as z:return '+'.join(k for k in names if z[k][i]==row.side)
 x['signals']=x.apply(votes,axis=1)
 assert (x.signals.str.count('[+]')+1==x.votes).all()
 x['delayed']=pd.to_datetime(x.entry).dt.minute%15>0
 x.to_csv(ROOT/'sweep_audit.csv',index=False)
 for g in [x,x[x.delayed],x[x.span<3],x[x.delayed&(x.span<3)],x[~x.signals.str.contains('ob_inside')]]:
    print(len(g),(g.net_bp>0).mean(),g.net_bp.sum()/10,(g.net_bp-12).sum()/10)
 print(x.groupby('signals').net_bp.agg(['size','sum']).nlargest(8,'size'))
if __name__=='__main__':audit()
