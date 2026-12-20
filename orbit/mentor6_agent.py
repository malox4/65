"""Paper-only mentor evidence gate, isolated from original judge and agents.
Learns only from completed non-overlapping shadow trades per exact profile.
"""
from collections import defaultdict
import heapq
import pandas as pd
class MentorEvidence:
    def __init__(self):
        self.book=defaultdict(lambda:[0,0,0.]);self.pending=[];self.busy={};self.seq=0
    @staticmethod
    def key(r):return (r.coin,int(r.tf),r.strategy,int(r.side),r.mix)
    def advance(self,t):
        while self.pending and self.pending[0][0]<=t:
            _,_,k,pnl=heapq.heappop(self.pending)
            a=self.book[k];a[0]+=1;a[1]+=int(pnl>0);a[2]+=pnl
    def observe(self,r):
        k=self.key(r)
        if r.t<self.busy.get(k,r.t):return
        # A censored position cannot be replaced before it has exited.
        self.busy[k]=r.end if pd.notna(r.end) else pd.Timestamp.max.tz_localize('UTC')
        if pd.notna(r.end) and pd.notna(r.net):
            self.seq+=1;heapq.heappush(self.pending,(r.end,self.seq,k,float(r.net)))
    def assess(self,r):
        n,w,p=self.book[self.key(r)]
        # A prior positive fit+validation profile is already required upstream.
        eligible=n>=10 and p>0
        return dict(n=n,wins=w,pnl=p,estimate=p/(n+20),action='PAPER_REVIEW' if eligible else 'WAIT')
def replay(events,dec_start):
    learner=MentorEvidence();chosen=[];audit=[]
    for t,g in events.sort_values(['t','quality'],ascending=[True,False]).groupby('t',sort=True):
        learner.advance(t)
        for r in g.itertuples(index=False):
            z=learner.assess(r)
            if t>=dec_start:
                audit.append(dict(t=t,coin=r.coin,tf=r.tf,strategy=r.strategy,side=r.side,**z))
                if z['action']=='PAPER_REVIEW':
                    q=r._asdict();q['quality']=min(r.quality,z['estimate']);chosen.append(q)
        for r in g.itertuples(index=False):learner.observe(r)
    return pd.DataFrame(chosen,columns=events.columns),pd.DataFrame(audit),learner

def prior_evidence(coin,tf,strategy,side,mode='mix',asof='2026-12-01T00:00:00Z',path='orbit/mentor6/learned_memory.csv.gz'):
    """Read frozen pre-December evidence; judge may inspect, never an order instruction."""
    if pd.Timestamp(asof)!=pd.Timestamp('2026-12-01T00:00:00Z'):
        raise ValueError('This frozen snapshot is only valid at Dec 1, 2026 UTC')
    x=pd.read_csv(path)
    q=x[(x.coin==coin)&(x.tf==tf)&(x.rule==strategy)&(x.side==side)&(x['mode']==mode)]
    if len(q)!=1:return {'action':'WAIT','reason':'unknown exact profile'}
    r=q.iloc[0]
    return {'action':'PAPER_REVIEW' if bool(r.eligible) else 'WAIT','reason':r.reason,
            'fit_n':int(r.fit_n),'fit_pnl':float(r.fit_pnl),'val_n':int(r.val_n),
            'val_pnl':float(r.val_pnl),'nov_n':int(r.nov_n),'nov_pnl':float(r.nov_pnl)}
