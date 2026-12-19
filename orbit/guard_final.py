from .guard_check import *
def compare_rare():
 x=paper(load([1,2,3,4])).reset_index(drop=True)
 x['j']=x.i+2;x['m']=x.month;x['left']=x.time.dt.days_in_month*1440-x.j
 a,v=paths(x);b,w=paths(x,1)
 for label,cfg in [('base',configs()[1]),('protect',('fixed',1.6,1.1,120)),('atr',('atr',3,1.5,60)),('wide',('fixed',2.8,1.2,60)),('stall',configs()[66])]:
  r=replay(x,a,v,cfg);y=replay(x,b,w,cfg,1)
  if label=='base':assert np.allclose(r.usd,x.p16_12_60)
  x[label]=r.usd*np.minimum(1,.016/r.risk)
  x[label+'_late']=y.usd*np.minimum(1,.016/y.risk)
  print(label,np.round(stat(x[label]),2),round(x[label+'_late'].sum(),2))
 x[['time','s','price','base','protect','atr','wide','stall','base_late','protect_late','atr_late','wide_late','stall_late']].to_csv(ROOT/'guard_jan_apr.csv',index=False,float_format='%.8g')
if __name__=='__main__':compare_rare()
