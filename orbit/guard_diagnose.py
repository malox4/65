from .guard_original import *
from .guard_signals import recent,news,macro
def detail():
 x=original();a,v=paths(x)
 base=replay(x,a,v,configs()[1])
 out=x[['time','s','price','stop','target','usd']].copy()
 out['reason']=base.exit;out['minutes']=base.minutes
 for label,cfg in [('closer',configs()[25]),('extended',configs()[26]),('wide',configs()[19]),('stall',configs()[66]),('vol',configs()[40])]:
  r=replay(x,a,v,cfg)
  out[label]=r.usd*np.minimum(1,.016/r.risk)
 out['announcement']=recent(x.t.values-1,news,60)
 out['macro']=recent(x.t.values-1,macro,90)
 out['prior_low']=v[1]
 out['first10_close_pct']=100*(a[3,:,9]/a[0,:,0]-1)
 out['btc5_pct']=[100*(bars(m,'BTC')[3,j-2]/bars(m,'BTC')[3,j-7]-1) for m,j in zip(x.m,x.j)]
 out.to_csv(ROOT/'guard_detail.csv',index=False,float_format='%.8g')
 print(out[out.usd<0][['s','minutes','closer','extended','wide','stall','vol','announcement','macro','btc5_pct']].round(2).to_string(index=False))
 print(out.groupby('announcement').usd.agg(['size','sum']))
 print(out.groupby('macro').usd.agg(['size','sum']))
if __name__=='__main__':detail()
