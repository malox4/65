from .guard_final import *
def audit_all():
 z=paper(load([1,2,3,4])).reset_index(drop=True)
 z['j']=z.i+2;z['m']=z.month;z['left']=z.time.dt.days_in_month*1440-z.j
 x=pd.concat([z,original()],ignore_index=True)
 a,v=paths(x)
 r=replay(x,a,v,configs()[1]);assert np.allclose(r.usd,np.r_[z.p16_12_60,original().usd])
 out=pd.concat([x[['time','s']],r],axis=1)
 for label,cfg in [('protect',configs()[26]),('wide',configs()[19]),('atr',configs()[40]),('stall',configs()[66])]:
  q=replay(x,a,v,cfg)
  out[label]=q.usd*np.minimum(1,.016/q.risk)
 out['peak_pct_before_exit']=[100*(max(a[1,i,:k-1],default=r.price[i])/r.price[i]-1) if k>1 else np.nan for i,k in enumerate(r.minutes)]
 out['low60_pct']=100*(a[2,:,:60].min(1)/r.price-1)
 out['target_min_after_loss']=[next((j+1 for j in range(k,min(120,x.left[i],1440-(x.t[i]+300)%1440)) if a[1,i,j]>=r.target[i]),0) if r.usd[i]<0 else np.nan for i,k in enumerate(r.minutes)]
 out.to_csv(ROOT/'guard_all.csv',index=False,float_format='%.9g')
 print(out.groupby('exit').usd.agg(['size','sum']))
 print(out.groupby(x.m).usd.agg(['size','sum']))
 print(out[out.usd<0].target_min_after_loss.to_list())
if __name__=='__main__':audit_all()
