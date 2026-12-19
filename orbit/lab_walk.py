"""Weekly expanding-window prediction. No use of future outcomes in the features."""
import os
for key in ['OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS']:os.environ[key]='1'
from . import lab_test as lab
from .lab_market import *
from sklearn.linear_model import Ridge
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline

def design(j,i):
    c=lab.spot
    x={k:v[j,i] for k,v in lab.signals.items() if not k.endswith(('_aligned','_counter','_flat'))}
    for n in (1,4,16,96):
        ret=c/prev(c,n)-1
        x[f'coin_{n}']=ret[j,i]
        x[f'btc_{n}']=ret[0,i]
        x[f'breadth_{n}']=(ret>0).mean(0)[i]
        x[f'rank_{n}']=pd.DataFrame(ret).rank(axis=0,pct=True).values[j,i]
    x['atr']=lab.atr[j,i]
    x['volume']=np.log(lab.volume[j,i])
    x['hour_sin']=np.sin(minute[i]*np.pi/720)
    x['hour_cos']=np.cos(minute[i]*np.pi/720)
    x['weekend']=(day[i]+3)%7>=5
    for key in ['basis','flow','fund','ret5','ret15','minute_vol','volume_ratio','wick']:
        x[key]=np.zeros(len(i))
    for k,(bars,ft,rate) in lab.markets.items():
        u=j==k;idx=i[u];end=(idx+1)*15-1
        o,h,l,cl,q=bars
        p=PAIRS[lab.SYMS[k]]
        x['basis'][u]=cl[end]/c[k,idx]/(1000 if p.startswith('1000') else 1)-1
        x['fund'][u]=rate[np.searchsorted(ft,end+1)-1]
        x['ret5'][u]=cl[end]/o[end-4]-1
        x['ret15'][u]=cl[end]/o[end-14]-1
        x['minute_vol'][u]=np.std((cl/o-1).reshape(-1,15),axis=1)[idx]
        vol=q.reshape(-1,15).sum(1)
        x['volume_ratio'][u]=vol[idx]/roll(vol,24)[idx]
        hi=h.reshape(-1,15).max(1)[idx];lo=l.reshape(-1,15).min(1)[idx]
        x['wick'][u]=(cl[end]-lo)/np.maximum(1e-12,hi-lo)
        with np.load(DIR/f'lab_{lab.SYMS[k]}.npz') as z:x['flow'][u]=z['delta'][idx]
    X=np.column_stack(list(x.values())).astype('float32')
    assert np.isfinite(X).all()
    return X

def predict(n):
    allowed=lab.ok&~lab.near_news(n)&(minute+1+n<=1440)
    i,j=np.nonzero(allowed.T)
    X=design(j,i)
    t=E[i]; y=np.zeros(len(i))
    for k,(bars,_,_) in lab.markets.items():
        u=j==k;idx=(i[u]+1)*15+1
        y[u]=10000*(bars[3,idx+n-1]/bars[0,idx]-1)
    y=y.clip(-200,200)
    models={'ridge':make_pipeline(StandardScaler(),Ridge(alpha=10000)),
        'trees':HistGradientBoostingRegressor(max_iter=45,max_leaf_nodes=8,min_samples_leaf=500,
            learning_rate=.07,l2_regularization=500,early_stopping=False,random_state=65)}
    predictions={k:np.zeros_like(lab.spot) for k in models}
    for start in range(lab.CUT,lab.END,7*86400):
        # Purge all labels that have not resolved before this week.
        fit=t+(n+1)*60<start
        test=(t>=start)&(t<start+7*86400)
        assert max(t[fit])+(n+1)*60<min(t[test])
        for key,model in models.items():
            model.fit(X[fit],y[fit])
            predictions[key][j[test],i[test]]=model.predict(X[test])
    predictions['blend']=.5*(predictions['ridge']+predictions['trees'])
    return predictions
def run():
    lab.load_markets()
    rows=[];ledger=[]
    for n in [15,60]:
        for model,a in predict(n).items():
            top=abs(a).argmax(0)
            for threshold in [0,12,24]:
                for delay in [1,2]:
                    free=0;deals=[]
                    for i in np.flatnonzero(abs(a).max(0)>threshold):
                        if i<free:continue
                        j=top[i];d=int(np.sign(a[j,i]))
                        r=lab.trade(i,j,d,n,2,delay)
                        deals.append(r)
                        if model=='blend' and threshold==12 and delay==1:
                            ledger.append([n,str(pd.Timestamp(E[i]+18060,unit='s')),lab.SYMS[j],d,a[j,i],r[3],r[10],r[11]])
                        free=i+16
                    rows.append([n,model,threshold,delay,*lab.score(deals)])
            print(n,model,flush=True)
    pd.DataFrame(ledger,columns='minutes Tashkent symbol side forecast_bp duration net_bp extreme'.split()).to_csv(ROOT/'lab_walk_trades.csv',index=False,float_format='%.5f')
    f=pd.DataFrame(rows,columns=['minutes','model','threshold_bp','delay']+lab.metrics)
    f.to_csv(ROOT/'lab_walk.csv',index=False,float_format='%.5f')
    print(f[f.delay==1].round(2).to_string(index=False))
if __name__=='__main__':run()
