from .guard_grid import *
from .rare_long import paper,load
def held():
 x=paper(load([3,4])).reset_index(drop=True)
 x['j']=x.i+2;x['m']=x.month;x['left']=x.time.dt.days_in_month*1440-x.j
 x['usd']=x.p16_12_60
 a,v=paths(x);b,w=paths(x,1)
 print('rare',len(x))
 for label,cfg in [('base',configs()[1]),('protect',('fixed',1.6,1.1,120)),('atr',('atr',3,1.5,60)),('wide',('fixed',2.8,1.2,60))]:
  r=replay(x,a,v,cfg);y=replay(x,b,w,cfg,1)
  if label=='base':assert np.allclose(r.usd,x.usd)
  x[label]=r.usd*np.minimum(1,.016/r.risk)
  x[label+'_late']=y.usd*np.minimum(1,.016/y.risk)
  print(label,np.round(stat(x[label]),2),round(x[label+'_late'].sum(),2))
 x[['time','s','price','base','protect','atr','wide','base_late','protect_late','atr_late','wide_late']].to_csv(ROOT/'guard_held.csv',index=False,float_format='%.8g')
if __name__=='__main__':
 held()
 run([3,4],'control')
