"""Retrospective review: never called by pre-entry learner."""
import json
import pandas as pd
from pathlib import Path
def review(shadows,decisions):
    out=[]
    choices=decisions[decisions.decision=='ENTER'].set_index(['t','coin'])
    for (t,coin),q in shadows.groupby(['t','coin']):
        closed=q[q.status!='OPEN']; original=q[q.variant=='original']
        if len(original):o=original.iloc[0]
        else:continue
        sel=choices.loc[(t,coin)] if (t,coin) in choices.index else None
        if o.status=='OPEN' or o.net>=0:continue
        opposite=closed[closed.direction!=o.direction];same=closed[(closed.direction==o.direction)&(closed.variant!='original')]
        best=closed.sort_values('net_R',ascending=False).iloc[0]
        # Compare only counterfactual modeled outcomes; some alternatives remain OPEN.
        out.append(dict(t=t,coin=coin,group=o.group,origin=o.direction,original_net=o.net,
            initial_stop=o.stop,target=o.target,mfe_R=o.mfe_R,mae_R=o.mae_R,exit_reason=o.exit_reason,postmortem=o.postmortem,
            flow=o.flow,h1=o.h1,h4=o.h4,d1=o.d1,momentum=o.momentum,
            selected='WAIT' if sel is None else ('LONG' if sel.direction==1 else 'SHORT'),
            selected_net=None if sel is None or sel.status=='OPEN' else float(sel.net),
            opposite_profitable=bool((opposite.net>0).any()),same_direction_adjustment_profitable=bool((same.net>0).any()),
            best_hindsight_direction=int(best.direction),best_hindsight_variant=best.variant,best_hindsight_net=float(best.net),
            alternatives_open=int((q.status=='OPEN').sum()),latest_closed_label_at=closed.end.max()))
    return pd.DataFrame(out)
if __name__=='__main__':
    a=pd.read_csv('orbit/learner65_shadows.csv');b=pd.read_csv('orbit/learner65_decisions.csv')
    r=review(a,b);r.to_csv('orbit/learner65_loss_review.csv',index=False)
    print('baseline losses',len(r));print(r.groupby('postmortem').size());print(r.groupby('exit_reason').size())
    print('opposite profitable',r.opposite_profitable.sum(),'same direction alternative profitable',r.same_direction_adjustment_profitable.sum(),'wait',sum(r.selected=='WAIT'))
    print(r.groupby('group').agg(n=('coin','size'),opp=('opposite_profitable','sum'),same=('same_direction_adjustment_profitable','sum')))
