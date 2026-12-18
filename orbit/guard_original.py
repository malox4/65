from .guard_exit import *
def stat(p):
 p=np.asarray(p);e=np.r_[0,p.cumsum()]
 return [len(p),sum(p>0),p.sum(),(np.maximum.accumulate(e)-e).max(),p.sum()-len(p)*1.2,p.min()]
def compare(x):
 a,v=paths(x);ad,vd=paths(x,1)
 rows=[];allp=[]
 for cfg in configs():
  r=replay(x,a,v,cfg);y=replay(x,ad,vd,cfg,1)
  rows.append([str(cfg),*stat(r.usd),y.usd.sum(),sum((x.usd<0)&(r.usd>0)),sum((x.usd>0)&(r.usd<0)),(r.usd*np.minimum(1,.016/r.risk)).sum()])
  allp.append(r.usd.values)
 out=pd.DataFrame(rows,columns='cfg n wins net dd stress worst late saved lost size_cap'.split())
 out.to_csv(ROOT/'guard_exits.csv',index=False,float_format='%.5f')
 print(out.nlargest(5,'net').round(2).to_string(index=False))
 for k in [1,13,19,22,25,28]:print(out.iloc[k].round(3).values)
 return pd.DataFrame(np.array(allp).T,columns=out.cfg)
if __name__=='__main__':
 x=original();compare(x).to_csv(ROOT/'guard_matrix.csv',index=False,float_format='%.4f')
