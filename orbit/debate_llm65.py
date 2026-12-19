"""Optional two-round model debate, with deterministic risk gate.

A caller supplies a model transport: call(payload)->dict. No API key or
provider dependency here. Unavailable/invalid model results never modify a plan.
This module has not been exercised with real language models in the backtest.
"""
from dataclasses import asdict
from orbit.council65 import ROLES

ACTIONS=('HOLD','EXTEND_TP','TIGHTEN_SL','DEFEND')

def debate(call, original, proposed, report, expanded=False):
    """10 first opinions, 10 rebuttals, then independent chair.
    Models cannot specify executable levels or invent verified data.
    The chair may veto but cannot bypass the deterministic risk gate.
    """
    if expanded:
        from orbit.entry_council65 import ALL_ROLES,PERSONAS
        roles=ALL_ROLES
    else:
        roles=ROLES;PERSONAS={}
    evidence={k:report[k] for k in ('mark','profit_r','risk_veto','old','new','votes','action','reason')}
    def opinion(role,round_no,previous=None):
        own=next((v for v in report['votes'] if v['role']==role),{'role':role,'argument':PERSONAS.get(role),'vote':0})
        result=call(dict(task='paper position debate',role=role,persona=PERSONAS.get(role),round=round_no,
            instructions='Use only supplied evidence. Distinguish unavailable data. Return action and argument strings; no inventing news or prices.',
            evidence=evidence,own_evidence=own,other_opinions=previous,
            allowed_actions=ACTIONS))
        if not isinstance(result,dict) or result.get('action') not in ACTIONS or not isinstance(result.get('argument'),str) or not result['argument'].strip():
            raise ValueError('Invalid model opinion')
        return dict(role=role,action=result['action'],argument=result['argument'][:1500])
    try:
        first=[opinion(role,1) for role in roles]
        second=[opinion(role,2,[x for x in first if x['role']!=role]) for role in roles]
        chair=call(dict(task='independent paper-trade chair',instructions='Choose an action from allowed_actions using supplied evidence and both debate rounds. Explain why, including dissent. No new levels.',
                        evidence=evidence,first=first,second=second,allowed_actions=ACTIONS))
        if not isinstance(chair,dict) or chair.get('action') not in ACTIONS or not isinstance(chair.get('argument'),str):raise ValueError('Invalid chair verdict')
        veto=report['action']=='EXTEND_TP' and any(x['role'] in ('RISK','RISK_MANAGER') and x['action']=='HOLD' for x in second)
        accept=chair['action']==report['action'] and chair['action']!='HOLD' and not veto
        chosen=proposed if accept else original
        return chosen,dict(model_status='complete',first=first,second=second,chair=chair,
            gate='accepted' if accept else 'hold; chair did not confirm risk-checked proposal',applied=asdict(chosen))
    except Exception as exc:
        return original,dict(model_status='unavailable',gate='hold; retain existing stops and targets',error=type(exc).__name__,applied=asdict(original))
