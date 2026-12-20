"""Hierarchical PAPER-only governance: trader council -> learning assistant -> judge ->
treasury brain + independent accountability. Never submits a real order."""
import math,json
from orbit.signal_fusion65 import stamp

def schema(db):
    db.execute("""CREATE TABLE IF NOT EXISTS governance_feedback(
        ticket TEXT NOT NULL, role TEXT NOT NULL, decision_at TEXT NOT NULL, closed_at TEXT NOT NULL,
        action TEXT NOT NULL, positive INTEGER NOT NULL, net_R REAL NOT NULL,
        PRIMARY KEY(ticket,role))""")
    db.commit()

def trust(db,asof):
    schema(db);now=stamp(asof)
    rows=db.execute('SELECT role,decision_at,closed_at,action,positive,net_R FROM governance_feedback').fetchall()
    stats={}
    for role,t,end,action,positive,r in rows:
        if not stamp(t)<stamp(end)<=now:continue
        a=stats.setdefault(role,dict(n=0,correct=0,approved=0,positive_approved=0,sum_approved_R=0.))
        if action not in ('APPROVE','REJECT'):continue
        a['n']+=1;a['correct']+=int((action=='APPROVE')==bool(positive))
        if action=='APPROVE':
            a['approved']+=1;a['positive_approved']+=positive;a['sum_approved_R']+=r
    for a in stats.values():
        a['correct_shrunk']=(a['correct']+2)/(a['n']+4)
        a['approval_win_shrunk']=(a['positive_approved']+2)/(a['approved']+4)
        a['influence']=.5 if a['n']>=15 and a['correct_shrunk']<.45 else 1.
        a['audit']='RETRAIN_MORE_EVIDENCE' if a['influence']<1 else 'NORMAL'
    return stats

def tier(stats,learner,capacity):
    """Nominal paper exposure, not margin. No fabricated confidence percentage."""
    if not math.isfinite(capacity) or capacity<10:return 0
    f=learner.get('forecast',{})
    if learner.get('recommendation')!='PAPER_RESEARCH_ONLY' or f.get('effective_n',0)<20 or f.get('score',0)<=.05:return 0
    # Evidence and empirical track record (shrunk rates); not a calibrated chance of success.
    judge=stats.get('JUDGE',{});brain=stats.get('SUPERBRAIN',{})
    n=min(judge.get('approved',0),brain.get('approved',0))
    rate=min(judge.get('approval_win_shrunk',.5),brain.get('approval_win_shrunk',.5))
    r=min(judge.get('sum_approved_R',0.),brain.get('sum_approved_R',0.))
    dollar=10
    if n>=15 and rate>=.55 and r>0:dollar=20
    if n>=30 and rate>=.6 and r>0 and f.get('score',0)>=.15:dollar=30
    if any(x.get('influence',1)<1 for x in (judge,brain)):dollar=10
    return max((x for x in (0,10,20,30) if x<=min(dollar,capacity)),default=0)

def governance(db,report,call):
    """Council's judge cannot spend; separate treasury model pass, then numeric cap."""
    snap=report['council']; debate=report.get('debate',{})
    advice=snap['evidence'].get('learning_advice',{});stats=trust(db,report['asof'])
    out={'state':'WAIT','allocation':0,'unit':'USD_PAPER_NOTIONAL','learning_assistant':advice,'trust':stats,
         'judgment':debate.get('chair'), 'auditor':[], 'treasury':None}
    if snap['gate']!='RESEARCH_PASS' or debate.get('status')!='PAPER_REVIEW_PASS':
        out['auditor'].append('Hard risk gate or judge declined');return out
    second=debate.get('second',[])
    yes=[x for x in second if x['action']=='APPROVE'];no=[x for x in second if x['action']=='REJECT']
    from orbit.entry_council65 import ALL_ROLES
    from orbit.mentor_council65 import MENTOR_ROLES
    mentor_enabled='mentor_evidence' in snap['evidence']
    expected=set(ALL_ROLES+MENTOR_ROLES if mentor_enabled else ALL_ROLES)
    if len(second)!=len(expected) or {x['role'] for x in second}!=expected or debate.get('risk_veto') or (mentor_enabled and not debate.get('mentor_pass')):
        out['auditor'].append('Incomplete council or risk veto');return out
    def weight(v):return stats.get(v['role'],{}).get('influence',1.)
    if sum(weight(v) for v in yes if v['role'] in ALL_ROLES)<=sum(weight(v) for v in no if v['role'] in ALL_ROLES):
        out['auditor'].append('History-weighted support insufficient');return out
    # The judge selects the winning argument, treasury/auditor verify the choice.
    winner=next((v for v in yes if v['role']==out['judgment'].get('winner_role')),None)
    if winner is None:
        out['auditor'].append('Judge did not identify a valid supporting argument');return out
    out['winning_argument']=winner
    sizing=report['risk']
    minimum=float(sizing.get('min_margin',0))
    if minimum:
        leverage=float(sizing['leverage_hint'])
        capacity=float(sizing['notional'])
        confidence_tier=tier(stats,advice,30)
        margins=(minimum, max(minimum,30.)) if confidence_tier>=30 else (minimum,)
        budget=max((m*leverage for m in margins if m*leverage<=capacity+1e-8),default=0) if confidence_tier else 0
        out['margin_allocation']=budget/leverage
        out['leverage']=leverage
    else:
        budget=tier(stats,advice,float(sizing['notional']))
    if not budget:
        out['auditor'].append('Learning evidence or paper treasury capacity insufficient');return out
    if call is None:
        out['auditor'].append('Independent brain review not run');return out
    ev={'plan':snap['evidence']['plan'],'risk':report['risk'],'judge':out['judgment'],'winner':winner,'assistant':advice,
        'opposition':no,'trust':stats,'max_paper_notional':budget}
    try:
        ans=call(dict(task='Independent Superbrain treasury review; paper only',role='SUPERBRAIN',
          allowed_actions=['APPROVE','REJECT','ABSTAIN'],evidence=ev,
          instructions='Challenge judge and winner using opposing views; demand concrete evidence. No orders, no promise of profit and no invented probability. Approve only fixed paper plan within cap.'))
        if ans.get('action') not in ('APPROVE','REJECT','ABSTAIN') or not str(ans.get('argument','')).strip() or not str(ans.get('counterargument','')).strip() or not ans.get('evidence_ids') or not set(ans['evidence_ids']).issubset(ev):
            raise ValueError('Unsupported treasury decision')
        out['treasury']=ans
        if ans['action']=='APPROVE':out.update(state='PAPER_APPROVED',allocation=budget)
        else:out['auditor'].append('Superbrain denied or requested more evidence')
    except Exception as e:out['auditor'].append('Treasury review failed: '+type(e).__name__)
    return out

def record_feedback(db,k,report,post,closed_at):
    """Score only observed, closed paper positions; duplicate closes cannot double-count.
    No penalty for abstention; one loss is not evidence that a probabilistic promise was broken."""
    g=report.get('governance')
    if not g or g.get('state')!='PAPER_APPROVED':return
    if not stamp(report['asof'])<stamp(closed_at):raise ValueError('Nonpositive trade duration')
    net_R=float(post['net_R']);positive=int(post['net_pct']>0)
    if not math.isfinite(net_R):raise ValueError('Nonfinite outcome')
    opinions={v['role']:v['action'] for v in report['debate']['second']}
    opinions['JUDGE']=g['judgment']['action'];opinions['SUPERBRAIN']=g['treasury']['action']
    opinions['LEARNING_ASSISTANT']='APPROVE' if g['learning_assistant'].get('recommendation')=='PAPER_RESEARCH_ONLY' else 'ABSTAIN'
    schema(db)
    with db:
        for role,action in opinions.items():
            db.execute('INSERT OR IGNORE INTO governance_feedback VALUES (?,?,?,?,?,?,?)',(k,role,report['asof'],closed_at,action,positive,net_R))

