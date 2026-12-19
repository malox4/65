from .guard_grid import *
import json
cfg=('be',1.6,1.5,120)
def examine(months,events):
 items=[pd.read_pickle(p) for m in months for p in sorted(cache.glob(f'{m}_*.pkl'))]
 x=pd.concat([a[(a.tf==240)&(a.rule=='fade')] for a in items],ignore_index=True).sort_values(['t','rv','s'],ascending=[True,False,True])
 x['day']=(x.t+300)//1440
 events=events[events.type.str.startswith('bin')]
 e=events.minute.values
 x['event']=recent(x.t.values-1,e,60)
 out=[]
 for k,z in [('event',x[x.event]),('other',x[~x.event]),('all',x)]:
  z=z.drop_duplicates('day').reset_index(drop=True)
  if z.empty:print(k,'none');continue
  a,v=paths(z);b,w=paths(z,1)
  r=replay(z,a,v,cfg);late=replay(z,b,w,cfg,1)
  print(k,np.round(stat(r.usd),2),'delay',round(late.usd.sum(),2),'tiny',sum((r.usd>0)&(r.usd<.25)),'no best',round(r.usd.sum()-r.usd.max(),2))
  if k=='event':
   z['time']=pd.to_datetime(z.t+300,unit='m')
   z['late']=late.usd
   z['no_be']=replay(z,a,v,('fixed',1.6,2.4,120)).usd
   z['ids']=[' '.join(events.id[(events.minute>=t-61)&(events.minute<=t-1)]) for t in z.t]
   z=pd.concat([z,r],axis=1)
   out.append(z[['time','s','d','move','rv','price','stop','target','exit','minutes','usd','late','no_be','ids']])
 return pd.concat(out,ignore_index=True) if out else pd.DataFrame()
if __name__=='__main__':
 parts=[]
 for months in [range(5,12),[3,4],[1,2]]:
  if not list(cache.glob(str(months[0])+'_*.pkl')):continue
  print(months)
  part=examine(months,ev if months[0]>2 else pd.read_csv(ROOT/'guard_extended.csv'))
  parts.append(part)
 x=pd.concat(parts,ignore_index=True).sort_values('time')
 print('combined',np.round(stat(x.usd),2),'delay',x.late.sum(),'no_be',x.no_be.sum())
 print(x.groupby('exit').usd.agg(['size','sum']))
 x.to_csv(ROOT/'guard_news_trades.csv',index=False,float_format='%.8g')
