from .guard_signals import *
from .guard_original import *
def basket(months):
 x=pd.concat([pd.read_pickle(p) for m in months for p in sorted(cache.glob(f'{m}_*.pkl'))],ignore_index=True)
 x=x.sort_values(['t','rv','s'],ascending=[True,False,True])
 x['day']=(x.t+300)//1440
 x['macro']=recent(x.t.values-1,macro,90);x['news']=recent(x.t.values-1,news,60)
 a=[]
 for name,mask in [('all',np.ones(len(x),bool)),('macro',x.macro),('news',x.news),('quiet',~x.news&~x.macro),('extreme',(x.rv>=8)&(x.move.abs()>=.015)),('long',x.d==1)]:
  g=x[mask].drop_duplicates(['day','tf','rule']).copy()
  g['key']=g.tf.astype(str)+'_'+g.rule+'_'+name
  a.append(g)
 return pd.concat(a,ignore_index=True)
def run(months,label):
 x=basket(months)
 if label=='fit':
  x=x[x.groupby('key').t.transform('size')>=25].reset_index(drop=True)
 else:
  chosen=pd.read_csv(ROOT/'guard_picks.csv')
  x=x[x.key.isin(chosen.key)].reset_index(drop=True)
 print(label,len(x),x.key.nunique(),flush=True)
 u=x.drop_duplicates(['m','s','j','d']).copy()
 idx=u.set_index(['m','s','j','d']).index.get_indexer(pd.MultiIndex.from_frame(x[['m','s','j','d']]))
 a,v=paths(u);b,w=paths(u,1)
 rows=[]
 for cfg in configs():
  if label!='fit' and str(cfg) not in chosen.cfg.values:continue
  r=replay(u,a,v,cfg);l=replay(u,b,w,cfg,1)
  pnl=(r.usd*np.minimum(1,.016/r.risk)).values[idx]
  late=(l.usd*np.minimum(1,.016/l.risk)).values[idx]
  for key,z in x.groupby('key',sort=False).indices.items():
   if label!='fit' and not ((chosen.key==key)&(chosen.cfg==str(cfg))).any():continue
   y=pnl[z];q=late[z];m=x.m.values[z]
   rows.append([key,str(cfg),*stat(y),q.sum(),y[m<=8].sum(),y[m>8].sum(),y.sum()-y.max(),sum(q>0)])
 out=pd.DataFrame(rows,columns='key cfg n wins net dd stress worst late early later no_best latewins'.split())
 out['wr']=out.wins/out.n
 out['rank']=np.minimum(out.wr,out.latewins/out.n)-.8/np.sqrt(out.n)+.01*(np.minimum(out.stress,out.late)-out.dd)/out.n
 out=out.sort_values('rank',ascending=False)
 if label=='fit':
  out.to_pickle('guard/grid.pkl')
  good=out.query('early>0 and later>0 and stress>0 and late>0 and no_best>0 and wr>=.6')
  print('all',len(out),'pass',len(good))
  pick=good.drop_duplicates('key').head(3)
  pick.to_csv(ROOT/'guard_picks.csv',index=False)
  out=out.groupby(out.key.str.split('_').str[0],sort=False).head(3)
 out.to_csv(ROOT/f'guard_{label}.csv',index=False,float_format='%.5f')
 print(out.head(4).round(2).to_string(index=False))
if __name__=='__main__':run(range(5,12),'fit')
