"""As-of advisory adapter. Learner state can be rebuilt from append-only closed
shadow records. Never admits records that ended after the requested timestamp."""
import argparse
import json
import pandas as pd
from types import SimpleNamespace
from orbit.learner65 import Learner,FEATURES

def advise(history,asof,variant,context,symbol,direction):
    if direction not in (-1,1) or not symbol.isalnum():raise ValueError('Invalid candidate')
    t=pd.Timestamp(asof)
    if t.tzinfo is None:raise ValueError('Timezone required')
    if variant not in ('original','atr','structure'):raise ValueError('Unknown variant')
    if set(context)!=set(FEATURES):raise ValueError('Explicit context required')
    if any(not pd.notna(float(context[k])) or abs(float(context[k]))>10 for k in FEATURES):raise ValueError('Invalid context')
    l=Learner(recent_days=45)
    for r in history.itertuples(index=False):
        if pd.Timestamp(r.t)<t and pd.Timestamp(r.end)<=t and r.status!='OPEN':l.register(r)
    l.advance(t)
    from collections import namedtuple
    R=namedtuple('Context',['variant',*FEATURES])
    p=l.predict(R(variant,*[float(context[k]) for k in FEATURES]))
    aligned=sum(float(context[k])>0 for k in ('h1','h4','d1'))
    confirmed=(float(context['flow'])>=.25 and aligned>=2) if not context['trigger_match'] else (float(context['flow'])>=.25 or aligned>=2)
    eligible=p['effective_n']>=20 and p['score']>.05 and p['win']>=.45 and confirmed
    return {'symbol':symbol.upper(),'direction':direction,'asof':t.isoformat(),'variant':variant,'forecast':p,'directional_confirmation':confirmed,'recommendation':'PAPER_RESEARCH_ONLY' if eligible else 'WAIT',
            'note':'Heuristic context score from prior closed model outcomes; not a calibrated probability or return guarantee.'}
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('asof');a.add_argument('variant');a.add_argument('symbol');a.add_argument('direction',type=int);a.add_argument('context_json');a.add_argument('--history',default='orbit/learner65_shadows.csv');x=a.parse_args()
    print(json.dumps(advise(pd.read_csv(x.history),x.asof,x.variant,json.loads(x.context_json),x.symbol,x.direction),indent=2))
