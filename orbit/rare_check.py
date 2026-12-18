from .rare_select import *
KEY='momentum:10:0.04:btc'
EXIT='p24_12_30'
def select(a):
 x=a[(a.rule=='momentum')&(a.rv>=10)&(a.shock>=.04)&(a.btc>.001)].drop_duplicates('day').copy()
 x['goal']=x.price*(1+.012*x.d)
 x['stop']=x.price*(1-.024*x.d)
 return x
def check(months):
 x=select(load(months))
 y=select(load(months,3))
 assert x[['s','t','d']].equals(y[['s','t','d']])
 x['delayed']=y[EXIT]
 for m,g in x.groupby('month'):print(m,score(g[EXIT]),g.delayed.sum())
 for g in [x,x[~x.month.isin([8,9,10])]]:print('combined',score(g[EXIT]),g.delayed.sum())
 x[['time','s','d','shock','rv','btc','price','goal','stop',EXIT,'delayed']].to_csv(ROOT/'rare_entries.csv',index=False,float_format='%.10g')
if __name__=='__main__':check(range(6,12))
