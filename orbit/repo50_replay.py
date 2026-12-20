"""All fifty repository basket channels, H1 paper comparison, 21-role council.
M15 rules are adapted to H1; period counts remain bars, not literal minutes.
No live order/API/model calls. All learner outcomes are revealed at exit only.
"""
import json,heapq,sqlite3
from pathlib import Path
from collections import Counter,defaultdict
import numpy as np,pandas as pd
from orbit.repo50_channels import fifty
from orbit.mixer65 import raw
from orbit.council65 import Position,features,track,H
from orbit.desk65 import Policy,risk,review
from orbit import year65
from orbit.governance65 import record_feedback,trust
from orbit.december65 import START,END

FAMILIES={
 'structure':'trend_pullback order_block sweep_fvg squeeze bos_retest choch range_retest ob_inside liq_ob old_OB old_CHoCH SweepBOS',
 'figures':'double head_shoulders flag triangle',
 'reaction':'volume_reversal brake DR tape matic engulf pinbar failed_break',
 'trend':'ultra buy_sell_v1 momentum_1h trend_flow EMA2050 orbit_momentum orbit_breakout orbit_volatility donchian',
 'flow':'flow_break absorption volume_shock relative_reversal',
 'mean':'vwap_reclaim rsi_divergence bb_return rsi_exit orbit_revert',
 'relative':'btc_divergence beta_lag residual_revert',
 'session':'sessions_margin',
}
DERIVED={'repo_3_bars3','ten_3_bars3','families_2','families_3'}
def votes_at(r,i):
    return {k:int(v[i]) for k,v in r.items() if v[i]}
def groups(v):
    return {k:int(np.sign(sum(v.get(j,0) for j in keys.split()))) for k,keys in FAMILIES.items()}
def load_universe(data_start='2026-09-01',candidate_start='2026-11-01',start_at=START,end_at=END):
    btc=raw('perp','BTC').loc[data_start:]; btc_regime=np.sign((btc[4]/btc[4].rolling(48).mean()-1).where(lambda x:abs(x)>.005,0));ticks=pd.read_csv('orbit/universe100.csv').set_index('symbol').tick.to_dict()
    rows=[];covers={};cache={};counts=Counter()
    for p in sorted(Path('perp').glob('*.json')):
        s=p.stem; x=raw('perp',s).loc[data_start:]
        # Do not fill or bridge missing bars. Use last contiguous suffix aligned with BTC.
        b=btc.reindex(x.index);valid=np.isfinite(x[[1,2,3,4,5,7,10]]).all(axis=1)&np.isfinite(b[[1,2,3,4,5,7]]).all(axis=1)
        bad=np.flatnonzero(~valid.to_numpy()); j=int(bad[-1]+1) if len(bad) else 0
        x=x.iloc[j:];b=b.iloc[j:]
        if len(x)<500:continue
        def arr(z):return np.column_stack([z.index.asi8//10**9,z[[1,2,3,4,5,7]].values])
        a=arr(x);ba=arr(b); delta=2*x[10].to_numpy()/np.maximum(x[7].to_numpy(),1e-12)-1
        tick=float(ticks.get(s,1e-8));r,A=fifty(a,tick,s,ba,delta)
        covers[s]=len(x);b=x[[1,2,3,4]].rename(columns={1:'open',2:'high',3:'low',4:'close'});f=features(b);cache[s]=(b,f)
        ts=x.index; o,h,l,c=a[:,1:5].T; regimes=btc_regime.reindex(ts).fillna(0).astype(int).to_numpy()
        candidate_begin=pd.Timestamp(candidate_start,tz='UTC')
        for i in range(300,len(a)-1):
            t=ts[i+1]
            if t<candidate_begin or t>=end_at:continue
            v=votes_at(r,i);g=groups(v)
            if t>=start_at:counts.update(v.keys())
            d=int(np.sign(sum(g.values())))
            if d==0 or sum(x==d for x in g.values())<2:continue
            e=o[i+1];stop=e-d*max(.004*e,1.2*A[i]);target=e+d*2.5*abs(e-stop)
            if not np.isfinite([e,stop,target]).all() or stop<=0 or target<=0:continue
            p=Position.open(e,stop,target)
            # fixed shadow outcome solely to train assistant; no future labels before exit
            sl=np.flatnonzero((l[i+1:]<=stop) if d==1 else (h[i+1:]>=stop))
            tp=np.flatnonzero((h[i+1:]>=target) if d==1 else (l[i+1:]<=target))
            k=min(sl[0] if len(sl) else len(a),tp[0] if len(tp) else len(a))
            if k<len(a)-i-1:
                idx=i+1+k; is_sl=len(sl)>0 and sl[0]==k
                fill=(min(stop,o[idx]) if d==1 else max(stop,o[idx])) if is_sl else target
                end=ts[idx]+H;net=d*(fill/e-1)-.0022;R=net/(abs(stop-e)/e+.0022)
            else:end=None;R=None
            rows.append(dict(t=t,coin=s,d=d,entry=e,stop=stop,target=target,votes=v,groups=g,shadow_end=end,R=R,flow=float(delta[i]),regime=int(regimes[i])))
        if len(covers)%20==0:print('scanned',len(covers),flush=True)
    return rows,cache,covers,counts

def run(rows,cache,adaptive=False,retained_knowledge=None,retained_mode="frozen",start_at=START,end_at=END,save_decisions=True):
    equity=peak=300.;dd=0.;active={};queue=[];labels=[];learn=defaultdict(list);seq=0
    db=sqlite3.connect(':memory:');trades=[];decisions=[];c=Counter()
    from orbit.coin_learning65 import CoinMemory
    memory=CoinMemory();seen_coins=set()
    def settle(t):
        nonlocal equity,peak,dd
        while labels and labels[0][0]<=t:
            end,_,rr=heapq.heappop(labels)
            if adaptive:memory.close_shadow((rr['coin'],rr['d']),rr['R'],end)
            for k in rr['groups']:
                if rr['groups'][k]==rr['d']:learn[k].append(rr['R'])
        while queue and queue[0][0]<=t:
            end,_,r,z,report=heapq.heappop(queue);a=active.pop(r['coin'])
            net=z['net_pct']-.06;pnl=a['notional']*net/100;equity+=pnl;peak=max(peak,equity);dd=max(dd,(peak-equity)/peak)
            rr=net/100/(abs(r['stop']-r['entry'])/r['entry']+.0022)
            record_feedback(db,a['ticket'],report,{'net_R':rr,'net_pct':net},end.isoformat())
            if adaptive:memory.close_actual((r['coin'],r['d']),rr,end)
            trades.append({**{k:r[k] for k in ('coin','d','entry','stop','target','votes','groups')},'t':r['t'].isoformat(),'end':end.isoformat(),'pnl':pnl,'equity':equity,'notional':a['notional'],'status':z['status'],'changes':z['changes']})
    for seq,r in enumerate(sorted(rows,key=lambda r:(r['t'],r['coin']))):
        t=r['t'];settle(t)
        if r['shadow_end'] is not None and (not adaptive or memory.begin((r['coin'],r['d']))):heapq.heappush(labels,(r['shadow_end'],seq,r))
        elif adaptive and r['shadow_end'] is None:memory.begin((r['coin'],r['d']))
        if t<start_at:continue
        c['candidates']+=1
        key=(r['coin'],r['d']);seen_coins.add(key)
        coin_state=memory.assess(key,t) if adaptive else {'status':'PASS','n':0,'score':0.}
        if retained_knowledge is not None:
            # Deliberately retrospective: frozen end-of-period prior, not an OOS test.
            # No duplicated historical labels. Fresh trade loss pauses still apply.
            prior=retained_knowledge.get(f'{key[0]}:{key[1]}',{})
            fresh=coin_state
            if retained_mode=='frozen':
                status=('RETAINED_EXCLUDE' if prior.get('status')!='PASS' else
                        'COIN_PAUSE' if fresh['status']=='COIN_PAUSE' else 'PASS')
            elif retained_mode=='annual_regime':
                regime_prior=retained_knowledge.get(f'{key[0]}:{key[1]}:{r["regime"]}',{})
                prior=regime_prior if regime_prior.get('status')=='PASS' else prior
                status=('RETAINED_EXCLUDE' if prior.get('status')!='PASS' else
                        'COIN_PAUSE' if fresh['status']=='COIN_PAUSE' else 'PASS')
            elif retained_mode=='feedback':
                # A losing prior execution is evidence only when prior coin history is also weak.
                blocked=(prior.get('actual_n',0)>0 and prior.get('actual_R',0)<0
                         and prior.get('status')!='PASS')
                status='RETAINED_LOSS_EXCLUDE' if blocked else fresh['status']
            else:raise ValueError('Unknown learned replay mode')
            coin_state={**prior,'status':status,'retrospective_prior':True,'current_replay':fresh}
        d=r['d'];son=[k for k,v in r['groups'].items() if v==d];opp=[k for k,v in r['groups'].items() if v==-d]
        hist=[learn[k][-150:] for k in son if len(learn[k])>=20]
        # Equal family weighting, conservative shrink; not a calibrated probability.
        means=[np.mean(a) for a in hist]; wins=[np.mean(np.array(a)>0) for a in hist]
        n=min([len(a) for a in hist],default=0);mu=float(np.mean(means)) if means else -1.;win=float(np.mean(wins)) if wins else 0.
        score=mu*n/(n+20)-.10
        pred={'effective_n':n,'score':score,'win':win,'mean_R':mu}
        why='LEARNER_WAIT';p=Position.open(r['entry'],r['stop'],r['target'])
        pol=Policy(equity=equity,risk_fraction=.02,aggregate_risk_fraction=.03,max_notional_fraction=10,min_margin=20,extra_cost_rate=.0006)
        if r['coin'] in active:why='OVERLAP'
        elif coin_state['status']!='PASS':why=coin_state['status']
        elif equity>0 and n>=20 and score>.05 and win>=.35 and len(son)>len(opp):
            sizing=risk(p,pol,list(active.values()))
            if sizing['status']!='PASS':why='RISK_WAIT'
            else:
                b,f=cache[r['coin']]
                advice=dict(symbol=r['coin'],direction=d,asof=t.isoformat(),variant='repo50',forecast=pred,recommendation='PAPER_RESEARCH_ONLY',directional_confirmation=True,coin_learning=coin_state)
                ctx=dict(direction=d,variant='structure',trigger_match=1,flow=d*r['flow'],momentum=0)
                orig=year65.transport(ctx)
                def call(req):
                    role=req.get('role');v=req['evidence'].get('strategy_votes',{})
                    if role in ('SCANNER','STRUCTURE','LONG','SHORT','SKEPTIC'):
                        if role=='SCANNER':a=1 if len(son)>=2 else -1
                        elif role=='STRUCTURE':a=d*r['groups']['structure']
                        elif role=='LONG':a=(1 if d==1 else -1) if sum(x==1 for x in r['groups'].values())>=2 else 0
                        elif role=='SHORT':a=(1 if d==-1 else -1) if sum(x==-1 for x in r['groups'].values())>=2 else 0
                        else:a=-1 if len(opp)>=2 else 0
                        return dict(action='APPROVE' if a>0 else 'REJECT' if a<0 else 'ABSTAIN',argument=f'{role}: supports {son}, opposes {opp}',evidence_ids=['strategy_votes'],counterargument='Correlated rules are not independent; weigh opposing families and fees.')
                    return orig(req)
                try:
                    report=review(b,r['coin'],t,p,policy=pol,active=list(active.values()),call=call,learning=advice,govern_db=db,strategy_votes={'channels':r['votes'],'families':r['groups'],'coin_learning':coin_state})
                except ValueError:why='DATA_WAIT'
                else:
                    c['council_review']+=1
                    if report['status']=='PAPER_REVIEW_PASS' and report.get('governance',{}).get('state')=='PAPER_APPROVED':
                        amount=report['governance']['allocation'];active[r['coin']]=dict(symbol=r['coin'],ticket=str(seq),notional=amount,risk_dollars=report['risk']['risk_dollars'])
                        z=track(b,f,t,p,'council',until=end_at,logs=False)
                        if z['status']!='OPEN':heapq.heappush(queue,(pd.Timestamp(z['asof']),seq,r,z,report))
                        why='ENTER'
                    else:why='COUNCIL_WAIT'
        c[why]+=1
        if save_decisions:decisions.append(dict(t=t.isoformat(),coin=r['coin'],direction=d,decision=why,score=score,coin_learning=json.dumps(coin_state),votes=json.dumps(r['votes']),families=json.dumps(r['groups'])))
    settle(end_at)
    return dict(start=300,ending_realized=equity,pnl=equity-300,return_pct=(equity/300-1)*100,drawdown_pct=dd*100,closed=len(trades),wins=sum(x['pnl']>0 for x in trades),open=len(active),counts=dict(c),role_scores=trust(db,end_at),adaptive=adaptive,retrospective=retained_knowledge is not None,retained_mode=retained_mode if retained_knowledge is not None else None,coin_status={f'{k[0]}:{k[1]}':memory.assess(k,end_at) for k in sorted(seen_coins)} if adaptive else {}),trades,decisions

if __name__=='__main__':
    import argparse
    ap=argparse.ArgumentParser();ap.add_argument('--adaptive',action='store_true');args=ap.parse_args()
    rows,cache,covers,counts=load_universe()
    print('channels',len(counts),'symbols',len(covers),'dec candidates',sum(r['t']>=START for r in rows),flush=True)
    result,trades,decisions=run(rows,cache,adaptive=args.adaptive)
    result.update(channel_count=50,active_channels=len(counts),signal_counts=dict(counts),symbols=len(covers),start_utc=str(START),end_utc=str(END),mode='H1 adaptation of original repository M15 50 basket channels with deterministic 21-role desk',news=False,minute=False,daily_limit=None)
    result['win_rate']=100*result['wins']/result['closed'] if result['closed'] else None
    result['profit_factor']=sum(x['pnl'] for x in trades if x['pnl']>0)/-sum(x['pnl'] for x in trades if x['pnl']<0) if any(x['pnl']<0 for x in trades) else None
    prefix='orbit/repo50_adaptive' if args.adaptive else 'orbit/repo50'
    Path(prefix+'_report.json').write_text(json.dumps(result,indent=2));pd.DataFrame(trades).to_csv(prefix+'_trades.csv',index=False);pd.DataFrame(decisions).to_csv(prefix+'_decisions.csv',index=False)
    print(json.dumps({k:v for k,v in result.items() if k not in ('role_scores','signal_counts','coin_status')},indent=2),flush=True)
