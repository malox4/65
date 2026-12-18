"""Intraday research, no brokerage. Adaptations inspired by pandich93/pandich-lab."""
from .lab_market import *
import glob
def sweep(h,l,c,a):
    hh=roll(h,11,'max'); ll=roll(l,11,'min')
    for side in (1,-1):
        H,L,C=(h,l,c) if side==1 else (-l,-h,-c)
        hi=hh if side==1 else -ll
        lo=ll if side==1 else -hh
        high=low=np.nan;setup=None
        for i in range(20,len(c)):
            if H[i-5]==hi[i] and H[i-5]>max(H[i-4:i+1]):high=H[i-5]
            if L[i-5]==lo[i] and L[i-5]<min(L[i-4:i+1]):low=L[i-5]
            if setup is not None:
                j,bos=setup
                if i-j>60 or C[i]<L[j]:setup=None
                else:
                    if gap is None and i>=j+2 and L[i]-H[i-2]>=.3*a[i]:gap=(L[i],H[i-2])
                    if C[i]>bos:
                        top,bottom=gap if gap and gap[1]<=H[j]+.5*a[i] else (H[j],L[j])
                        if top<C[i]:yield i,side,side*top,side*(bottom-.1*a[i])
                        setup=None
            if L[i]<low<C[i]<high:setup=(i,high);low=np.nan;gap=None
def run(s):
    z=np.load(DIR/f'perp_{s}.npz');o,h,l,c,q=z['bars'];ft=z['ft'];rate=z['rate']
    idx=pd.date_range('2026-08-01',periods=len(o),freq='min')
    signals=np.load(DIR/f'lab_{s}.npz')
    files=glob.glob(f'oi/{s}USDT-*.zip')
    if s in ("BTC","ETH","SOL"):assert len(files)==122
    if files:
        f=pd.concat([pd.read_csv(p) for p in files]).drop_duplicates('create_time').set_index('create_time')
        f.index=pd.to_datetime(f.index)
        assert len(f)==35136 and f.index.is_unique
        f=f.sort_index().reindex(idx).shift(4)
    result=[]
    for n in [5,15]:
        pack=lambda x:x.reshape(-1,n)
        H=pack(h).max(1);L=pack(l).min(1);C=c[n-1::n];Q=pack(q).sum(1)
        prev=lag(C);prev[0]=C[0]
        tr=np.maximum(H,prev)-np.minimum(L,prev)
        tr[13]=np.mean(tr[:14])
        A=np.r_[[np.nan]*13,pd.Series(tr[13:]).ewm(alpha=1/14,adjust=False).mean().values]
        fast=ema(C,20);slow=ema(C,50)
        d=np.sign(fast-slow)
        safe=(abs(C/lag(C,60//n)-1)<.03)&(abs(C/lag(C,15//n)-1)<.015)&(abs(C/lag(C,1440//n)-1)<.10)&(roll(H,60//n,'max')/roll(L,60//n,'min')<1.04)&(Q<5*lag(roll(Q,20)))&(Q>=50000)&(roll(Q,1440//n,'sum')>=1e7)
        time=np.arange(n,len(o)+1,n)
        for t,_ in calendar:
            m=(t-T[0])//60
            safe&=~((time>=m-91)&(time<m+60))
        rules={'EMA':np.where(d!=lag(d),d,0)}
        if files:
            oi=f.sum_open_interest.values[n-1::n];flow=f.sum_taker_long_short_vol_ratio.values[n-1::n]
            oi=np.where(oi>0,oi,np.nan)
            ch=oi/lag(oi,15//n)-1
            ret=C/lag(C,15//n)-1
            impulse=np.where((abs(ret)>.003)&(ch<-.002),np.sign(ret),0)
            rules["exhaustion"]=np.where((impulse*d<0)&(abs(ch)<.02),-impulse,0)
            rules["deep_fade"]=np.where((abs(ret)>.005)&(ch<-.003),-impulse,0)
            rules.update(unwind=impulse,fade=-impulse,build=np.where((abs(ret)>.003)&(ch>.002),np.sign(ret),0),
                rejection=np.where(((ret<-.003)&(flow>1.1))|((ret>.003)&(flow<.9)),-impulse,0),
                pullback=np.where((ch>0)&(((d==1)&(L<fast)&(C>fast)&(flow>1.1))|((d==-1)&(H>fast)&(C<fast)&(flow<.9))),d,0))
        for rule in [*rules,'Sweep']:
            if rule=='Sweep':events=sorted(sweep(H,L,C,A))
            else:
                x=rules[rule]
                events=((i,int(x[i]),None,None) for i in np.flatnonzero(safe&(x!=0)))
            free=0
            for i,side,p,stop in events:
                t=time[i]
                if t<6*1440 or t<free or not safe[i] or t+62>=len(c) or (t+300)%1440>=1379:continue
                start=t+1
                if p is not None:
                    end=min(t+60*n,t+1379-(t+300)%1440,len(c)-62)
                    touch=np.flatnonzero(l[start:end]<=p if side==1 else h[start:end]>=p)
                    free=end
                    if not len(touch):continue
                    start+=touch[0]
                    if not safe[start//n-1] or (o[start]-stop)*side<=0:continue
                else:
                    p=o[start];stop=C[i]-side*1.5*A[i]
                risk=(p-stop)*side
                if risk<=0 or q[start-1]==0:continue
                target=p+side*2*risk
                free=start+60
                j=start//15-1
                vote=sum(signals[k][j]==side for k in ['tape','order_block','ob_inside','ultra','choch','trend_pullback','vwap_reclaim','matic','DR','liq_ob'])
                done=False
                for k in range(start,start+60):
                    if not done:
                        if (l[k]<=stop if side>0 else h[k]>=stop):out=min(o[k],stop) if side>0 else max(o[k],stop);done=True
                        elif (k!=start or rule!='Sweep') and (h[k]>=target if side>0 else l[k]<=target):out=target;done=True
                        else:out=c[k]
                        carry=-side*rate[np.searchsorted(ft,start,'right'):np.searchsorted(ft,k,'right')].sum()
                        last=k
                    if k-start in [14,59]:
                        net=10000*(side*(out/p-1)+carry)-6*(1+out/p)
                        result.append((s,rule,n,k-start+1,idx[start]+pd.Timedelta(hours=5),side,vote,net,100*(h[start:last+1].max()/l[start:last+1].min()-1)))
                    if done and k-start>=14:
                        if k-start<59:result.append((*result[-1][:3],60,*result[-1][4:]))
                        break
    if files:assert any(r[1]=="unwind" for r in result)
    return result
if __name__=='__main__':
    with ProcessPoolExecutor(6) as pool:
        rows=sum(pool.map(run,PAIRS.dropna().index),[])
    data=pd.DataFrame(rows,columns='symbol rule tf limit entry side votes net_bp span'.split())
    data.to_csv(DIR/'flow.csv',index=False)
    report=[]
    for votes in [0,1,2]:
        for key,g in data[data.votes>=votes].groupby(['rule','tf','limit']):
            row=[*key,votes]
            for fit in [True,False]:
                f=g[(g.entry.dt.month<10)==fit]
                calm=f[f.span<3]
                row.extend([len(f),100*(f.net_bp>0).mean(),f.net_bp.mean(),len(calm),calm.net_bp.mean(),f.symbol.nunique()])
            report.append(row)
    df=pd.DataFrame(report,columns=['rule','tf','limit','min_votes']+[a+b for a in ['fit_','test_'] for b in ['n','win','avg_bp','calm_n','calm_bp','coins']])
    df.to_csv(ROOT/'flow_summary.csv',index=False,float_format='%.5f')
    print(df[df.test_n>=100].nlargest(6,'test_avg_bp').round(3).to_string(index=False))
