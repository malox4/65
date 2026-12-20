"""Multi-asset paper research: daily universe -> 92 rule proxies x 5 TFs ->
entry/SL/TP candidates -> 21 role runoff -> judge -> budget -> scenario monitor.
The December walk-forward is deterministic (not 21 paid LLM calls); no orders.
"""
from concurrent.futures import ProcessPoolExecutor,as_completed
from pathlib import Path
from collections import Counter
import argparse,json,math
import numpy as np
import pandas as pd
from orbit.multitf65 import aggregate,arr,trend
from orbit.repo50_channels import fifty,native_series,ema
from orbit.mentor6 import rules as mentor
from orbit.video30 import features as videos
from orbit.entry_council65 import ALL_ROLES,PERSONAS
from orbit.mentor_council65 import RULE_ROLE
from orbit.committee65 import RULES as LEGACY_RULES

TF=(1,5,15,60,240); HORIZON={1:60,5:120,15:240,60:480,240:720}
WAIT={1:10,5:20,15:30,60:60,240:120}; FEE=.0022; START=300.
TEST=pd.Timestamp('2026-12-01',tz='UTC');END=pd.Timestamp('2026-12-19',tz='UTC')
MINUTE=pd.Timedelta(minutes=1)
# Never introduce real trades or guaranteed probabilities.
MISSING_ROLES={'NEWS_FLOW','NEWS_MONITOR','FUNDAMENTAL_ANALYST','DISCLOSURES_TRACKER'}

def read_archive(root,coin,end=END):
    root=Path(root)
    files=[root/'minute'/f'{coin}USDT-1m-2026-11.zip']+[root/'minute_daily'/f'{coin}USDT-1m-2026-12-{k:02d}.zip' for k in range(1,(end-TEST).days+1)]
    if not all(p.is_file() for p in files):raise ValueError(f'{coin}: missing daily or monthly archive')
    x=pd.concat([pd.read_csv(p,header=0,usecols=[0,1,2,3,4,5,7,10]) for p in files],ignore_index=True)
    x.columns=[0,1,2,3,4,5,7,10];x.index=pd.to_datetime(x[0],unit='ms',utc=True)
    if not x.index.equals(pd.date_range(pd.Timestamp('2026-11-01',tz='UTC'),end-MINUTE,freq='min')) or not np.isfinite(x).all().all() or (x[[1,2,3,4]]<=0).any().any() or (x[2]<x[[1,3,4]].max(axis=1)).any() or (x[3]>x[[1,2,4]].min(axis=1)).any():raise ValueError(f'{coin}: invalid/incomplete candles')
    return x.drop(columns=0)

def frames_for(x):
    return {k:aggregate(x,1,k) for k in (1,5,15,30,60,240)}

def rule_series(x,b,coin,tick):
    f=frames_for(x);bf=frames_for(b)
    ctx=(native_series(arr(f[60]),60),native_series(arr(f[240]),240),native_series(arr(bf[60]),60))
    out={}
    for tf in TF:
        z=f[tf];delta=2*z[10].values/np.maximum(z[7].values,1e-12)-1
        old,_=fifty(arr(z),tick,coin,arr(bf[tf]),delta,ctx,tf)
        m,_=mentor(z,f,tf);v,a=videos(z)
        if set(old)!=set(LEGACY_RULES) or len(m)!=12 or len(v)!=30:raise ValueError('Incomplete strategy inventory')
        out[tf]=(z,{**{'legacy:'+k:w for k,w in old.items()},**{'mentor:'+k:w for k,w in m.items()},**{'video:'+str(k):w for k,w in v.items()}},a,trend(z))
    return out

def direction_snapshot(series,t):
    """Only previously closed bars; recent three signals are assigned to latest occurrence.
    Each library and each TF is normalized, not treated as independent probabilities."""
    frames={};total=0
    for tf,(z,rules,atr,tr) in series.items():
        i=z.index.searchsorted(t-pd.Timedelta(minutes=tf),side='right')-1
        if i<50:raise ValueError('Insufficient closed history')
        votes={}
        for k,v in rules.items():
            a=v[max(0,i-2):i+1];nz=a[a!=0];votes[k]=int(nz[-1]) if len(nz) else 0
        lib={}
        for name in ('legacy','mentor','video'):
            v=[v for k,v in votes.items() if k.startswith(name+':')]
            l=v.count(1);s=v.count(-1)
            lib[name]=dict(long=l,short=s,abstain=len(v)-l-s,vote=int(np.sign(l-s)))
        score=int(tr[i])+sum(v['vote'] for v in lib.values())
        side=int(np.sign(score));weight=2 if tf>=60 else 1;total+=weight*side
        c=float(z[4].iloc[i]);a=float(atr[i]);prior=z.iloc[max(0,i-11):i+1]
        frames[tf]=dict(side=side,score=score,trend=int(tr[i]),by_library=lib,votes=votes,
          close=c,atr=a,low=float(prior[3].min()),high=float(prior[2].max()))
    side=int(np.sign(total));tied=not side
    if not side:side=frames[60]['trend'] or frames[240]['trend'] or frames[15]['trend'] or 1
    aligned=sum(f['side']==side for f in frames.values())
    groups=sum(sum(f['by_library'][k]['vote']==side for f in frames.values())>=2 for k in ('legacy','mentor','video'))
    return dict(direction=int(side),score=total,aligned_frames=aligned,aligned_libraries=groups,qualified=not tied and aligned>=3 and groups>=2,frames=frames)

def proposals(snapshot,ref,tick,window=1440):
    d=snapshot['direction'];out=[]
    for tf,f in snapshot['frames'].items():
        a=f['atr']/ref
        if not math.isfinite(a) or a<=0:continue
        # Include cost-aware minimum risk; reject stops beyond research cap.
        struct=(ref-f['low']+.15*f['atr'])/ref if d==1 else (f['high']-ref+.15*f['atr'])/ref
        for sn,r in [('ATR',max(1.2*a,.0056,tick/ref*2)),('STRUCTURE',max(struct,.0056,tick/ref*2))]:
            if r>.015-FEE or r<=0:continue
            for entry in ('MARKET','PULLBACK','BREAKOUT'):
                offset=0 if entry=='MARKET' else (-1 if entry=='PULLBACK' else 1)*min(.5*r,.25*a)*d
                if offset and abs(offset)<tick/ref:continue
                for rr in (2.5,3.):
                    for mode in ('FIXED','ADAPTIVE'):
                        # Conservative worst-case net RR if all targets execute.
                        gross=rr if mode=='FIXED' else .25*1+.25*2+.5*rr
                        if (gross*r-FEE)/(r+FEE)<1.5:continue
                        out.append(dict(id=f'{tf}_{sn}_{entry}_{rr}_{mode}',tf=tf,stop_basis=sn,entry_type=entry,
                           offset=offset,risk_frac=r,rr=rr,mode=mode,horizon=min(HORIZON[tf],window-min(WAIT[tf],window-1)),wait=min(WAIT[tf],window-1),
                           direction=d,net_rr=(gross*r-FEE)/(r+FEE)))
    if not out:
        # Forced research only, never allowed through the qualified gate.
        out=[dict(id='FORCED_FALLBACK',tf=15,stop_basis='FLOOR',entry_type='MARKET',offset=0.,
             risk_frac=.008,rr=3.,mode='FIXED',horizon=min(240,window-10),wait=10,direction=d,net_rr=(.024-FEE)/(.008+FEE),fallback=True)]
    return out

def first(mask):
    return np.where(mask.any(axis=1),mask.argmax(axis=1),mask.shape[1])

def simulate_batch(paths,plan,fee=FEE):
    """Paths are actual contiguous minute OHLC divided by pre-decision close.
    Returns fill/exit times and net. Unresolved paths have NaN net and exit_i=-1.
    A scheduled next-open exit precedes later wicks; an opening stop gap wins.
    Otherwise stop first on same bar; delayed intrabar entry never earns a
    same-bar TP. Adaptation uses previous closed bar only.
    """
    d=plan['direction'];r=plan['risk_frac'];rr=plan['rr'];n,L,_=paths.shape
    nbar=min(L,plan['horizon']+plan['wait']);p=paths[:,:nbar,:];L=nbar
    if L<1:raise ValueError('Need at least one observed minute')
    o,h,l,c=p.transpose(2,0,1);t=np.arange(L)[None,:]
    if plan['entry_type']=='MARKET':entry_i=np.zeros(n,int);entry=o[:,0]
    else:
        trigger=1+plan['offset'];favorable=np.maximum(d*h,d*l);adverse=np.minimum(d*h,d*l)
        hit=(adverse<=d*trigger) if plan['entry_type']=='PULLBACK' else (favorable>=d*trigger)
        entry_i=first(hit&(t<plan['wait']))
        raw=o[np.arange(n),np.minimum(entry_i,L-1)]
        entry=np.where(plan['entry_type']=='PULLBACK',trigger,np.where(d*raw>d*trigger,raw,trigger))
    filled=entry_i<L
    unit=entry[:,None]*r
    O=d*(o-entry[:,None])/unit;C=d*(c-entry[:,None])/unit
    F=np.maximum(d*(h-entry[:,None])/unit,d*(l-entry[:,None])/unit)
    A=np.minimum(d*(h-entry[:,None])/unit,d*(l-entry[:,None])/unit)
    alive=filled[:,None]&(t>=entry_i[:,None])&(t<entry_i[:,None]+plan['horizon'])
    earned=alive&((t>entry_i[:,None])|(plan['entry_type']=='MARKET'))
    prior=np.c_[-np.inf*np.ones(n),np.maximum.accumulate(np.where(earned,C,-np.inf),axis=1)[:,:-1]]
    stop=np.full_like(C,-1.)
    if plan['mode']=='ADAPTIVE':
        # Scenario B: previously rejected defensive plan becomes active at the
        # pre-authorized trigger. Never widen stop, changes valid next minute.
        stop=np.where(prior>=1,np.maximum(stop,fee/r),stop)
        stop=np.where(prior>=2,np.maximum(stop,np.minimum(prior-1,rr-.05)),stop)
    stop_i=first(alive&(A<=stop))
    target_i=first(earned&(F>=rr))
    # Scenario C: after 1/2 horizon with unrealized adverse 0.5R, exit next open.
    adverse_close=earned&(t>=entry_i[:,None]+plan['horizon']//2)&(C<=-.5)
    defensive_i=np.minimum(L,first(adverse_close)+1) if plan['mode']=='ADAPTIVE' else np.full(n,L)
    timeout=np.minimum(L,entry_i+plan['horizon']-1)
    exit_i=np.minimum.reduce([stop_i,target_i,defensive_i,timeout]);j=np.clip(exit_i,0,L-1);ix=np.arange(n)
    closed=filled&(exit_i<L)
    scheduled=closed&(defensive_i==exit_i)
    stopped=closed&(stop_i==exit_i)&(~scheduled|(O[ix,j]<=stop[ix,j]))
    defensive=scheduled&~stopped
    targeted=closed&(target_i==exit_i)&~stopped&~defensive
    pending=(~filled)&(L<plan['wait'])
    unresolved=(filled&~closed)|pending
    # Stop at worse opening price, never a favorable gap assumption.
    realized=np.where(stopped,np.minimum(O[ix,j],stop[ix,j]),np.where(targeted,rr,np.where(defensive,O[ix,j],C[ix,j])))
    partial1=partial2=np.zeros(n,bool)
    if plan['mode']=='ADAPTIVE':
        partial1=filled&(first(earned&(F>=1)&(t<stop_i[:,None])&(t<defensive_i[:,None]))<=j)
        partial2=filled&(first(earned&(F>=2)&(t<stop_i[:,None])&(t<defensive_i[:,None]))<=j)
        realized=.25*partial1+.5*partial2+(1-.25*partial1-.25*partial2)*realized
    net=np.where(unresolved,np.nan,np.where(filled,realized*r-fee,0.))
    reason=np.where(pending,'ENTRY_PENDING_AT_CUTOFF',np.where(~filled,'NO_FILL',
        np.where(~closed,'OPEN_AT_CUTOFF',np.where(stopped,'SL',np.where(targeted,'TP3',np.where(defensive,'PLAN_B_EXIT','TIME'))))))
    scenario=np.where(~filled,'NO_FILL',np.where(defensive,'PLAN_B_REVERSAL',np.where((prior[ix,j]>=1)&(plan['mode']=='ADAPTIVE'),'PLAN_B_PROTECT','PLAN_A')))
    # Favorable/adverse excursions until exit (terminal minute envelope, not path).
    envelope=np.where(defensive[:,None]&(t==exit_i[:,None]),O,A)
    mae=np.min(np.where(alive&(t<=exit_i[:,None]),envelope,0),axis=1)
    return dict(net=net,filled=filled,entry_i=entry_i,entry=entry,exit_i=np.where(unresolved,-1,exit_i),
                reason=reason,scenario=scenario,partial1=partial1,partial2=partial2,mae=mae,
                duration=np.where(filled,j-entry_i+1,0))

def stats(p):
    f=p['filled'];a=p['net'];v=a[f]
    if not np.isfinite(a).all():raise ValueError('Incomplete historical paths; cannot score censored outcomes')
    return dict(n=int(f.sum()),opportunities=len(a),mean=float(a.mean()),mean_filled=float(v.mean()) if len(v) else 0.,
      win=float((v>0).mean()) if len(v) else 0.,p05=float(np.quantile(v,.05)) if len(v) else 0.,
      median_minutes=float(np.median(p['duration'][f])) if len(v) else 0.,fill_rate=float(f.mean()),
      target_rate=float(np.mean(p['reason']=='TP3')),switch_rate=float(np.mean(np.char.startswith(p['scenario'],'PLAN_B'))))

def history_paths(x,t,length=840):
    # 30 chronological non-overlapping same UTC-hour windows strictly before decision.
    a=x[[1,2,3,4]].values;i=x.index.searchsorted(t);p=[]
    if i<1 or x.index[i-1]+MINUTE!=t:raise ValueError('Stale historical minute window')
    for delta in range(30,0,-1):
        k=i-delta*1440
        if k>0 and k+length<=i:p.append(a[k:k+length]/a[k-1,3])
    if len(p)<28:raise ValueError('Need at least 28 historical daily paths')
    return np.asarray(p)

def evaluate_candidates(plans,paths):
    out=[]
    for p in plans:
        v=simulate_batch(paths,p);n=len(paths)-10
        def sub(start,end):return stats({k:x[start:end] for k,x in v.items()})
        fit,val=sub(0,n),sub(n,len(paths))
        ok=not p.get('fallback') and fit['n']>=10 and val['n']>=5 and min(fit['mean'],val['mean'])>0
        out.append({**p,'fit':fit,'validation':val,'qualified':bool(ok),
                    'quality':min(fit['mean'],val['mean'])+.10*min(fit['p05'],val['p05'])})
    return out

def role_score(p,role,frames):
    f=p['fit'];v=p['validation'];d=p['direction'];tf=p['tf']; aligned=frames[tf]['side']==d
    base=p['quality']
    if role in ('TIME_MACHINE','SKEPTIC'):return base+.15*min(f['p05'],v['p05'])
    if role in ('RISK','RISK_MANAGER','BUDGET_MANAGER'):return base-.25*p['risk_frac']
    if role in ('EXIT_PLANNER','PRICE_ALERTS'):return base+.0002*p['net_rr']
    if role in ('ENTRY_TIMER','SCALPER'):return base+.0005*v['fill_rate']-(.0001*math.log1p(tf))
    if role=='STRUCTURE':return base+.0005*(p['stop_basis']=='STRUCTURE')
    if role in ('H1','H4','D1'):return base+.0005*aligned+.0002*(tf>=60)
    if role in ('LONG','SHORT','SCANNER'):return base+.0005*aligned
    return base

def debate(plans,snap,call=None):
    """21 existing named roles, fixed direction. Nominations and runoff with
    retained losing alternatives. Deterministic historical mode; actual model
    transport optional for an explicit research candidate."""
    pool=[p for p in plans if p['qualified']]
    if not snap['qualified'] or not pool:return dict(status='WAIT',reason='direction or prior fit/validation gate',opinions=[],alternatives=[])
    by={p['id']:p for p in pool}
    def vote(role,options,previous,round_no):
        if role in MISSING_ROLES:return dict(role=role,action='WAIT',argument='No dated source; abstain',counterargument='Cannot infer unavailable external evidence')
        if call is None:
            ordered=sorted(options,key=lambda p:(-role_score(p,role,snap['frames']),p['id']))
            p=ordered[0];other=ordered[1]['id'] if len(ordered)>1 else 'none'
            return dict(role=role,action=p['id'],argument=f"{role}: prior fit {p['fit']['mean']:.5f}, validation {p['validation']['mean']:.5f}, modeled median {p['validation']['median_minutes']:.0f}m",
                  counterargument=f'Compared with {other}; missing real depth/funding and model uncertainty')
        # Existing strict Astra schema or another caller-supplied transport.
        ids=[p['id'] for p in options]
        reply=call(dict(task='Fixed direction paper-entry and exit candidate debate',role=role,persona=PERSONAS[role],round=round_no,
                  allowed_actions=[*ids,'WAIT'],evidence={'plans':options,'direction':snap['direction']},other_opinions=previous,
                  instructions='Pick an existing plan ID, or WAIT. Consider estimated duration, plan B and fee-aware risk. No new levels or forecasts. Cite plans.'))
        if reply.get('action') not in [*ids,'WAIT'] or 'plans' not in reply.get('evidence_ids',[]) or not str(reply.get('argument','')).strip() or not str(reply.get('counterargument','')).strip():raise ValueError('Invalid opinion')
        return dict(role=role,action=reply['action'],argument=reply['argument'][:800],counterargument=reply['counterargument'][:400])
    try:
        # Keep the top six by prior-only robustness; all 21 compare same shortlist.
        pool=sorted(pool,key=lambda p:(-p['quality'],p['id']))[:6]
        first=[vote(r,pool,[],1) for r in ALL_ROLES]
        cnt=Counter(v['action'] for v in first if v['action']!='WAIT')
        top=sorted(cnt,key=lambda k:(-cnt[k],-by[k]['quality'],k))[:2]
        if not top:return dict(status='WAIT',reason='no nomination',opinions=first,alternatives=[])
        second=[vote(r,[by[k] for k in top],[v for v in first if v['role']!=r],2) for r in ALL_ROLES]
        tally=Counter(v['action'] for v in second if v['action']!='WAIT')
        winner=next((k for k,n in tally.most_common() if n>=8 and n>sum(tally.values())/2),None)
        veto=any(v['role'] in ('RISK','RISK_MANAGER') and v['action']=='WAIT' for v in second)
        if winner and call is not None:
            chair=call(dict(task='Independent paper judge; approve only supported fixed plan',allowed_actions=[winner,'WAIT'],
                  evidence={'plan':by[winner],'opinions':second},instructions='No new levels. Cite plan and consider dissent.'))
            if chair.get('action')!=winner or 'plan' not in chair.get('evidence_ids',[]):winner=None
        if veto:winner=None
        return dict(status='JUDGE_PASS' if winner else 'WAIT',winner=by[winner] if winner else None,
                    first=first,opinions=second,tally=dict(tally),alternatives=[by[k] for k in top if k!=winner],
                    risk_veto=veto,mode='MODEL' if call else 'DETERMINISTIC')
    except Exception as e:return dict(status='WAIT',reason='incomplete debate: '+type(e).__name__,opinions=[],alternatives=[])

def prepare_trade(x,t,plan,snap,decision,mode):
    i=x.index.get_loc(t);ref=float(x[4].iloc[i-1]);a=x[[1,2,3,4]].values
    actual=simulate_batch((a[i:min(len(x),i+840)]/ref)[None,:,:],plan)
    if not np.isfinite(actual['net'][0]):raise ValueError('Replay ends before the ticket resolves; extend archive or shorten the decision window')
    fill=bool(actual['filled'][0]);j=int(actual['entry_i'][0]);k=int(actual['exit_i'][0]);price=float(actual['entry'][0]*ref) if fill else None
    # No future outputs exposed to debate: this function is invoked only after plan is frozen.
    return dict(t=t.isoformat(),mode=mode,symbol=decision['symbol'],direction=plan['direction'],plan=plan['id'],tf=plan['tf'],
       entry_type=plan['entry_type'],scenario_mode=plan['mode'],risk_frac=plan['risk_frac'],rr=plan['rr'],quality=plan['quality'],
       filled=fill,entry_time=(t+j*MINUTE).isoformat() if fill else None,exit_time=(t+(k+1)*MINUTE).isoformat() if fill else None,
       entry=price,sl=price*(1-plan['direction']*plan['risk_frac']) if fill else None,
       tp1=price*(1+plan['direction']*plan['risk_frac']) if fill else None,
       tp2=price*(1+plan['direction']*2*plan['risk_frac']) if fill else None,
       tp3=price*(1+plan['direction']*plan['rr']*plan['risk_frac']) if fill else None,
       net=float(actual['net'][0]),reason=str(actual['reason'][0]),scenario=str(actual['scenario'][0]),
       partial1=bool(actual['partial1'][0]),partial2=bool(actual['partial2'][0]),mae_r=float(actual['mae'][0]),
       duration=int(actual['duration'][0]),estimate_minutes=plan['validation']['median_minutes'],
       scenario_advisors=';'.join(v['role'] for v in decision.get('opinions',[]) if v['action'] not in (plan['id'],'WAIT')),
       trigger_advice=('RISK_MANAGER / SKEPTIC' if str(actual['scenario'][0]).startswith('PLAN_B') else 'EXIT_PLANNER / PRICE_ALERTS'),
       aligned=snap['aligned_frames'],direction_qualified=snap['qualified'],judge=decision['status'])

def run_coin(args):
    root,coin,tick,*bounds=args
    start,end=bounds if bounds else (TEST,END)
    x=read_archive(root,coin,end);btc=read_archive(root,'BTC',end);series=rule_series(x,btc,coin,tick)
    results=[];audit=[]
    for day in pd.date_range(start,end-MINUTE,freq='D'):
        # Multiple chronological intraday scans; stop considering new
        # entries after the first simulated filled trade for that coin/day.
        done=False
        for hour in (0,4,8,12,16,20):
            t=day+pd.Timedelta(hours=hour)
            snap=direction_snapshot(series,t);i=x.index.get_loc(t);ref=float(x[4].iloc[i-1])
            plans=[];dec=dict(status='WAIT',reason='direction gate')
            if snap['qualified'] or hour==20:
                paths=history_paths(x,t)
                plans=evaluate_candidates(proposals(snap,ref,tick,window=(24-hour)*60),paths)
                dec=debate(plans,snap)
            dec['symbol']=coin
            trade=None
            if dec['status']=='JUDGE_PASS':
                trade=prepare_trade(x,t,dec['winner'],snap,dec,'COUNCIL')
                results.append(trade)
                if trade['filled']:
                    # Same frozen ticket for independent all-coin shadow.
                    results.append({**trade,'mode':'FORCED_SHADOW'});done=True
            if hour==20 and not done:
                # This comparison deliberately violates the directional gate
                # and never submits a real order. Fixed last-slot fallback.
                market=[p for p in plans if p['entry_type']=='MARKET']
                forced=max(market,key=lambda p:(p['quality'],p['id']))
                results.append(prepare_trade(x,t,forced,snap,dec,'FORCED_SHADOW'));done=True
            else:forced=None
            audit.append(dict(symbol=coin,t=t.isoformat(),prior_quote_volume=float(x[7].iloc[i-1440:i].sum()),
                prior_range_pct=float((x[2].iloc[i-1440:i].max()/x[3].iloc[i-1440:i].min()-1)*100),
                prior_return_pct=float((x[4].iloc[i-1]/x[1].iloc[i-1440]-1)*100),
                direction=snap['direction'],aligned_frames=snap['aligned_frames'],aligned_libraries=snap['aligned_libraries'],
                direction_qualified=snap['qualified'],frame_votes={str(k):f['by_library'] for k,f in snap['frames'].items()},
                candidate_count=len(plans),qualified_count=sum(p['qualified'] for p in plans),
                judge=dec['status'],reason=dec.get('reason'),first=dec.get('first',[]),second=dec.get('opinions',[]),
                plan=dec.get('winner'),alternatives=dec.get('alternatives',[]),forced=forced,
                scenario_protocol={'A':'fixed SL/three TP levels for adaptive plan','B':'after prior close >=1R protect fee breakeven, >=2R trail; adverse after half horizon exits next open','C':'time limit; if limit/stop entry not filled, wait','missing_news':'abstain'}))
            if done:break
    return coin,results,audit

def rank_universe(observations,minimum=20):
    """Three deterministic analysts: liquidity, usable volatility, activity.
    Inputs must represent already-closed prior-day observations, not today's PnL.
    Ranking never certifies that a symbol is safe to trade."""
    x=pd.DataFrame(observations)
    if len(x)<minimum or x.symbol.duplicated().any():raise ValueError('Need at least 20 distinct complete candidate markets')
    if not np.isfinite(x[['prior_quote_volume','prior_range_pct','prior_return_pct']]).all().all() or (x.prior_quote_volume<=0).any():raise ValueError('Invalid prior-day market observations')
    x['liquidity_score']=x.prior_quote_volume.rank(pct=True)
    # Moderate range preference; no claimed spread/market depth evidence.
    x['volatility_score']=(-abs(x.prior_range_pct-3.)).rank(pct=True)
    x['activity_score']=abs(x.prior_return_pct).rank(pct=True)
    x['selection_score']=.5*x.liquidity_score+.3*x.volatility_score+.2*x.activity_score
    return x.sort_values(['selection_score','symbol'],ascending=[False,True]).to_dict('records')

def portfolio(rows,max_positions=3,equity=START,end=END):
    """Superbrain deterministic portfolio budget, chronological simulated fills.
    Preallocate at signal (only known quality); actual outcomes settle at exit.
    Max 3 simultaneous open/reserved tickets, per-trade 0.5% and 1/3 equity
    notional. Drawdown measured on realized wallet; no leverage assumption."""
    wallet=peak=equity;dd=0.;active=[];trades=[];rejected=0
    def settle(until):
        nonlocal wallet,peak,dd,active
        due=sorted([p for p in active if p['release']<=until],key=lambda p:p['release'])
        for p in due:
            wallet+=p['pnl'];peak=max(peak,wallet);dd=max(dd,(peak-wallet)/peak)
            if p['row']['filled']:trades.append({**p['row'],'notional':p['notional'],'pnl_usd':p['pnl'],'wallet':wallet})
        active=[p for p in active if p['release']>until]
    for r in sorted(rows,key=lambda r:(r['t'],-r['quality'],r['symbol'])):
        settle(r['t'])
        if len(active)>=max_positions or any(p['row']['symbol']==r['symbol'] for p in active):rejected+=1;continue
        risk=r['risk_frac']+FEE
        notional=min(wallet*.005/risk,wallet/max_positions,max(0,wallet-sum(p['notional'] for p in active)))
        if notional<=0:rejected+=1;continue
        # Reserve also for unfilled orders through their max wait (known).
        release=r['exit_time'] if r['filled'] else (pd.Timestamp(r['t'])+WAIT[r['tf']]*MINUTE).isoformat()
        active.append(dict(row=r,notional=notional,pnl=notional*r['net'],release=release))
    settle(end.isoformat())
    return dict(start=equity,wallet=wallet,pnl=wallet-equity,return_pct=(wallet/equity-1)*100,
      closed=len(trades),wins=sum(t['pnl_usd']>0 for t in trades),win_rate=sum(t['pnl_usd']>0 for t in trades)/len(trades) if trades else None,
      realized_wallet_drawdown_pct=dd*100,rejected_capacity=rejected,open=len(active)),trades

def run(root,out,workers,start=TEST,end=END):
    if not (TEST <= start < end <= pd.Timestamp('2027-01-01',tz='UTC')) or start != start.normalize() or end != end.normalize():
        raise ValueError('Provide whole UTC days in December 2026, with an exclusive end')

    root=Path(root);out=Path(out);out.mkdir(parents=True,exist_ok=True)
    coins=sorted({p.name.split('USDT-')[0] for p in (root/'minute_daily').glob('*-2026-12-01.zip')})
    if len(coins)<20:raise ValueError('Need at least 20 coins with complete archives')
    ticks=pd.read_csv(root/'orbit/universe100.csv').set_index('symbol').tick
    inputs=[(str(root),coin,float(ticks.get(coin,1e-8)),start,end) for coin in coins]
    rows=[];audit=[]
    with ProcessPoolExecutor(workers) as pool:
        futures={pool.submit(run_coin,a):a[1] for a in inputs}
        for f in as_completed(futures):
            c,r,a=f.result();rows+=r;audit+=a
            print(c,len(r),sum(x['mode']=='COUNCIL' for x in r),flush=True)
    rows.sort(key=lambda r:(r['t'],r['symbol'],r['mode']))
    audit.sort(key=lambda r:(r['t'],-r['prior_quote_volume'],r['symbol']))
    for day in sorted({r['t'][:10] for r in audit}):
        daily=[r for r in audit if r['t'].startswith(day) and r['t'][11:13]=='00']
        rank=rank_universe([{k:r[k] for k in ('symbol','prior_quote_volume','prior_range_pct','prior_return_pct')} for r in daily])
        ranks={r['symbol']:(i,r) for i,r in enumerate(rank,1)}
        for r in audit:
            if r['t'].startswith(day):
                i,v=ranks[r['symbol']];r['universe_rank']=i;r['universe_analysts']={k:v[k] for k in ('liquidity_score','volatility_score','activity_score','selection_score')}
    forced=[r for r in rows if r['mode']=='FORCED_SHADOW'];council=[r for r in rows if r['mode']=='COUNCIL']
    def shadow(rs):
        f=[r for r in rs if r['filled']];v=np.array([r['net'] for r in f])
        return dict(opportunities=len(rs),closed=len(f),wins=int((v>0).sum()),win_rate=float((v>0).mean()) if len(v) else None,
            average_net_pct=float(v.mean()*100) if len(v) else None,fixed_100_notional_independent_pnl=float(v.sum()*100),
            reasons=dict(Counter(r['reason'] for r in rs)),scenario_switches=sum(r['scenario'].startswith('PLAN_B') for r in f))
    p1,tr1=portfolio(forced,end=end);p2,tr2=portfolio(council,end=end)
    report=dict(start=start.isoformat(),end_exclusive=end.isoformat(),coins=coins,days=(end-start).days,
      screened_coin_days=len({(r['symbol'],r['t'][:10]) for r in audit}),scan_count=len(audit),rules_per_tf=92,timeframes=list(TF),rule_evaluations=len(audit)*92*len(TF),
      candidate_models=sum(r['candidate_count'] for r in audit),direction_pass=sum(r['direction_qualified'] for r in audit),
      judge_pass=len(council),forced_shadow=shadow(forced),council_shadow=shadow(council),
      forced_budget_portfolio=p1,council_budget_portfolio=p2,
      limits=['4-hour UTC scans, one filled shadow per coin/day; late mandatory fallback only in forced benchmark; not live universe selection','existing fifty + 12 mentor + 30 video Python hypotheses, not exact Pine executions',
      'deterministic 21-role committee and budget, not actual LLM governance','up to 30 prior days, 10 latest validation, path selection not conditional exact signals; intraday horizon capped at midnight',
      '0.22% modeled round-trip costs; no funding/real depth/liquidation; no actual orders','budget drawdown is realized only; shadow PnL uses independent $100 positions, not a $300 account'])
    (out/'summary.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
    pd.DataFrame(rows).to_csv(out/'trades.csv',index=False)
    pd.DataFrame(tr1+tr2).to_csv(out/'portfolio.csv',index=False)
    with (out/'audit.jsonl').open('w') as f:
        for r in audit:f.write(json.dumps(r,allow_nan=False)+'\n')
    print(json.dumps(report,indent=2),flush=True)

if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--archive',required=True);a.add_argument('--out',default='orbit/fleet65_results');a.add_argument('--workers',type=int,default=5)
    a.add_argument('--start',default=TEST.isoformat());a.add_argument('--end',default=END.isoformat(),help='Exclusive UTC date')
    x=a.parse_args()
    run(x.archive,x.out,x.workers,pd.Timestamp(x.start,tz='UTC') if len(x.start)==10 else pd.Timestamp(x.start).tz_convert('UTC'),pd.Timestamp(x.end,tz='UTC') if len(x.end)==10 else pd.Timestamp(x.end).tz_convert('UTC'))

