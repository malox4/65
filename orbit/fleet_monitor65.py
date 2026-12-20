"""Closed-minute persistent shadow-plan monitor. No broker actions/network.
Retains dissent and evaluates pre-authorized scenario triggers; an unapproved
opinion is advice only and never changes position size, side, or initial risk.
"""
from pathlib import Path
import argparse,json,math,os
import pandas as pd
from orbit.fleet65 import FEE,MINUTE

def start(plan,entry,t,opinions=(),alternatives=(),symbol=''):
    t=pd.Timestamp(t)
    nums=(entry,plan['risk_frac'],plan['rr'])
    if t.tzinfo is None or t!=t.floor('min') or not all(math.isfinite(v) and v>0 for v in nums) or plan['direction'] not in (-1,1) or plan['rr']<=1 or plan['mode'] not in ('ADAPTIVE','FIXED') or plan['horizon']<1:raise ValueError('Invalid paper plan')
    return dict(symbol=symbol,entry=float(entry),start=t.isoformat(),cursor=t.isoformat(),plan=plan,stop_r=-1.,
      remaining=1.,realized_r=0.,partial1=False,partial2=False,elapsed=0,pending_defense=False,status='OPEN',
      opinions=list(opinions),alternatives=list(alternatives),active_scenario='PLAN_A',events=[])

def advice(state,scenario):
    owners={'PLAN_B_PROTECT':('RISK','RISK_MANAGER','EXIT_PLANNER'),
            'PLAN_B_REVERSAL':('SKEPTIC','SCALPER','RISK_MANAGER'),
            'TIME':('TIME_MACHINE','PRICE_ALERTS','ENTRY_TIMER'),
            'TP3':('EXIT_PLANNER','STRUCTURE'),'SL':('RISK_MANAGER','ORDER_REVIEW')}[scenario]
    dissent=[v['role'] for v in state['opinions'] if v.get('action') not in (state['plan']['id'],'WAIT') and v.get('role')]
    return dict(scenario=scenario,advisors=list(dict.fromkeys([*owners,*dissent])),retained_alternatives=[p['id'] for p in state['alternatives']],
                rule='Only pre-authorized protective policy; dissent itself cannot override the approved ticket.')

def ingest(s,event):
    if s['status']!='OPEN':return s
    t=pd.Timestamp(event['start']);cursor=pd.Timestamp(s['cursor'])
    if t!=cursor or t.tzinfo is None or event.get('closed') is not True:raise ValueError('Missing, duplicate, unclosed or out-of-order bar')
    o,h,l,c=[float(event[k]) for k in ('open','high','low','close')]
    if not all(math.isfinite(x) and x>0 for x in (o,h,l,c)) or h<max(o,l,c) or l>min(o,h,c):raise ValueError('Malformed OHLC')
    # Immutable direction, initial entry/risk and maximum horizon.
    p=s['plan'];r=p['risk_frac'];d=p['direction'];e=s['entry'];scale=e*r
    O=d*(o-e)/scale;F=max(d*(h-e),d*(l-e))/scale;A=min(d*(h-e),d*(l-e))/scale;C=d*(c-e)/scale
    earned=s['elapsed']>0 or p['entry_type']=='MARKET'
    log=[];why=None;fill=None
    # Stop first when both stop and target could have occurred in one candle.
    # A pre-scheduled defensive exit happens at open; only an opening
    # stop gap can precede it, not an adverse wick later in the minute.
    if s['pending_defense'] and O>s['stop_r']:why='PLAN_B_REVERSAL';fill=O
    elif A<=s['stop_r']:why='SL';fill=min(O,s['stop_r'])
    elif s['pending_defense']:why='PLAN_B_REVERSAL';fill=O
    else:
        if p['mode']=='ADAPTIVE' and earned:
            for key,level in [('partial1',1.),('partial2',2.)]:
                if not s[key] and F>=level:
                    s[key]=True;s['remaining']-=.25;s['realized_r']+=.25*level
                    log.append(dict(action='PARTIAL',target_r=level,fraction=.25))
        if earned and F>=p['rr']:why='TP3';fill=p['rr']
        elif s['elapsed']+1>=p['horizon']:why='TIME';fill=C
    if why:
        s['realized_r']+=s['remaining']*fill;s['remaining']=0.;s['status']='CLOSED';s['reason']=why
        s['net']=s['realized_r']*r-FEE;log.append(dict(action='EXIT',**advice(s,why),net=s['net']))
    elif earned:
        # Original SL active during the current minute. Protection from
        # current close applies only to the next completed interval.
        if C>=1:
            suggested=max(s['stop_r'],FEE/r)
            if C>=2:suggested=max(suggested,min(C-1,p['rr']-.05))
            if suggested>s['stop_r']:
                applied=p['mode']=='ADAPTIVE'
                if applied:s['stop_r']=suggested;s['active_scenario']='PLAN_B_PROTECT'
                log.append(dict(action='TIGHTEN_SL' if applied else 'ADVICE_ONLY',suggested_stop_r=suggested,**advice(s,'PLAN_B_PROTECT')))
        if s['elapsed']>=p['horizon']//2 and C<=-.5:
            applied=p['mode']=='ADAPTIVE'
            if applied:s['pending_defense']=True;s['active_scenario']='PLAN_B_REVERSAL'
            log.append(dict(action='EXIT_NEXT_OPEN' if applied else 'ADVICE_ONLY',**advice(s,'PLAN_B_REVERSAL')))
    s['elapsed']+=1;s['cursor']=(t+MINUTE).isoformat()
    s['events'].extend(dict(time=s['cursor'],**v) for v in log)
    return s

def persist(path,state):
    path=Path(path);tmp=path.with_suffix(path.suffix+'.tmp')
    tmp.write_text(json.dumps(state,allow_nan=False,indent=2)+'\n');os.replace(tmp,path)

def main():
    import sys
    a=argparse.ArgumentParser(description=__doc__);a.add_argument('--state',required=True)
    sub=a.add_subparsers(dest='operation',required=True)
    p=sub.add_parser('start');p.add_argument('--plan',required=True,help='JSON: plan/opinions/alternatives/symbol')
    p.add_argument('--entry',required=True,type=float);p.add_argument('--time',required=True)
    sub.add_parser('ingest');x=a.parse_args();path=Path(x.state)
    if x.operation=='start':
        if path.exists():raise ValueError('State exists; will not overwrite an active research ticket')
        z=json.loads(Path(x.plan).read_text());s=start(z['plan'],x.entry,x.time,z.get('opinions',()),z.get('alternatives',()),z.get('symbol',''));persist(path,s);print(json.dumps(s));return
    s=json.loads(path.read_text())
    for line in sys.stdin:
        try:
            before=len(s['events']);s=ingest(s,json.loads(line));persist(path,s)
            print(json.dumps(dict(status=s['status'],cursor=s['cursor'],events=s['events'][before:])),flush=True)
        except (ValueError,TypeError,KeyError) as e:print(json.dumps({'status':'REJECT','reason':str(e)}),flush=True)
if __name__=='__main__':main()
