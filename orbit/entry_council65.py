"""Pre-entry combined council: original workflow functions + ten custom views.
All output is research/paper candidate, never a live order.
"""
import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
import numpy as np
import pandas as pd
from orbit.council65 import Position, ROLES, features, record, trend, track
from orbit.time_machine65 import H,load_bars,replay

VIDEO_ROLES={
 'SCANNER':'Assess chart structure, support/resistance, candidate invalidation and technical research_panel; reject unsupported entry triggers.',
 'NEWS_MONITOR':'Assess timestamped news and catalyst; abstain if missing.',
 'ENTRY_TIMER':'Assess proposed entry and price freshness, not a mandatory holding duration.',
 'EXIT_PLANNER':'Assess TP/SL placement, invalidation, and payoff.',
 'TIME_MACHINE':'Interpret historical simulations, distinguish modeled outcomes from forecasts.',
 'BUDGET_MANAGER':'Assess explicit notional and risk limits; abstain if unknown.',
 'RISK_MANAGER':'Challenge downside, fees, funding and liquidation risk. May veto.',
 'ORDER_REVIEW':'Check the proposed paper ticket; never submit orders.',
 'PRICE_ALERTS':'Assess price trigger and monitoring readiness.',
 'FUNDAMENTAL_ANALYST':'Assess available crypto fundamentals; abstain if missing.',
 'DISCLOSURES_TRACKER':'Assess relevant verified disclosures; abstain when unavailable or irrelevant.'}
PERSONAS={
'H1':'Hourly momentum and structure','H4':'Four-hour trend regime','D1':'Daily regime',
'LONG':'Make strongest evidence-based bullish case; challenge bear case in research_panel when present','SHORT':'Make strongest evidence-based bearish case; challenge bull case in research_panel when present',
'SCALPER':'Minute execution/liquidity; abstain without minute data','SKEPTIC':'Find holes and counterexamples',
'RISK':'Challenge risk and protect capital; may veto','STRUCTURE':'Support/resistance and invalidation',
'NEWS_FLOW':'News and whale flows; abstain without verified inputs',**VIDEO_ROLES}
ALL_ROLES=tuple(ROLES)+tuple(VIDEO_ROLES)
ACTIONS=('APPROVE','REJECT','ABSTAIN')

def snapshot(bars,t,p,source_events=(),symbol=None):
    t=pd.Timestamp(t)
    if t.tzinfo is None or t!=t.floor('h'):raise ValueError('Closed-hour decision timestamp required')
    prior=bars.loc[bars.index<t]
    if prior.empty or prior.index[-1]!=t-H or not np.isfinite(prior.iloc[-1]).all():raise ValueError('Stale or missing last candle')
    f=features(prior)
    row=f.loc[t] if t in f.index else None
    frames={}
    for k in ('1h','4h','24h'):
        r=record(row,k)
        frames[k]=None if r is None else {**{a:float(r[a]) for a in ('close','fast','slow','atr','momentum','prior_high','prior_low')},'trend':trend(r)}
    sim=replay(prior,t,p.entry,p.initial_stop,p.initial_target)
    risk=p.risk/p.entry
    reward=abs(p.initial_target-p.entry)/p.entry
    # Historical gate chosen before this run; not a calibrated trading system.
    net_rr=(reward-.0016)/(risk+.0016)
    aligned=sum(r is not None and r['trend']==p.direction for r in frames.values())
    evidence={'plan':asdict(p),'last_closed_price':float(prior.iloc[-1].close),'frames':frames,
              'simulation':sim,'risk':{'net_rr':net_rr,'stop_risk_pct':risk*100,'aligned_frames':aligned,
              'fees_pct':.16},'availability':{'minute':False,'news':False,'fundamentals':False,'whales':False,
              'portfolio_margin':False,'real_fill':False,'live_quote':False}}
    if source_events:
        if not symbol:raise ValueError('Symbol required for source evidence')
        from orbit.signal_fusion65 import fuse
        evidence['source_mix']=fuse(source_events,symbol,t.isoformat(),p.direction)
        for key in ('news','whale'):
            state=evidence['source_mix']['families'][key]['state']
            evidence['availability']['whales' if key=='whale' else key]=state=='AVAILABLE'
    blockers=[]
    if net_rr<1.5:blockers.append('net reward:risk below 1.5')
    if sim['mean_net_pct']<=0:blockers.append('modeled mean net return not positive')
    if aligned<2:blockers.append('fewer than two aligned closed timeframes')
    if evidence.get('source_mix',{}).get('oppose') and any(k in evidence['source_mix']['oppose'] for k in ('news','whale')):
        blockers.append('Opposing dated event evidence: require human paper review')
    # Entry is candidate input, only historical simulation, not guaranteed fill.
    return {'asof':t.isoformat(),'evidence':evidence,'gate':'BLOCK' if blockers else 'RESEARCH_PASS','blockers':blockers}

def model_debate(call,snap,workers=4,history=None):
    """Two independent rounds + chair. Model is a veto, never bypasses gate."""
    if snap['gate']!='RESEARCH_PASS':return {'status':'BLOCK','calls':0,'reason':snap['blockers']}
    ev=snap['evidence'];ids=set(ev)
    from orbit.mentor_council65 import MENTOR_ROLES, PERSONAS as MENTOR_PERSONAS
    panel=ev.get('mentor_evidence')
    if panel is not None and set(panel.get('roles',{}))!=set(MENTOR_ROLES):
        return {'status':'WAIT','reason':'Incomplete mentor evidence'}
    roles=ALL_ROLES+MENTOR_ROLES if panel is not None else ALL_ROLES
    personas={**PERSONAS,**MENTOR_PERSONAS}
    def opinion(role,round_no,others=None):
        own=panel['roles'][role] if role in MENTOR_ROLES else None
        allowed=ACTIONS if own is None or own['action']=='APPROVE' else (('REJECT','ABSTAIN') if own['action']=='REJECT' else ('ABSTAIN',))
        reply=call(dict(task='pre-entry research on a fixed paper candidate',role=role,persona=personas[role],
            round=round_no,allowed_actions=allowed,evidence=ev,other_opinions=others,role_history=(history or {}).get(role,{}),
            **({'own_mentor_evidence':own} if own is not None else {}),
            instructions='Cite evidence IDs. Explicitly challenge strongest opposing opinion in round 2. Do not propose orders. A missing source is an abstention, not a negative fact.'))
        if reply.get('action') not in allowed or not isinstance(reply.get('argument'),str) or not reply['argument'].strip() or not isinstance(reply.get('evidence_ids'),list) or not set(reply['evidence_ids']).issubset(ids):
            raise ValueError('Invalid or unsupported evidence citation')
        if reply['action']!='ABSTAIN' and not reply['evidence_ids']:raise ValueError('Opinion has no evidence')
        if own is not None and reply['action']!='ABSTAIN' and 'mentor_evidence' not in reply['evidence_ids']:raise ValueError('Mentor must cite its own evidence')
        if round_no==2 and not str(reply.get('counterargument','')).strip():raise ValueError('Missing rebuttal')
        return dict(role=role,action=reply['action'],argument=reply['argument'][:1200],evidence_ids=reply['evidence_ids'],counterargument=str(reply.get('counterargument',''))[:600])
    try:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            first=list(pool.map(lambda r:opinion(r,1),roles))
            second=list(pool.map(lambda r:opinion(r,2,[x for x in first if x['role']!=r]),roles))
        judge_options=[v['role'] for v in second if v['action']=='APPROVE']
        chair=call(dict(task='Independent entry judge',allowed_actions=ACTIONS,evidence=ev,first=first,second=second,learning_summary=ev.get('learning_advice'),prior_accountability=history or {},**({'role_choices':['NONE',*judge_options]} if history is not None else {}),
                        instructions='Review learning assistant summary and both sides; identify strongest supporting and opposing arguments, explain uncertainty. No execution, no budget, no new price levels.'))
        if chair.get('action') not in ACTIONS or not isinstance(chair.get('argument'),str) or not isinstance(chair.get('evidence_ids'),list) or not set(chair['evidence_ids']).issubset(ids) or not chair['evidence_ids']:
            raise ValueError('Invalid chair')
        if history is not None and (chair.get('winner_role') not in ['NONE',*judge_options] or (chair['action']=='APPROVE' and chair.get('winner_role')=='NONE')):
            raise ValueError('Judge must identify its winning supporting argument')
        votes=[x for x in second if x['action']=='APPROVE' and x['role'] in ALL_ROLES]
        reject=[x for x in second if x['action']=='REJECT' and x['role'] in ALL_ROLES]
        mentor_votes=[x for x in second if x['role'] in MENTOR_ROLES]
        # Mentor votes cannot rescue a failed original council or inflate the quorum.
        mentor_pass=panel is None or (any(x['action']=='APPROVE' for x in mentor_votes) and not any(x['action']=='REJECT' for x in mentor_votes))
        veto=any(x['role'] in ('RISK','RISK_MANAGER') and x['action']=='REJECT' for x in second)
        # Correlated roles do not establish probabilities. Require both groups and no veto.
        accept=chair['action']=='APPROVE' and len(votes)>=8 and len(votes)>len(reject) and any(x['role'] in ROLES for x in votes) and any(x['role'] in VIDEO_ROLES for x in votes) and not veto and mentor_pass
        return dict(status='PAPER_REVIEW_PASS' if accept else 'WAIT',first=first,second=second,chair=chair,
                    support=len(votes),opposition=len(reject),risk_veto=veto,
                    **({'mentor_pass':mentor_pass,'mentor_votes':mentor_votes} if panel is not None else {}))
    except Exception as exc:
        return {'status':'WAIT','reason':'Model debate incomplete or invalid','error':type(exc).__name__}

def backtest(plans,archive):
    results=[];cache={}
    for r in plans.sort_values('t').itertuples():
        try:
            if r.coin not in cache:
                b=load_bars(archive,r.coin);cache[r.coin]=(b,features(b))
            b,f=cache[r.coin]
            p=Position.open(r.entry,r.stop,r.target)
            s=snapshot(b,r.t,p)
            z=track(b,f,r.t,p,'council')
            results.append(dict(coin=r.coin,t=r.t,group=r.group,gate=s['gate'],why='; '.join(s['blockers']),
                         mean_sim_pct=s['evidence']['simulation']['mean_net_pct'],net_pct=z['net_pct'],status=z['status']))
        except ValueError:
            continue
    return pd.DataFrame(results)

def main():
    a=argparse.ArgumentParser()
    a.add_argument('--archive',default='perp');a.add_argument('--plans',default='orbit/short24_far.csv')
    a.add_argument('--out',default='orbit/entry_council65_results.csv')
    a.add_argument('--candidate',nargs=5,metavar=('COIN','TIME','ENTRY','SL','TP'))
    a.add_argument('--journal',help='Append candidate report as JSONL to local audit journal')
    a.add_argument('--astra',action='store_true');a.add_argument('--max-dollars',type=float,default=10.)
    x=a.parse_args()
    if x.candidate:
        coin,t,e,s,tp=x.candidate
        report=snapshot(load_bars(x.archive,coin),pd.Timestamp(t),Position.open(float(e),float(s),float(tp)))
        if x.astra and report['gate']=='RESEARCH_PASS':
            from orbit.astra65 import Astra
            model=Astra(max_dollars=x.max_dollars)
            report['debate']=model_debate(model,report)
            report['usage']=model.summary()
        if x.journal:
            with open(x.journal,'a',encoding='utf-8') as out:
                out.write(json.dumps({'coin':coin,**report},ensure_ascii=False,allow_nan=False)+'\n')
        print(json.dumps(report,ensure_ascii=False,indent=2));return
    if x.astra:raise ValueError('Paid model only with one explicit candidate')
    r=backtest(pd.read_csv(x.plans,parse_dates=['t']),x.archive)
    r.to_csv(x.out,index=False)
    for (g,k),v in r.groupby(['group','gate']):
        print(g,k,len(v),round(v.net_pct.mean(),4),round((v.net_pct>0).mean()*100,2),int((v.status=='OPEN').sum()))
    print(r.groupby('gate').net_pct.agg(n='size',mean='mean',win=lambda v:(v>0).mean()))
if __name__=='__main__':main()

