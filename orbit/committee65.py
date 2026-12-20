"""Opt-in hierarchical paper committee: 50 strategy votes -> TP/SL debate -> Desk65.
No broker API, no orders, no probability claim. Existing strategies remain unchanged.
"""
from dataclasses import asdict
import argparse
import json
import math
from pathlib import Path
import numpy as np
import pandas as pd
from orbit.repo50_channels import fifty,native_series,bases
from orbit.multitf65 import aggregate,arr
from orbit.council65 import Position
from orbit.desk65 import Policy,risk,review,journal,save_ticket,canonical
from orbit.time_machine65 import replay

RULES=tuple(bases)+('EMA2050','SweepBOS','orbit_momentum','orbit_revert','orbit_breakout','orbit_volatility','volume_shock','relative_reversal')
EXIT_ROLES=('STRUCTURE_EXIT','VOLATILITY_EXIT','PAYOFF_EXIT','HISTORY_EXIT','TARGET_HIT_EXIT','RISK_EXIT','SKEPTIC_EXIT')
PERSONAS=dict(zip(EXIT_ROLES,(
    'Prefer structural invalidation and nearby support/resistance targets.',
    'Prefer stops justified by current ATR; challenge stops inside noise.',
    'Prefer net reward/risk, challenge after-cost asymmetry.',
    'Prefer positive modeled net expectancy; distinguish simulation and actual returns.',
    'Prefer target reach frequency in modeled paths, never claim calibrated chance.',
    'Prefer bounded planned loss and reject any policy violation.',
    'Challenge overfit, costly exits and weak expected value. Reject unsupported plans.')))
TF=(1,5,10,15,30,60,240)

def timestamp(t):
    t=pd.Timestamp(t)
    if pd.isna(t) or t.tzinfo is None or t!=t.floor('h'):raise ValueError('Desk65 requires timezone-aware whole-hour decision')
    return t.tz_convert('UTC')

def clean_minutes(x,t):
    if x.index.tz is None:raise ValueError('UTC timestamps required')
    x=x.copy();x.index=x.index.tz_convert('UTC')
    x=x.loc[x.index+pd.Timedelta(minutes=1)<=t,[1,2,3,4,5,7,10]].sort_index()
    if len(x)<60*240 or x.index[-1]+pd.Timedelta(minutes=1)!=t or (x.index!=x.index.floor('min')).any() or not (x.index.to_series().diff().dropna()==pd.Timedelta(minutes=1)).all():
        raise ValueError('Insufficient fresh, contiguous closed minutes')
    if not np.isfinite(x).all().all() or (x[[1,2,3,4]]<=0).any().any() or (x[[5,7,10]]<0).any().any() or (x[10]>x[7]).any() or (x[2]<x[[1,3,4]].max(axis=1)).any() or (x[3]>x[[1,2,4]].min(axis=1)).any():raise ValueError('Invalid OHLCV')
    return x

def enabled_rule_ids(active_rules=None):
    """An explicit subset, never an accidental auto-prune."""
    if active_rules is None:
        return RULES
    names=tuple(active_rules)
    if not names or not all(isinstance(n,str) for n in names) or len(set(names))!=len(names) or not set(names)<=set(RULES):
        raise ValueError("Strategy profile must contain unique, known, nonempty rule IDs")
    active=set(names)
    return tuple(k for k in RULES if k in active)

def load_strategy_profile(path):
    doc=json.loads(Path(path).read_text())
    if doc.get("version")!=1 or doc.get("mode")!="PAPER_ONLY" or not isinstance(doc.get("active"),list):
        raise ValueError("Expected a version 1 PAPER_ONLY strategy profile")
    return enabled_rule_ids(doc["active"])

def direction_vote(votes,threshold=.5,active_rules=None):
    """Strict majority of the chosen roster, including active-rule abstentions."""
    if set(votes)!=set(RULES) or len(votes)!=50 or any(v not in (-1,0,1) for v in votes.values()):
        raise ValueError('Require all 50 unique strategy ballots')
    if not math.isfinite(threshold) or not .5<=threshold<=1:raise ValueError('Threshold must be in [.5,1]')
    roster=enabled_rule_ids(active_rules)
    selected={k:votes[k] for k in roster}
    long=sum(v==1 for v in selected.values());short=sum(v==-1 for v in selected.values())
    total=len(roster)
    needed=max(total//2+1,math.ceil(threshold*total))
    d=1 if long>=needed else -1 if short>=needed else 0
    result=dict(direction=d,decision={1:'LONG',-1:'SHORT',0:'WAIT'}[d],long=long,short=short,abstain=total-long-short,
        required=needed,total=total,votes={k:{1:'LONG',-1:'SHORT',0:'ABSTAIN'}[int(v)] for k,v in selected.items()},
        note='Raw correlated strategy signals; agreement is not probability or expected profitability.')
    if active_rules is not None:
        result["excluded"]=[k for k in RULES if k not in selected]
    return result

def scan(minutes,btc_minutes,symbol,t,tick,tf=60,threshold=.5,active_rules=None):
    t=timestamp(t)
    if tf not in TF or (t.value//60_000_000_000)%tf:raise ValueError('Selected native timeframe is not closed at this hour')
    if not math.isfinite(tick) or tick<=0:raise ValueError('Positive venue tick required')
    x,b=clean_minutes(minutes,t),clean_minutes(btc_minutes,t)
    common=x.index.intersection(b.index);x,b=x.loc[common],b.loc[common]
    if len(x)<60*240:raise ValueError('Insufficient shared minutes')
    a,z=aggregate(x,1,tf),aggregate(b,1,tf)
    context=(native_series(arr(aggregate(x,1,60)),60),native_series(arr(aggregate(x,1,240)),240),native_series(arr(aggregate(b,1,60)),60))
    delta=2*a[10].values/np.maximum(a[7].values,1e-12)-1
    rules,_=fifty(arr(a),tick,symbol.upper(),arr(z),delta,context,tf)
    if set(rules)!=set(RULES):raise ValueError('Incomplete 50-rule library')
    return dict(asof=t.isoformat(),symbol=symbol.upper(),tf=tf,**direction_vote({k:int(v[-1]) for k,v in rules.items()},threshold,active_rules))

def candidate_plans(bars,t,d,tick,policy=Policy(),active=()):
    """Generate bounded ATR / structure / R-multiple proposals from prior hourly bars.
    Current closed price is an indicative entry, not an executable fill.
    """
    t=timestamp(t)
    if d not in (-1,1) or not math.isfinite(tick) or tick<=0:raise ValueError('Invalid direction/tick')
    b=bars.loc[bars.index<t,['open','high','low','close']].sort_index()
    if len(b)<481 or b.index[-1]!=t-pd.Timedelta(hours=1) or not (b.index.to_series().diff().dropna()==pd.Timedelta(hours=1)).all() or not np.isfinite(b).all().all() or (b<=0).any().any() or (b.high<b[['open','close','low']].max(axis=1)).any() or (b.low>b[['open','close','high']].min(axis=1)).any():
        raise ValueError('Insufficient fresh, valid hourly history')
    entry=float(b.close.iloc[-1])
    atr=float(pd.concat([b.high-b.low,(b.high-b.close.shift()).abs(),(b.low-b.close.shift()).abs()],axis=1).max(axis=1).tail(14).mean())
    if atr<=0:raise ValueError('Invalid ATR')
    invalid=float(b.low.tail(12).min()-.15*atr if d==1 else b.high.tail(12).max()+.15*atr)
    barrier=float(b.high.tail(24).max() if d==1 else b.low.tail(24).min())
    stops=[('ATR_08',entry-d*.8*atr),('ATR_12',entry-d*1.2*atr),('ATR_18',entry-d*1.8*atr),('STRUCTURE',invalid)]
    rows=[];seen=set()
    fee=.0016+policy.extra_cost_rate
    for sn,s in stops:
        s=float((math.floor(s/tick) if d==1 else math.ceil(s/tick))*tick)
        r=d*(entry-s)
        if r<=0 or s<=0:continue
        targets=[('R2',entry+d*2*r),('R25',entry+d*2.5*r),('R3',entry+d*3*r),('STRUCTURE',barrier)]
        for tn,tp in targets:
            # TP rounded toward entry, SL away from entry.
            tp=float((math.floor(tp/tick) if d==1 else math.ceil(tp/tick))*tick)
            if (s,tp) in seen or tp<=0 or d*(tp-entry)<=0:continue
            seen.add((s,tp))
            p=Position.open(entry,s,tp)
            z=risk(p,policy,active)
            if z['status']!='PASS':continue
            mc=replay(b,t,entry,s,tp,n=3000,fee=fee)
            # Reject a non-positive model expectancy; selection itself remains in-sample.
            if mc['mean_net_pct']<=0:continue
            rows.append(dict(id=f'{sn}_{tn}',entry=entry,sl=s,tp=tp,direction=d,
                stop_atr=r/atr,structure_stop_distance=abs(s-invalid)/atr,structure_target_distance=abs(tp-barrier)/atr,
                risk_pct=(r/entry+fee)*100,net_rr=z['net_rr'],notional=z['notional'],simulation=mc))
    return rows

def scores(c,role):
    m=c['simulation']
    return {'STRUCTURE_EXIT':-c['structure_stop_distance']-.25*c['structure_target_distance'],
      'VOLATILITY_EXIT':-abs(c['stop_atr']-1.2),
      'PAYOFF_EXIT':c['net_rr'],'HISTORY_EXIT':m['mean_net_pct'],
      'TARGET_HIT_EXIT':m['tp'],'RISK_EXIT':-c['risk_pct'],
      'SKEPTIC_EXIT':m['mean_R']-.25*m['sl']}[role]

def exit_debate(candidates,d,call=None):
    """Seven exit specialists nominate then rebut. Only evidence-backed IDs, or WAIT."""
    if not candidates:return dict(decision='WAIT',reason='No risk-feasible positive modeled expectancy plan',first=[],second=[])
    if len({c['id'] for c in candidates})!=len(candidates) or any(c['direction']!=d for c in candidates):raise ValueError('Invalid exit slate')
    by_id={c['id']:c for c in candidates}
    first=[];second=[]
    def vote(role,number,options,previous):
        ids=[c['id'] for c in options]
        ranked=sorted(options,key=lambda c:(-scores(c,role),c['id']))
        if call is None:
            best=ranked[0]
            return dict(role=role,action=best['id'],argument=f'{role}: score {scores(best,role):.5g}; net R/R {best["net_rr"]:.2f}',
                counterargument=(f'Compared with {ranked[1]["id"]}: score {scores(ranked[1],role):.5g}' if len(ranked)>1 else 'No alternative eligible plan'))
        ans=call(dict(task='Paper TP/SL proposal debate; direction already fixed',role=role,persona=PERSONAS[role],round=number,
            allowed_actions=[*ids,'WAIT'],evidence={'candidates':options,'direction':d},other_opinions=previous,
            instructions='Choose one allowed plan ID or WAIT. Never propose new price levels. Cite candidates and challenge another argument; simulations are not forecasts.'))
        if not isinstance(ans,dict) or ans.get('action') not in [*ids,'WAIT'] or not str(ans.get('argument','')).strip() or not str(ans.get('counterargument','')).strip() or 'candidates' not in ans.get('evidence_ids',[]) or not set(ans['evidence_ids']).issubset({'candidates','direction'}):raise ValueError('Invalid exit opinion')
        return dict(role=role,action=ans['action'],argument=ans['argument'][:1200],counterargument=ans['counterargument'][:600])
    try:
        first=[vote(role,1,candidates,[]) for role in EXIT_ROLES]
        counts={k:sum(v['action']==k for v in first) for k in by_id}
        # Top two nominated plans, not an invented compromise. All roles can abstain.
        finalists=sorted((k for k,n in counts.items() if n),key=lambda k:(-counts[k],-by_id[k]['simulation']['mean_net_pct'],k))[:2]
        if not finalists:return dict(decision='WAIT',reason='No nomination',first=first,second=[])
        second=[vote(role,2,[by_id[k] for k in finalists],[v for v in first if v['role']!=role]) for role in EXIT_ROLES]
        tally={k:sum(v['action']==k for v in second) for k in finalists}
        winner=next((k for k,n in tally.items() if n>=4),None)
        if any(v['role']=='RISK_EXIT' and v['action']=='WAIT' for v in second):winner=None
        return dict(decision='SELECTED' if winner else 'WAIT',plan=by_id[winner] if winner else None,
            first=first,second=second,tally=tally,mode='MODEL' if call else 'DETERMINISTIC',reason='Runoff majority' if winner else 'No majority or risk veto')
    except Exception as exc:
        return dict(decision='WAIT',reason='Invalid/incomplete exit debate',error=type(exc).__name__,first=first,second=second)

def run(minutes,btc_minutes,bars,symbol,t,tick,tf=60,threshold=.5,policy=Policy(),active=(),events=(),call=None,learning=None,govern_db=None,mentors=False,mentor_events=None,active_rules=None):
    """No upper-stage decision before direction and exit consensus."""
    t=timestamp(t)
    out=dict(symbol=symbol.upper(),asof=t.isoformat(),execution='PAPER_ONLY',status='WAIT')
    stage=scan(minutes,btc_minutes,symbol,t,tick,tf,threshold,active_rules);out['direction_committee']=stage
    if not stage['direction']:
        out['reason']='No required majority of enabled strategies';return out
    d=stage['direction']
    # No entry from a future quote or mismatching market feed.
    raw=clean_minutes(minutes,t)
    if bars.loc[bars.index<t].empty or not math.isclose(float(raw[4].iloc[-1]),float(bars.loc[bars.index<t].sort_index().close.iloc[-1]),abs_tol=tick*.5,rel_tol=0):
        out['reason']='Hourly and minute source price mismatch';return out
    plans=candidate_plans(bars,t,d,tick,policy,active)
    debate=exit_debate(plans,d,call);out['exit_committee']=debate;out['candidate_plans']=plans
    if debate['decision']!='SELECTED':out['reason']=debate['reason'];return out
    plan=debate['plan'];p=Position.open(plan['entry'],plan['sl'],plan['tp'])
    mentor_inputs=dict(minutes=minutes,btc_minutes=btc_minutes,tick=tick) if mentors else None
    if mentors and mentor_events:mentor_inputs['events_path']=mentor_events
    upper=review(bars,symbol,t,p,events,policy,active,call,learning,govern_db,
                 strategy_votes={'direction_committee':stage,'exit_committee':debate},mentor_inputs=mentor_inputs)
    out['upper_council']=upper;out['status']=upper['status']
    return out

def read_minutes(path):
    z=pd.read_csv(path);z.index=pd.to_datetime(z.pop('open_time'),utc=True)
    return z.rename(columns={str(k):k for k in (1,2,3,4,5,7,10)})

def main():
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('symbol');a.add_argument('asof');a.add_argument('--minute-csv',required=True);a.add_argument('--btc-minute-csv',required=True)
    a.add_argument('--tick',type=float,required=True);a.add_argument('--tf',type=int,default=60,choices=TF);a.add_argument('--threshold',type=float,default=.5)
    a.add_argument('--db',default='committee65.sqlite');a.add_argument('--astra',action='store_true');a.add_argument('--max-dollars',type=float,default=10.)
    a.add_argument('--strategy-profile');a.add_argument('--mentors',action='store_true');a.add_argument('--mentor-events');a.add_argument('--learning-advice');a.add_argument('--events')
    x=a.parse_args();t=timestamp(x.asof);m=read_minutes(x.minute_csv);b=read_minutes(x.btc_minute_csv)
    hour=aggregate(clean_minutes(m,t),1,60)[[1,2,3,4]].rename(columns={1:'open',2:'high',3:'low',4:'close'})
    model=None
    if x.astra:
        from orbit.astra65 import Astra
        model=Astra(max_calls=70 if x.mentors else 58,max_dollars=x.max_dollars)
    db=journal(x.db)
    result=run(m,b,hour,x.symbol,t,x.tick,x.tf,x.threshold,call=model,govern_db=db,mentors=x.mentors,mentor_events=x.mentor_events,
               active_rules=load_strategy_profile(x.strategy_profile) if x.strategy_profile else None,
        learning=json.loads(Path(x.learning_advice).read_text()) if x.learning_advice else None,
        events=json.loads(Path(x.events).read_text()) if x.events else ())
    if 'upper_council' in result:result['ticket']=save_ticket(db,result['upper_council'])
    print(canonical(result))
if __name__=='__main__':main()
