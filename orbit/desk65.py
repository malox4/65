"""Orbit65 research desk. Independent implementation of phased analysis, paper tickets,
risk budget and audited post-trade learning. Never calls an exchange order API.
"""
from dataclasses import dataclass, asdict
from datetime import timedelta
import argparse, hashlib, json, math, sqlite3
import pandas as pd
from orbit.council65 import Position
from orbit.entry_council65 import snapshot, model_debate
from orbit.signal_fusion65 import fuse, stamp
from orbit.live_council65 import db_open, utc, ingest
from orbit.time_machine65 import load_bars

# These roles supplement, rather than inflate the 21-role debate vote count.
DESK_ROLES = ('MARKET_ANALYST','TOKENOMICS','FUNDAMENTALS','DERIVATIVES',
              'PORTFOLIO_RISK','PAPER_EXECUTION','TRADE_REVIEWER')
EXTRA = {'token_unlock': 168,'fundamentals': 168,'derivatives': 2,'microstructure': .25}
FEE=.0016

@dataclass(frozen=True)
class Policy:
    equity: float=300
    risk_fraction: float=.005
    aggregate_risk_fraction: float=.015
    max_notional_fraction: float=1.
    max_positions: int=3
    leverage_hint: float=20.  # informational in legacy sizing
    min_margin: float=0.  # opt-in leveraged research sizing, not exchange leverage
    margin_cap_fraction: float=.5
    extra_cost_rate: float=0.  # stress reserve beyond legacy 0.16% round-trip fee
    def validate(self):
        vals=(self.equity,self.risk_fraction,self.aggregate_risk_fraction,self.max_notional_fraction,self.leverage_hint)
        if not all(math.isfinite(x) and x>0 for x in vals) or self.risk_fraction>self.aggregate_risk_fraction or self.aggregate_risk_fraction>.1 or self.max_positions<1:
            raise ValueError('Invalid paper risk policy')
        if not all(math.isfinite(x) for x in (self.min_margin,self.margin_cap_fraction,self.extra_cost_rate)) or self.min_margin<0 or not 0<self.margin_cap_fraction<=1 or self.extra_cost_rate<0:
            raise ValueError('Invalid margin policy')

def extra_evidence(events,symbol,asof):
    """Accept only dated observation records from trusted caller. Do not infer bullish
    direction from raw fundamentals; directional interpretation must be documented."""
    now=stamp(asof); out={k:[] for k in EXTRA};seen=set()
    for e in events:
        try:
            k=e['family']
            if k not in EXTRA or e['symbol'].upper()!=symbol.upper():continue
            if not str(e['source_ref']).startswith('https://') or not e['id']:continue
            a,b=stamp(e['observed_at']),stamp(e['available_at'])
            if not a<=b<=now or now-a>timedelta(hours=EXTRA[k]):continue
            if not isinstance(e.get('observation'),dict) or not e['observation']:continue
            key=(k,str(e['id']))
            if key in seen:continue
            seen.add(key);out[k].append(e)
        except (ValueError,TypeError,KeyError,AttributeError):continue
    return {k:{'status':'AVAILABLE' if v else 'MISSING','records':v} for k,v in out.items()}

def risk(p,policy,active=(),equity=None):
    policy.validate()
    equity=policy.equity if equity is None else float(equity)
    if not math.isfinite(equity) or equity<=0:raise ValueError('Invalid equity')
    used=sum(float(x['risk_dollars']) for x in active)
    exposure=sum(float(x['notional']) for x in active)
    if not all(math.isfinite(x) and x>=0 for x in (used,exposure)):raise ValueError('Invalid exposure')
    # Includes modeled fee in initial risk. No assumption of leverage-scaled returns.
    cost=FEE+policy.extra_cost_rate
    loss_rate=p.risk/p.entry+cost
    reward_rate=abs(p.target-p.entry)/p.entry-cost
    available=max(0.,min(equity*policy.risk_fraction,equity*policy.aggregate_risk_fraction-used))
    notional=max(0.,min(available/loss_rate,equity*policy.max_notional_fraction-exposure))
    minimum=policy.min_margin*policy.leverage_hint
    if policy.min_margin:
        notional=min(notional,max(0.,equity*policy.margin_cap_fraction*policy.leverage_hint-exposure))
    if len(active)>=policy.max_positions or notional+1e-8<minimum:notional=0.
    return dict(equity=equity,notional=notional,risk_dollars=notional*loss_rate,
                net_rr=reward_rate/loss_rate,leverage_hint=policy.leverage_hint,
                min_margin=policy.min_margin,minimum_notional=minimum,estimated_cost_rate=cost,
                modeled_margin_hint=notional/policy.leverage_hint,actual_liquidation_known=False,
                status='PASS' if notional>0 and reward_rate/loss_rate>=1.5 else 'BLOCK')

def canonical(v):return json.dumps(v,sort_keys=True,allow_nan=False,separators=(',',':'),default=str)
def digest(v):return hashlib.sha256(canonical(v).encode()).hexdigest()

def review(bars,symbol,t,p,events=(),policy=Policy(),active=(),call=None,learning=None,govern_db=None,strategy_votes=None,mentor_inputs=None):
    events=list(events)
    base=[e for e in events if e.get('family') not in EXTRA]
    snap=snapshot(bars,t,p,base,symbol)
    extra=extra_evidence(events,symbol,snap['asof'])
    mixed=fuse(base,symbol,snap['asof'],p.direction)
    sizing=risk(p,policy,active)
    snap['evidence']['desk_data']=extra
    if strategy_votes is not None:snap['evidence']['strategy_votes']=strategy_votes
    if mentor_inputs is not None:
        from orbit.mentor_council65 import from_minutes
        try:
            snap['evidence']['mentor_evidence']=from_minutes(symbol,snap['asof'],p.direction,**mentor_inputs)
        except (ValueError,KeyError,TypeError,OSError) as exc:
            snap['blockers'].append('Mentor evidence unavailable: '+type(exc).__name__)
    snap['evidence']['desk_risk']=sizing
    if learning is not None:
        if (stamp(learning['asof'])!=stamp(snap['asof']) or learning['symbol'].upper()!=symbol.upper()
            or learning['direction']!=p.direction):raise ValueError('Learning advice does not match candidate')
        # Unproven learner is evidence, never an override of hard risk gates.
        snap['evidence']['learning_advice']=learning
    snap['evidence']['availability']['fundamentals']=extra['fundamentals']['status']=='AVAILABLE'
    from orbit.research_panel65 import panel
    snap['evidence']['research_panel']=panel(snap,mixed,extra)
    # Extra agents have duties rather than new equivalent directional ballots.
    reasons=list(snap['blockers'])
    if sizing['status']!='PASS':reasons.append('Portfolio paper-risk limit or net payoff failed')
    if any(str(x.get('symbol','')).upper()==symbol.upper() for x in active):reasons.append('Existing symbol exposure')
    if reasons:snap['gate']='BLOCK';snap['blockers']=reasons
    report={'symbol':symbol.upper(),'asof':snap['asof'],'policy':asdict(policy),'council':snap,
            'research':mixed,'extra':extra,'risk':sizing,'roles':list(DESK_ROLES),'execution':'PAPER_ONLY','governance_required':True}
    if reasons:report['status']='BLOCK'
    elif call is None:report['status']='RESEARCH_PASS';report['debate']='NOT_RUN'
    else:
        from orbit.governance65 import governance,trust
        history=trust(govern_db,snap['asof']) if govern_db is not None else {}
        report['debate']=model_debate(call,snap,history=history)
        report['status']=report['debate']['status']
        if govern_db is not None:
            g=governance(govern_db,report,call);report['governance']=g
            if g['state']=='PAPER_APPROVED':
                sizing['notional']=g['allocation'];sizing['risk_dollars']=g['allocation']*(p.risk/p.entry+sizing['estimated_cost_rate'])
                sizing['modeled_margin_hint']=g['allocation']/policy.leverage_hint
            else:report['status']='WAIT'
        else:report['status']='WAIT'  # treasury journal required for all new desk reports
    return report

def journal(path):
    db=db_open(path)
    db.executescript("""CREATE TABLE IF NOT EXISTS desk_tickets(
      id TEXT PRIMARY KEY, body TEXT NOT NULL, state TEXT NOT NULL, position_id TEXT UNIQUE);
      CREATE TABLE IF NOT EXISTS desk_reviews(
      id TEXT PRIMARY KEY, body TEXT NOT NULL);
    """)
    return db

def save_ticket(db,report):
    k=digest(report)
    with db:db.execute('INSERT OR IGNORE INTO desk_tickets VALUES(?,?,?,NULL)',(k,canonical(report),report['status']))
    return k

def activate_paper(db,k):
    """Explicit activation of an immutable approved paper ticket, atomic and idempotent."""
    with db:
        db.execute('BEGIN IMMEDIATE')
        row=db.execute('SELECT body,state,position_id FROM desk_tickets WHERE id=?',(k,)).fetchone()
        if not row:raise ValueError('Unknown ticket')
        body,state,pid=row
        if pid:return pid
        r=json.loads(body)
        if digest(r)!=k or state!='PAPER_REVIEW_PASS' or r['status']!='PAPER_REVIEW_PASS':raise ValueError('Ticket lacks completed council approval')
        if r.get('governance_required') and 'governance' not in r:raise ValueError('Treasury approval required')
        if 'governance' in r and (r['governance']['state']!='PAPER_APPROVED' or r['governance']['allocation']!=r['risk']['notional']):raise ValueError('Treasury approval missing or inconsistent')
        p=Position(**r['council']['evidence']['plan']);t=utc(r['asof']);symbol=r['symbol']
        policy=Policy(**r['policy'])
        if policy.min_margin:
            raise ValueError('Leveraged paper activation requires mark/funding-aware ledger; offline sizing only')
        active=[]
        for ticket_body in db.execute("SELECT d.body FROM desk_tickets d JOIN positions p ON p.id=d.position_id WHERE p.status='OPEN'"):
            ar=json.loads(ticket_body[0]);active.append(dict(symbol=ar['symbol'],**ar['risk']))
        if any(x['symbol']==symbol for x in active):raise ValueError('Duplicate open exposure')
        # Recheck current limits. All tickets use the same nominal paper account policy.
        for b in db.execute('SELECT body FROM desk_tickets WHERE position_id IS NOT NULL'):
            if json.loads(b[0])['policy']!=r['policy']:raise ValueError('Ticket policy differs from journal')
        realized=0.
        for b,outcome in db.execute("SELECT d.body,v.body FROM desk_tickets d JOIN positions p ON p.id=d.position_id JOIN debates v ON v.id=p.id AND v.time=p.cursor WHERE p.status IN ('SL','TP')"):
            realized+=json.loads(b)['risk']['notional']*json.loads(outcome)['net_pct']/100
        fresh=risk(p,policy,active,equity=policy.equity+realized)
        if fresh['status']!='PASS' or fresh['notional']+1e-8<r['risk']['notional']:raise ValueError('Paper portfolio capacity changed: re-review')
        pid=symbol+'@'+t.isoformat()
        db.execute('INSERT INTO positions VALUES(?,?,?,?,?,?)',(pid,symbol,t.isoformat(),t.isoformat(),canonical(asdict(p)),'OPEN'))
        db.execute("UPDATE desk_tickets SET state='PAPER_OPEN',position_id=? WHERE id=?",(pid,k))
        return pid

def postmortem(db,k):
    row=db.execute('SELECT body,position_id FROM desk_tickets WHERE id=?',(k,)).fetchone()
    if not row or not row[1]:raise ValueError('No activated paper position')
    report,pid=json.loads(row[0]),row[1]
    status,=db.execute('SELECT status FROM positions WHERE id=?',(pid,)).fetchone()
    if status not in ('SL','TP'):raise ValueError('Position is not closed')
    log=[json.loads(v) for v, in db.execute('SELECT body FROM debates WHERE id=? ORDER BY time',(pid,))]
    p=Position(**report['council']['evidence']['plan'])
    entry=p.entry;exit=log[-1]['exit_price'];net=log[-1]['net_pct']
    bars=[json.loads(v) for v, in db.execute('SELECT body FROM candles WHERE id=? ORDER BY start',(pid,))]
    # On terminal candle intrabar order unknown; range is an envelope, not path.
    moves=[i for i in log[:-1] if i.get('applied_action',i['action'])!='HOLD']
    info=dict(ticket=k,position=pid,status=status,entry=entry,exit=exit,net_pct=net,
              dollars=report['risk']['notional']*net/100,net_R=(net/100)/(p.risk/entry+FEE),
              bars=len(bars),revisions=len(moves),review_actions=[x.get('applied_action',x['action']) for x in moves],
              hypothesis='Review source freshness, price structure, initial risk and exit modifications; no strategy change based on one trade.',
              provenance='paper minute bars; modeled fills; no attribution of causal news effect')
    with db:
        db.execute('INSERT OR REPLACE INTO desk_reviews VALUES(?,?)',(k,canonical(info)))
        db.execute("UPDATE desk_tickets SET state='PAPER_CLOSED' WHERE id=?",(k,))
    from orbit.governance65 import record_feedback
    record_feedback(db,k,report,info,log[-1]['time'])
    return info

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--db',default='desk65.sqlite')
    sub=ap.add_subparsers(dest='cmd',required=True)
    a=sub.add_parser('review');a.add_argument('symbol');a.add_argument('time')
    for key in ('entry','sl','tp'):a.add_argument(key,type=float)
    a.add_argument('--archive',default='perp');a.add_argument('--events');a.add_argument('--learning-advice');a.add_argument('--astra',action='store_true')
    a.add_argument('--mentor-minute-csv',help='Opt-in: minute OHLCV with UTC open_time and columns 1,2,3,4,5,7,10')
    a.add_argument('--mentor-btc-minute-csv');a.add_argument('--mentor-tick',type=float)
    a.add_argument('--mentor-events',help='Optional updated exact-profile shadow event archive')
    a.add_argument('--equity',type=float,default=300);a.add_argument('--max-dollars',type=float,default=10)
    for cmd in ('activate','postmortem'):
        a=sub.add_parser(cmd);a.add_argument('ticket')
    a=sub.add_parser('ingest');a.add_argument('--archive',default='perp')
    x=ap.parse_args();db=journal(x.db)
    if x.cmd=='review':
        events=json.load(open(x.events)) if x.events else []
        call=None;mentor_inputs=None
        if any(v is not None for v in (x.mentor_minute_csv,x.mentor_btc_minute_csv,x.mentor_tick,x.mentor_events)):
            if not (x.mentor_minute_csv and x.mentor_btc_minute_csv and x.mentor_tick):raise ValueError('Both minute CSVs and symbol tick required')
            def read_minutes(path):
                z=pd.read_csv(path);z.index=pd.to_datetime(z.pop('open_time'),utc=True)
                return z.rename(columns={str(k):k for k in (1,2,3,4,5,7,10)})
            mentor_inputs=dict(minutes=read_minutes(x.mentor_minute_csv),btc_minutes=read_minutes(x.mentor_btc_minute_csv),tick=x.mentor_tick)
            if x.mentor_events:mentor_inputs['events_path']=x.mentor_events
        if x.astra:
            from orbit.astra65 import Astra
            call=Astra(max_dollars=x.max_dollars,max_calls=56 if mentor_inputs is not None else 44)
        r=review(load_bars(x.archive,x.symbol.upper()),x.symbol,pd.Timestamp(x.time),Position.open(x.entry,x.sl,x.tp),
                 events,Policy(equity=x.equity),call=call,learning=json.load(open(x.learning_advice)) if x.learning_advice else None,govern_db=db,mentor_inputs=mentor_inputs)
        k=save_ticket(db,r);print(canonical(dict(id=k,**r)))
    elif x.cmd=='activate':print(activate_paper(db,x.ticket))
    elif x.cmd=='postmortem':print(canonical(postmortem(db,x.ticket)))
    else:
        import sys
        for line in sys.stdin:
            try:print(canonical(ingest(db,json.loads(line),x.archive)),flush=True)
            except (ValueError,KeyError,TypeError) as e:print(canonical({'status':'REJECT','reason':str(e)}),flush=True)
if __name__=='__main__':main()

