"""Post-selection diagnostics. Thresholds using the holding period are ex post only."""
from . import lab_test as lab
from .lab_market import *
from itertools import product
def independent():
    # Separate spot long simulations on every pair at next M15 open.
    rows=[]
    for j,s in enumerate(lab.SYMS):
        a=load(s)
        for name in ['old_OB','head_shoulders_flat','families_3','VWAP_tape_aligned','repo_10_bars3','ten_3_bars3']:
            n=180 if name=='head_shoulders_flat' else 60
            tp=1 if name=='VWAP_tape_aligned' else 2
            valid=lab.WINDOW&lab.eligible[j]&lab.safe[j]&~lab.near_news(n)&(lab.signals[name][j]==1)
            entries=[];free=0
            for i in np.flatnonzero(valid):
                if i<free:continue
                p=a[i+1,1];risk=max(.006,1.5*lab.atr[j,i])
                for _,o,h,l,c,*_ in a[i+1:i+1+min(n//15,(1440-int(minute[i]))//15)]:
                    if l<=p*(1-risk):out=min(o,p*(1-risk));break
                    if h>=p*(1+tp*risk):out=p*(1+tp*risk);break
                else:out=c
                entries.append((i,1e4*(out/p-1)-11*(1+out/p)))
                free=i+16
            row=[s,name]
            for early in [True,False]:
                x=[r for i,r in entries if (E[i]<lab.CUT)==early]
                row.extend([len(x),sum(r>0 for r in x),sum(x)])
            rows.append(row)
    f=pd.DataFrame(rows,columns='symbol signal fit_n fit_wins fit_bp test_n test_wins test_bp'.split())
    f.to_csv(ROOT/'lab_spot.csv',index=False,float_format='%.4f')
    print(f.groupby('signal').agg({'test_bp':['sum',lambda s:(s>0).sum()],'test_n':['sum',lambda s:(s>0).sum()]}))
def basis():
    extra={}
    for k in ['premium','discount','basis_trend','basis_revert','basis_flow','crowded_fade','crowded_follow']:
        extra[k]=np.zeros_like(lab.signals['old_OB'])
    for j,(bars,ft,rate) in lab.markets.items():
        f=bars[3,14::15]/(1000 if PAIRS[lab.SYMS[j]].startswith('1000') else 1)
        b=f/lab.spot[j]-1
        z=(b-lag(roll(b,96)))/np.maximum(.0001,lag(roll(b,96,'std')))
        # Last settled funding known strictly before the signal.
        idx=np.searchsorted(ft,(E-T[0])//60)-1
        rate0=np.where(idx>=0,rate[idx],0)
        x=signed((z< -2)&(b<-.001),(z>2)&(b>.001))
        extra['premium'][j]=np.minimum(x,0)
        extra['discount'][j]=np.maximum(x,0)
        extra['basis_revert'][j]=x
        extra['basis_trend'][j]=-x
        extra['basis_flow'][j]=x*(x==lab.signals['trend_flow'][j])
        crowd=signed((rate0<-.0001)&(b<-.001),(rate0>.0001)&(b>.001))
        extra['crowded_fade'][j]=crowd
        extra['crowded_follow'][j]=-crowd
    return extra

def audit():
    rows=[];records=[]
    tests=[('head_shoulders_flat',180,2),('families_3',60,2),('VWAP_tape_aligned',60,1),('ten_3_bars3',60,2),('old_OB',60,2)]
    extra=basis()
    lab.signals.update(extra)
    tests.extend((k,n,2) for k in extra for n in [15,60,180])
    for name,n,tp in tests:
        mask=lab.ok&~lab.near_news(n)&(lab.signals[name]!=0)
        best=np.where(mask,lab.volume,-1).argmax(axis=0)
        for step,delay in product(sorted(set([n//15+1,16])),[1,2]):
            free=0;book=[]
            for i in np.flatnonzero(mask.any(axis=0)):
                if i<free:continue
                j=best[i];d=int(lab.signals[name][j,i])
                r=lab.trade(i,j,d,n,tp,delay)
                k=(i+1)*15+delay
                o,h,l,c,q=lab.markets[j][0][:,k:k+r[3]]
                swing=100*(h.max()/l.min()-1)
                book.append([i,j,r[10],swing,r[9]])
                if step==16 and delay==1 and name=='head_shoulders_flat':
                    records.append([str(pd.Timestamp(E[i]+18060,unit='s')),lab.SYMS[j],d,r[3],r[4],r[5],r[6],r[10],swing])
                free=i+step
            for early in [True,False]:
                part=[(net,swing,fee) for i,j,net,swing,fee in book if (E[i]<lab.CUT)==early]
                if not part:continue
                net,swing,fee=np.array(part).T
                row=[name,n,tp,step*15,delay,'fit' if early else 'test',len(net),100*(net>0).mean(),net.sum(),(net-fee).sum(),net.sum()-net.max()]
                for v in [2,3,4,5]:row.extend([(swing<v).sum(),net[swing<v].sum()])
                rows.append(row)
    pd.DataFrame(records,columns='Tashkent symbol side duration entry exit reason net_bp range_pct'.split()).to_csv(ROOT/'lab_hs.csv',index=False,float_format='%.10g')
    f=pd.DataFrame(rows,columns='signal minutes tp spacing delay period n win_pct net_bp double_bp minus_best_bp n2 bp2 n3 bp3 n4 bp4 n5 bp5'.split())
    f.to_csv(ROOT/'lab_audit.csv',index=False,float_format='%.5f')
    print(f[f.signal=='head_shoulders_flat'].round(2).to_string(index=False))
    print(f[(f.delay==1)&(f.spacing==240)&(f.net_bp>0)].round(2).to_string(index=False))
def news_trades():
    bars=lab.markets[0][0]
    rows=[]
    for t,k in calendar:
        i=(t-T[0])//60
        for lag_m in [1,5,15]:
            d=np.sign(bars[3,i+lag_m-1]-bars[0,i])
            # wait one extra minute to enter, exit at the end of the first hour
            p=bars[0,i+lag_m+1];out=bars[3,i+59]
            fees=6*(1+out/p)
            raw=d*(out/p-1)*10000
            rows.append([str(pd.Timestamp(t,unit='s')),k,lag_m,d,raw-fees if d else 0,-raw-fees if d else 0])
    f=pd.DataFrame(rows,columns='UTC event lag direction follow_bp fade_bp'.split())
    f.to_csv(ROOT/'lab_news_trades.csv',index=False,float_format='%.5f')
    print(f.groupby('lag').sum(numeric_only=True))
if __name__=='__main__':
    lab.load_markets()
    audit()
    news_trades()
    independent()
