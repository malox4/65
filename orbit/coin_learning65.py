"""Chronological coin/direction eligibility and realized-loss suspension.
The shadow history is non-overlapping per symbol/direction and observed only at exit.
Rules are predeclared research assumptions, not calibrated future probabilities.
"""
from collections import defaultdict,deque
from dataclasses import dataclass
import numpy as np
import pandas as pd

@dataclass(frozen=True)
class CoinPolicy:
    min_closed:int=12
    window:int=40
    min_score:float=.05
    cooldown_hours:int=48
    min_new_shadow:int=4

class CoinMemory:
    def __init__(self,p=CoinPolicy()):
        self.p=p;self.shadow=defaultdict(lambda:deque(maxlen=p.window));self.actual=defaultdict(lambda:deque(maxlen=6))
        self.total=defaultdict(int);self.suspended={};self.pending=set()
    def begin(self,key):
        if key in self.pending:return False
        self.pending.add(key);return True
    def close_shadow(self,key,r,t):
        self.pending.discard(key);self.shadow[key].append((t,float(r)));self.total[key]+=1
    def close_actual(self,key,r,t):
        a=self.actual[key];a.append((t,float(r)))
        # Pause after 2 consecutive losing executions, not after a profitable exit.
        if len(a)>=2 and all(x[1]<0 for x in list(a)[-2:]):
            self.suspended[key]=(t+pd.Timedelta(hours=self.p.cooldown_hours),self.total[key])
    def assess(self,key,now):
        a=np.asarray([r for t,r in self.shadow[key] if t<=now],float)
        n=len(a);mu=float(a.mean()) if n else 0.;sd=float(a.std(ddof=1)) if n>1 else 0.
        score=mu*n/(n+10)-.5*sd/max(1,np.sqrt(n))
        last=self.suspended.get(key)
        if last and (now<last[0] or self.total[key]-last[1]<self.p.min_new_shadow):
            status='COIN_PAUSE'
        elif n<self.p.min_closed:status='COIN_COLD'
        elif score<=self.p.min_score:status='COIN_WEAK'
        else:status='PASS'
        return dict(status=status,n=n,mean_R=mu,score=float(score),shadow_count=self.total[key],actual_n=len(self.actual[key]),
                    actual_R=float(sum(x[1] for x in self.actual[key])))
