"""Whole available 2026 H1 walk-forward of full *rule-simulated* governance.
No API model call, no live trading. The rule transport uses ONLY pre-entry evidence."""
import argparse,heapq,json,sqlite3
from collections import Counter
from pathlib import Path
import numpy as np
import pandas as pd
from orbit import learner65 as L
from orbit import mixer65 as M
from orbit.council65 import Position
from orbit.desk65 import Policy,review,FEE
from orbit.governance65 import trust,record_feedback
from orbit.entry_council65 import ALL_ROLES
from orbit.time_machine65 import load_bars
YEAR={'Q1':('2026-01-01','2026-04-01'),'Q2':('2026-04-01','2026-07-01'),'Q3':('2026-07-01','2026-10-01'),'Q4':('2026-10-01','2026-12-20')}
CUTOFF=pd.Timestamp('2026-12-20T00:00:00Z')
def seed(root):
    btc=M.raw(root,'BTC')[4];ma=btc.rolling(48).mean()
    rows=[];coverage=[]
    for coin in sorted(p.stem for p in Path(root).glob('*.json')):
        a=M.raw(root,coin);o,h,l,c,v=[a[k] for k in (1,2,3,4,7)]
        y=c.loc['2026-01-01':'2026-12-19'].dropna()
        coverage.append(dict(coin=coin,hours=len(y),first=y.index.min().isoformat() if len(y) else None,last=y.index.max().isoformat() if len(y) else None))
        atr=pd.concat([h-l,(h-c.shift()).abs(),(l-c.shift()).abs()],axis=1).max(axis=1,skipna=False).rolling(14).mean()
        hi=h.shift().rolling(24).max();lo=l.shift().rolling(24).min();vol=(v>=500000)&(v>=1.5*v.shift().rolling(24).median())
        short=(h>hi)&(c<hi)&(c<o)&((h-c)>=.65*(h-l))&vol&(btc<=ma).reindex(a.index)
        long=(l<lo)&(c>lo)&(c>o)&((c-l)>=.65*(h-l))&vol&(btc>=ma).reindex(a.index)
        for d,z,edge,extreme in [(-1,short,hi,h),(1,long,lo,l)]:
            for i in np.flatnonzero(z.fillna(False)):
                j=i+1
                if j>=len(a):continue
                t=a.index[j];g=next((g for g,(s,e) in YEAR.items() if pd.Timestamp(s,tz='UTC')<=t<pd.Timestamp(e,tz='UTC')),None)
                if not g:continue
                e=float(o.iloc[j]);s=float(extreme.iloc[i]-d*.15*atr.iloc[i]);risk=d*(e-s);tp=e+d*2.5*risk
                if not np.isfinite([e,s,tp]).all() or e<=0 or d*(e-edge.iloc[i])<=0 or not .004<=risk/e<=.03 or min(s,tp)<=0:continue
                rows.append(dict(coin=coin,t=t,direction=d,entry=e,stop=s,target=tp,group=g))
    return pd.DataFrame(rows),pd.DataFrame(coverage)
def transport(ctx):
    """Rule roles strictly distinguish missing evidence and unfavorable evidence."""
    def call(req):
        ev=req['evidence'];role=req.get('role')
        def reply(a,msg,ids,against='Check risk and missing external data'):
            return dict(action=a,argument=msg,evidence_ids=ids,counterargument=against)
        if role=='SUPERBRAIN':
            ok=ev['max_paper_notional']>=10 and ev['assistant']['recommendation']=='PAPER_RESEARCH_ONLY' and ev['judge']['action']=='APPROVE'
            return reply('APPROVE' if ok else 'REJECT','Paper cap and learner evidence checked',['plan','risk','assistant','judge'],'No independent live liquidity or news feed')
        if role is None:
            yes=[x for x in req['second'] if x['action']=='APPROVE'];no=[x for x in req['second'] if x['action']=='REJECT']
            veto=any(x['role'] in ('RISK','RISK_MANAGER') for x in no)
            a='APPROVE' if len(yes)>=8 and len(yes)>len(no) and not veto and ev.get('learning_advice',{}).get('recommendation')=='PAPER_RESEARCH_ONLY' else 'REJECT'
            winner=max(yes,key=lambda x:(req.get('prior_accountability',{}).get(x['role'],{}).get('correct_shrunk',.5),len(x['evidence_ids'])))['role'] if a=='APPROVE' else 'NONE'
            return dict(reply(a,f'{len(yes)} support {len(no)} oppose, risk veto={veto}',['plan','risk','learning_advice']),winner_role=winner)
        d=ctx['direction'];frames=ev['frames'];risk=ev['risk'];desk=ev['desk_risk']
        def opinion(v,msg,key):return reply('APPROVE' if v>0 else 'REJECT' if v<0 else 'ABSTAIN',msg,[key])
        if role in ('H1','H4','D1'):
            f=frames[{'H1':'1h','H4':'4h','D1':'24h'}[role]]
            return opinion(0 if f is None else d*f['trend'],f'{role} closed timeframe trend','frames')
        if role in ('LONG','SHORT'):
            side=1 if role=='LONG' else -1
            aligned=sum(f is not None and f['trend']==side for f in frames.values())
            return opinion((1 if side==d else -1) if aligned>=2 else 0,f'{aligned} aligned frames for {role}','frames')
        if role in ('SCALPER','NEWS_FLOW','NEWS_MONITOR','FUNDAMENTAL_ANALYST','DISCLOSURES_TRACKER','PRICE_ALERTS'):
            return opinion(0,'Required live or dated external source unavailable','availability')
        if role=='SKEPTIC':
            return opinion(-1 if ctx['flow']<-.25 and ctx['momentum']<0 else 0,'Challenges contradictory flow and momentum','plan')
        if role in ('RISK','RISK_MANAGER'):
            return opinion(1 if risk['net_rr']>=1.5 and desk['status']=='PASS' else -1,'Net payoff and hard risk cap','desk_risk')
        if role=='STRUCTURE':
            return opinion(1 if ctx['variant']=='structure' and ctx['flow']>=0 else 0,'Structure stop, flow check','plan')
        if role=='SCANNER':return opinion(1 if ctx['trigger_match'] else 0,'Original setup direction','plan')
        if role=='ENTRY_TIMER':
            h=frames['1h'];gap=abs(ev['plan']['entry']-ev['last_closed_price'])
            return opinion(1 if h and gap<=.5*h['atr'] else -1,'Entry gap relative to closed ATR','frames')
        if role=='EXIT_PLANNER':return opinion(1 if risk['net_rr']>=1.5 else -1,'Net reward vs risk','risk')
        if role=='TIME_MACHINE':return opinion(1 if ev['simulation']['mean_net_pct']>0 else -1,'Past-only bootstrap mean','simulation')
        if role=='BUDGET_MANAGER':return opinion(1 if desk['status']=='PASS' else -1,'Available paper capacity','desk_risk')
        if role=='ORDER_REVIEW':return opinion(1,'Fixed paper plan validated, no order sent','plan')
        raise ValueError('Unknown role '+str(role))
    return call

def run(rows,archive,margin=False,*,risk_fraction=.01,start_at=None,cutoff=CUTOFF):
    db=sqlite3.connect(':memory:');learner=L.Learner(recent_days=45);equity=300.;active={};queue=[];seq=0;peak=equity;dd=0.
    log=[];trades=[];count=Counter();quarter={g:Counter() for g in YEAR};cache={}
    # Paper-only experiment: preserve prior baseline, reserve 0.04% slippage + 0.02% funding stress.
    # Actual funding and mark-price series are absent; do not represent stress as observed funding.
    extra=.0006 if margin else 0.
    def policy_for(e):
        return Policy(equity=e,risk_fraction=risk_fraction,aggregate_risk_fraction=.03,
                      max_notional_fraction=10.,min_margin=20.,extra_cost_rate=extra) if margin else Policy(equity=e)
    def settle(t):
        nonlocal equity,peak,dd
        while queue and queue[0][0]<=t:
            end,_,coin,r,report=heapq.heappop(queue);pos=active.pop(coin)
            net=r.net-extra*100
            pnl=pos['notional']*net/100;equity+=pnl;peak=max(peak,equity);dd=max(dd,(peak-equity)/peak)
            record_feedback(db,pos['ticket'],report,{'net_R':net/100/(abs(r.entry-r.stop)/r.entry+FEE+extra),'net_pct':net},end.isoformat())
            g=next((g for g,(s,e) in YEAR.items() if pd.Timestamp(s,tz='UTC')<=end<pd.Timestamp(e,tz='UTC')),None)
            if g:quarter[g]['pnl']+=pnl;quarter[g]['closed']+=1;quarter[g]['wins']+=net>0
            trades.append(dict(coin=coin,t=r.t,end=end.isoformat(),direction=r.direction,variant=r.variant,entry=r.entry,stop=r.stop,target=r.target,net=net,pnl=pnl,equity=equity,notional=pos['notional'],exit_reason=r.exit_reason,mfe_R=r.mfe_R,mae_R=r.mae_R,postmortem=r.postmortem,winner=report['governance']['winning_argument']['role']))
    for (t,coin),q in rows.sort_values(['t','coin','variant','direction']).groupby(['t','coin'],sort=True):
        ts=pd.Timestamp(t)
        if ts>=cutoff:break
        settle(ts);learner.advance(ts)
        if start_at is not None and ts<start_at:
            for r in q.itertuples(index=False):learner.register(r)
            continue
        g=q.iloc[0].group;quarter[g]['opportunities']+=1
        options=[]
        for r in q.itertuples(index=False):
            pred=learner.predict(r);aligned=sum(getattr(r,k)>0 for k in ('h1','h4','d1'))
            confirm=(r.flow>=.25 and aligned>=2) if r.direction!=r.origin else (r.flow>=.25 or aligned>=2)
            if pred['effective_n']>=20 and pred['score']>.05 and pred['win']>=.45 and confirm:options.append((r,pred))
        accepted=False;why='LEARNER_WAIT';attempts=[]
        for r,pred in sorted(options,key=lambda x:-x[1]['score']):
            if coin in active:why='PORTFOLIO_OVERLAP';break
            if coin not in cache:cache[coin]=load_bars(archive,coin)
            ctx={k:getattr(r,k) for k in L.FEATURES};ctx.update(direction=r.direction,variant=r.variant)
            advice=dict(symbol=coin,direction=r.direction,asof=ts.isoformat(),variant=r.variant,forecast=pred,recommendation='PAPER_RESEARCH_ONLY',directional_confirmation=True)
            try:report=review(cache[coin],coin,ts,Position.open(r.entry,r.stop,r.target),policy=policy_for(equity),active=list(active.values()),call=transport(ctx),learning=advice,govern_db=db)
            except ValueError as ex:why='DATA_GAP';attempts.append(str(ex));continue
            count['council_candidates']+=1
            attempts.append(dict(variant=r.variant,direction=int(r.direction),status=report['status'],blockers=report['council']['blockers'],governance=report.get('governance',{}).get('auditor',[]),votes=report.get('debate',{}).get('support') if isinstance(report.get('debate'),dict) else None))
            if report['status']!='PAPER_REVIEW_PASS' or report.get('governance',{}).get('state')!='PAPER_APPROVED':
                why='GATE_OR_COUNCIL_WAIT';continue
            amount=report['governance']['allocation'];seq+=1;ticket=str(seq)
            active[coin]=dict(symbol=coin,ticket=ticket,notional=amount,risk_dollars=report['risk']['risk_dollars'])
            if r.status!='OPEN':heapq.heappush(queue,(pd.Timestamp(r.end),seq,coin,r,report))
            accepted=True;why='PAPER_ENTER';count[str(amount)]+=1;quarter[g]['entries']+=1
            break
        count[why]+=1
        log.append(dict(t=t,coin=coin,group=g,decision=why,eligible=len(options),attempts=json.dumps(attempts,default=str)))
        for r in q.itertuples(index=False):learner.register(r)
    settle(cutoff)
    stats=trust(db,cutoff)
    return dict(margin_mode=margin,modeled_extra_cost_rate=extra,start=300,ending_realized=equity,realized_return_pct=(equity/300-1)*100,closed=len(trades),open=len(active),open_symbols=sorted(active),wins=sum(x['net']>0 for x in trades),realized_drawdown_pct=dd*100,counts=dict(count),quarter={g:dict(q) for g,q in quarter.items()},role_scores=stats),pd.DataFrame(trades),pd.DataFrame(log)
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--archive',default='perp');a.add_argument('--reuse',action='store_true');x=a.parse_args()
    L.PERIODS=YEAR
    if x.reuse:r=pd.read_csv('orbit/year65_shadows.csv');coverage=pd.read_csv('orbit/year65_coverage.csv')
    else:
        f,coverage=seed(x.archive);coverage.to_csv('orbit/year65_coverage.csv',index=False);print('coverage',len(coverage),'sweeps',len(f),flush=True)
        r=L.candidates(x.archive,f);r.to_csv('orbit/year65_shadows.csv',index=False)
    print('shadows',len(r),'opportunities',len(r.groupby(['t','coin'])),'coins',r.coin.nunique(),flush=True)
    z,t,l=run(r,x.archive);z.update(shadows=len(r),opportunities=len(r.groupby(['t','coin'])),coins=int(r.coin.nunique()),covered_coins=len(coverage),model='deterministic historical rule roles, not paid model requests')
    t.to_csv('orbit/year65_trades.csv',index=False);l.to_csv('orbit/year65_decisions.csv',index=False)
    Path('orbit/year65_report.json').write_text(json.dumps(z,indent=2,allow_nan=False));print(json.dumps({k:v for k,v in z.items() if k!='role_scores'},indent=2),flush=True)
