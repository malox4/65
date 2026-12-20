from orbit.video30 import *
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
def train(x,nov=False):
 z=x.query('fit_n>=30 and val_n>=10 and fit_pnl>0 and val_pnl>0').copy()
 if nov:z=z.query('nov_n>=10 and nov_pnl>0').copy()
 return z[['coin','tf','id','side','fit_n','val_n']+(['nov_n'] if nov else [])]
def main():
 x=pd.read_csv(P/'profiles.csv');v=pd.read_csv(P/'events.csv');v.t=pd.to_datetime(v.t,utc=True)
 z=train(x);w=train(x,True);w.to_csv(P/'allowlist.csv',index=False)
 src=pd.read_csv(P/'sources.csv');out=src.merge(x.groupby('id')[['nov_n','nov_w','nov_pnl','dec_n','dec_w','dec_pnl']].sum(),on='id')
 for t in ['nov','dec']:out[t+'_wr']=100*out[t+'_w']/out[t+'_n'];out[t+'_avg_usd']=out[t+'_pnl']/out[t+'_n']
 out.round(4).to_csv(P/'results.csv',index=False)
 coins=v.coin.unique().tolist();ix,data,cut=followup(coins);dec=ix.searchsorted(pd.Timestamp('2026-12-01',tz='UTC'))
 summary={}
 for name,signals in [('frozen',v),('filtered',v[v.t>=ix[dec]].merge(w,left_on=['coin','tf','strategy','side'],right_on=['coin','tf','id','side'])),('pepe',v[v.coin=='1000PEPE'])]:
  start=dec if name=='filtered' else 0
  res,tr=portfolio(signals,ix[start:],{c:a[start:] for c,a in data.items()},True)
  tr.to_csv(P/(name+'.csv'),index=False);summary[name]=res;print(name,res)
 (P/'summary.json').write_text(json.dumps(summary,default=lambda x:x.item(),indent=2))
 fig,axes=plt.subplots(2,1,figsize=(11,7),layout='constrained')
 for ax,status in zip(axes,['TP','SL']):
  row=tr[tr.status==status].iloc[0];t=pd.Timestamp(row.t);end=pd.Timestamp(row.end)
  a=pd.DataFrame(data['1000PEPE'],index=ix,columns=['o','h','l','c']).loc[t-pd.Timedelta(minutes=150):end+pd.Timedelta(minutes=30)]
  a=a.resample('5min').agg({'o':'first','h':'max','l':'min','c':'last'})
  for j,(o,h,l,c) in enumerate(a.values):
   col='#147f70' if c>o else '#ce4850';ax.vlines(j,l,h,color=col);ax.add_patch(Rectangle((j-.35,min(o,c)),.7,max(abs(o-c),1e-8),color=col))
  for key,col in [('entry','#3054a0'),('stop','#bd3434'),('target','#087955')]:
   y=row[key];ax.axhline(y,color=col,ls='--',lw=1);ax.text(1.005,y,dict(entry='Вход',stop='SL',target='TP')[key]+f' {y:.8f}',transform=ax.get_yaxis_transform(),va='center',color=col)
  ax.axvline(a.index.searchsorted(t),color='#3054a0',lw=1);ax.scatter(a.index.searchsorted(end-pd.Timedelta(minutes=1),side='right')-1,row.exit,s=65,color='black',zorder=5)
  ticks=np.linspace(0,len(a)-1,6).astype(int);ax.set_xticks(ticks,a.index[ticks].strftime('%d.%m %H:%M'));ax.set_title(f"1000PEPE · SHORT 15m · {status} · {row.pnl:+.2f} USD",loc='left');ax.grid(alpha=.15)
 fig.suptitle('Пробой и ретест VWAP | свечи 5 мин · UTC · чёрная точка — выход')
 fig.savefig(P/'examples.png',dpi=125)
if __name__=='__main__':main()
