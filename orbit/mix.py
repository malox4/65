"""Fixed-rule M15 confluence experiment. No order API."""
import csv
import itertools
import json
import math
from pathlib import Path

import numpy as np
from .mix_features import DATA, read, WARM
from .compare import stamp

HOLD=32
COST=.001


def streams(name):
    data=np.asarray(read(name))
    t,o,h,l,c,v=data.T
    with np.load(DATA/f'{name}.npz') as archive:
        rules=dict(archive)
    atr=rules.pop('atr')
    h4=rules.pop('h4')
    pine=sorted(DATA.glob(name+'_*.json'))
    if len(pine)!=23:
        raise ValueError('Expected 23 PineTS channels')
    for file in pine:
        rules[file.stem[len(name)+1:]]=np.array(json.loads(file.read_text()),dtype=np.int8)
    # Four original close-only BUY conditions from engine.signal.
    windows=np.lib.stride_tricks.sliding_window_view(c,17)[:,:16]
    delta=c[16:]-windows.mean(axis=1)
    sd=windows.std(axis=1)
    for key,mask in zip(('momentum','revert','breakout','volatility'),
                        (delta>sd*.45,delta < -sd,c[16:]>windows.max(axis=1),
                         c[16:]-c[15:-1]>sd)):
        rules['orbit_'+key]=np.r_[np.zeros(16,dtype=np.int8),mask.astype(np.int8)]
    if any(len(x)!=len(c) or not np.isin(x,[-1,0,1]).all() for x in rules.values()):
        raise ValueError('Signal shape or direction')
    hours=(t//3600000)%24
    gates={'H4':h4,'London':(hours>=7)&(hours<16),'NY':(hours>=13)&(hours<22),
           'Tokyo':hours<9,'Sydney':(hours>=21)|(hours<6)}
    return data,atr,rules,gates


def confluence(a,b):
    # A fresh event must agree with the most recent other event on bars i-2..i.
    def recent(x):
        shifted=np.r_[0,x[:-1]]
        return np.where(x,x,np.where(shifted,shifted,np.r_[0,0,x[:-2]]))
    return np.where(recent(a)==recent(b),np.where(a,a,b),0)


def outcomes(data,atr):
    _,o,h,l,c,_=data.T
    result={}
    for d in (-1,1):
        enter=np.roll(o,-1)
        risk=np.maximum(.005*enter,1.5*atr)
        gross=np.zeros(len(o))
        end=np.zeros(len(o),dtype=int)
        ids=np.arange(len(o))
        for j in range(1,HOLD+1):
            live=(end==0)&(ids+j<len(o))
            adverse=d*(np.roll(l if d==1 else h,-j)-enter)
            favorable=d*(np.roll(h if d==1 else l,-j)-enter)
            stop=live&(adverse<=-risk)
            tp=live&~stop&(favorable>=2*risk)
            gross[stop]=np.minimum(-1,d*(np.roll(o,-j)[stop]-enter[stop])/risk[stop])
            gross[tp]=2
            end[stop|tp]=ids[stop|tp]+j
            if j==HOLD:
                expired=live&~stop&~tp
                gross[expired]=d*(np.roll(c,-j)[expired]-enter[expired])/risk[expired]
                end[expired]=ids[expired]+j
        result[d]=(end,gross,COST*enter/risk)
    return result


def test(signal,prices):
    free=WARM
    trades=[]
    for i in np.flatnonzero(signal):
        if i<free or i+HOLD>=len(signal):
            continue
        d=int(signal[i])
        end,gross,cost=prices[d]
        trades.append((int(i),d,int(end[i]),float(gross[i]),float(cost[i])))
        free=end[i]
    return trades


def stats(trades):
    values=np.array([x[3]-x[4] for x in trades])
    equity=np.r_[0,values.cumsum()]
    return (len(values),int((values>0).sum()),round(float(equity[-1]),5),
            round(float((np.maximum.accumulate(equity)-equity).max()),5),
            round(sum(x[3]-2*x[4] for x in trades),5))


def variants(rules,gates):
    for key,x in sorted(rules.items()):
        yield key,x
    for a,b in itertools.combinations(sorted(rules),2):
        if (a.startswith('orbit_') and b.startswith('orbit_')) or (a.startswith('mix_map') and b.startswith('mix_map')):
            continue
        x=confluence(rules[a],rules[b])
        yield a+' + '+b,x
        for gate,g in gates.items():
            yield a+' + '+b+' / '+gate,np.where((x==g) if gate=='H4' else g,x,0)


def evaluate(name,only=None):
    data,atr,rules,gates=streams(name)
    prices=outcomes(data,atr)
    table={}
    for key,x in variants(rules,gates):
        if only is not None and key not in only:
            continue
        table[key]=stats(test(x,prices))
    return table


def main():
    train=[evaluate(s+'1') for s in ['BTC','ETH']]
    candidates=[k for k in train[0] if ' + ' in k]
    eligible=[k for k in candidates if min(t[k][0] for t in train)>=40]
    def score(k):
        return min(t[k][2]/math.sqrt(t[k][0]) for t in train)
    best=max(eligible,key=score)
    good=[k for k in eligible if score(k)>0]
    singles=[k for k in train[0] if ' + ' not in k]
    selection=set(singles+good+[best])
    print('streams / mixes / eligible / both positive',len(singles),len(candidates),len(eligible),len(good))
    print('locked',best,flush=True)
    for k in sorted(eligible,key=score,reverse=True)[:5]:
        print(k,train[0][k],train[1][k],flush=True)
    with open('orbit/mix_results.csv','w',newline='',encoding='utf8') as file:
        writer=csv.writer(file)
        writer.writerow(['set','start_utc','last_bar_utc','variant','n','wins','net_R','DD_R','double_cost_R'])
        forward=[]
        for i in [1,0,2,3]:
            if i==3:
                selection={k for k in good if all(t[k][2]>0 for t in forward)}
            for j,s in enumerate(['BTC','ETH']):
                name=s+str(i)
                report=train[j] if i==1 else evaluate(name,selection)
                if i==0:
                    forward.append(report)
                bars=read(name)
                dates=[stamp(bars[WARM][0]),stamp(bars[-1][0])]
                print(name,dates,report.get(best),report.get('Signal Mix PRO'),flush=True)
                for key,metrics in report.items():
                    writer.writerow([name,*dates,key,*metrics])


    with open('orbit/mix_results.csv',encoding='utf8') as src, open('orbit/mix_shortlist.csv','w',encoding='utf8',newline='') as target:
        writer=csv.writer(target,lineterminator='\n')
        for row in csv.reader(src):
            if row[3]=='variant' or row[3] in good or row[3] in singles:
                writer.writerow(row)


if __name__=='__main__':
    main()
