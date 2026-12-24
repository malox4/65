"""Offline USD-M portfolio simulator frozen from the verified primary paper replay.
No network, keys, exchange orders or live deployment. Shared quote/exit math from bot.execution.
"""
from collections import Counter, defaultdict
from datetime import datetime, timezone
import math, statistics
import numpy as np
from bot.execution import quote, exit_on_bar
TTL=4*3600
def stamp(t): return datetime.fromtimestamp(t, timezone.utc).isoformat()
def quote_ok(d,m,s,t): return quote(d,m,s,t) is not None
def run_engine(data,plans,events,marks,start,end,fee,slip,maint=.005):
    # Frozen matched original fixed-margin, mark-aware engine with explicit pending orders.
    wallet=peak=300.;dd=0.;ledger=[];orders=[];sk=Counter();active={};pending={};nextslot=[start]*2
    pos_count=peak_slots=occupied2=equity_observations=0;biggest=bigpct=0.;min_room=float('inf')
    i=k=0;n=(end-start)//60
    def finish_order(p,status,bar,extra=None):
        r=dict(id=p['id'],symbol=p['symbol'],side=p['side'],signal_time=p['time'],placed=p['placed'],expiration=p['placed']+TTL,limit=p['limit_price'],outcome=status,event_time=bar)
        if extra:r.update(extra)
        orders.append(r)
    while i<n and (k<len(plans) or active or pending):
        if not active and not pending and k<len(plans):i=max(i,plans[k]['i'])
        bar=start+i*60;obs={}
        def prices(s):
            if s not in obs:
                o,h,l,c,*_=map(float,data[s][i]);m=marks[s][i];real=not math.isnan(float(m[0]));mo,mh,ml,mc=map(float,m) if real else (o,h,l,c)
                obs[s]=((o,h,l,c),(mo,mh,ml,mc),real)
            return obs[s]
        def pool(at,positions):
            unreal=req=ef=0.
            for a in positions:
                d=a['side'];m=prices(a['symbol'])[1];px=m[at] if at in (0,3) else (m[2] if d==1 else m[1])
                unreal+=d*a['qty']*(px-a['fill']);req+=a['qty']*px*maint;ef+=fee*a['qty']*px
            return wallet+unreal-ef,req
        def close(slot,status,px,endtime):
            nonlocal wallet
            a=active.pop(slot);q=a['qty'];gross=a['side']*q*(px-a['fill']);xf=fee*q*px
            pnl=gross-a['entry_fee']-xf+a['funding_usd'];wallet+=gross-xf;nextslot[slot]=endtime+60
            ledger.append(dict(a,status=status,exit_fill=px,exit_fee=xf,closed=endtime,closed_utc=stamp(endtime),pnl_usd=pnl,wallet_after=wallet))
        def cancel_pending(slot,kind,event):
            a=pending.pop(slot);finish_order(a,kind,event);sk[kind]+=1;nextslot[slot]=event+60
        if active:
            eq,req=pool(0,active.values());min_room=min(min_room,eq-req)
            if eq<=req:
                sk['pool_liquidation_event']+=1
                for j in list(active):
                    a=active[j];close(j,'cross_liquidation_proxy',prices(a['symbol'])[1][0]*(1-a['side']*slip),bar+60)
                for j in list(pending):cancel_pending(j,'cancelled_liquidation',bar+60)
        opened=False
        def enter(slot,p,ref,kind):
            nonlocal wallet,pos_count,peak_slots,opened
            d=p['side'];fill=ref if kind=='limit_fill' else ref*(1+d*slip)
            # Cap cash planned stop risk against ORIGINAL immediate market entry of chosen baseline.
            oldfill=p['baseline_mid']*(1+d*slip);oldsf=p['baseline_stop']*(1-d*slip);newsf=p['stop']*(1-d*slip)
            old_r=(d*(oldfill-oldsf)+fee*(oldfill+oldsf))/oldfill
            frozen_sf=p["stop"]*(1-d*slip)
            frozen_r=(d*(oldfill-frozen_sf)+fee*(oldfill+frozen_sf))/oldfill
            old_r=min(old_r,frozen_r)
            risk_r=(d*(fill-newsf)+fee*(fill+newsf))/fill
            if risk_r<=0:return False
            margin=min(20.,20.*old_r/risk_r);notional=margin*20
            if notional<5:sk['below_min_notional']+=1;return False
            eq,_=pool(0,active.values());entryfee=notional*fee
            reserve=sum(20. for j in pending if j!=slot)+sum(a['margin'] for a in active.values())
            if eq+1e-9<reserve+margin+entryfee:sk['insufficient_free_collateral']+=1;return False
            q=notional/fill;risk=notional*risk_r
            assert risk<=400*old_r+1e-7
            wallet-=entryfee;pos_count+=1;opened=True
            a={kk:v for kk,v in p.items() if kk!='i'};a.update(signal_time=p['time'],time=bar,entry_mode=kind,entry_ref=ref,slot=slot,fill=fill,qty=q,notional=notional,margin=margin,entry_fee=entryfee,funding_usd=0.,entry_equity=eq,planned_stop_risk=risk,baseline_risk=400*old_r)
            active[slot]=a;peak_slots=max(peak_slots,len(active))
            return True
        # Existing pending orders expire before this minute's potential touch; fallback uses observable open, never old quote.
        for slot in list(pending):
            a=pending[slot]
            if bar<a['placed']+TTL:continue
            if a['timeout_fallback']:
                ref=prices(a['symbol'])[0][0]
                if quote_ok(a['side'],ref,a['stop'],a['target']) and enter(slot,a,ref,'timeout_market'):
                    pending.pop(slot);finish_order(a,'timeout_market_filled',bar,{'fill_price':active[slot]['fill']});sk['timeout_market_filled']+=1;continue
            cancel_pending(slot,'expired_unfilled',bar)
        # New signal placement: reserve a slot and entire $20 pending margin. No use of this minute high/low.
        while k<len(plans) and plans[k]['i']==i:
            p=plans[k];k+=1;s=p['symbol']
            if any(a['symbol']==s for a in active.values()) or any(a['symbol']==s for a in pending.values()):sk['same_symbol']+=1;continue
            slot=next((j for j in range(2) if j not in active and j not in pending and nextslot[j]<=bar),None)
            if slot is None:sk['slot_busy']+=1;continue
            if p['order_kind']=='limit':
                eq,_=pool(0,active.values());reserved=sum(a['margin'] for a in active.values())+20*len(pending)
                if eq+1e-9<reserved+20+400*fee:sk['insufficient_free_collateral']+=1;continue
                pending[slot]=dict(p,placed=bar);sk['limit_placed']+=1
            else:enter(slot,p,p['mid'],'market')
        # Observe only this closed minute's range, AFTER placement. Same bar after fill forbids optimistic TP.
        for slot in list(pending):
            p=pending[slot];d=p['side'];o,h,l,c=prices(p['symbol'])[0]
            touched=l<=p['limit_price'] if d==1 else h>=p['limit_price']
            take=h>=p['target'] if d==1 else l<=p['target']
            if touched:
                if enter(slot,p,p['limit_price'],'limit_fill'):
                    active[slot]['limit_fill_minute']=bar;pending.pop(slot);finish_order(p,'limit_filled',bar,{'fill_price':active[slot]['fill']});sk['limit_filled']+=1
                else:cancel_pending(slot,'limit_fill_rejected_risk',bar+60)
            elif take:cancel_pending(slot,'target_passed_without_fill',bar+60)
        if active:
            if opened:
                eq_open,_=pool(0,active.values());rs=sum(a['planned_stop_risk'] for a in active.values());biggest=max(biggest,rs)
                if eq_open>0:bigpct=max(bigpct,100*rs/eq_open)
            occupied2+=len(active)==2
            results={};eq_weak=wallet;required=0.
            for slot,a in active.items():
                s,d,q=a['symbol'],a['side'],a['qty'];(o,h,l,c),(mo,mh,ml,mc),real=prices(s)
                sk['mark_proxy_bars']+=not real;equity_observations+=1
                for when,rate,ref in events.get(s,{}).get(bar,()):
                    if when<=max(bar,a['time'])*1000:continue
                    settle=-d*q*(ref or mo)*rate
                    # Unknown ordering within a limit fill minute: charge possible debit; never book uncertain credit.
                    if a.get('limit_fill_minute')==bar and settle>0:sk['uncertain_funding_credit_skipped']+=1;continue
                    a['funding_usd']+=settle;wallet+=settle;eq_weak+=settle
                adverse=ml if d==1 else mh;adverse_pnl=d*q*(adverse-a['fill'])-fee*q*adverse;required+=q*adverse*maint
                ex=exit_on_bar(d,a['stop'],a['target'],o,h,l,c)
                if ex and ex[0]=='target' and a.get('limit_fill_minute')==bar:sk['same_fill_bar_tp_deferred']+=1;ex=None
                if ex:
                    kind,px=ex;px=px/(1-d*.0001)*(1-d*slip);results[slot]=(kind,px)
                    if kind=='stop':adverse_pnl=d*q*(px-a['fill'])-q*px*fee
                    else:adverse_pnl=min(adverse_pnl,d*q*(px-a['fill'])-q*px*fee)
                eq_weak+=adverse_pnl
            min_room=min(min_room,eq_weak-required);dd=max(dd,(peak-eq_weak)/peak)
            if eq_weak<=required:
                sk['pool_liquidation_event']+=1
                for slot in list(active):
                    a=active[slot];d=a['side'];m=prices(a['symbol'])[1]
                    if slot in results and results[slot][0]=='stop':close(slot,'stop',results[slot][1],bar+60)
                    else:close(slot,'cross_liquidation_proxy',(m[2] if d==1 else m[1])*(1-d*slip),bar+60)
                for slot in list(pending):cancel_pending(slot,'cancelled_liquidation',bar+60)
            else:
                for slot,(kind,px) in results.items():close(slot,kind,px,bar+60)
            eod,_=pool(3,active.values());dd=max(dd,(peak-eod)/peak);peak=max(peak,eod)
        assert len(active)+len(pending)<=2 and not(set(active)&set(pending))
        i+=1
    for j in list(pending):cancel_pending(j,'cutoff_unfilled',end)
    if active:
        for slot in list(active):
            a=active[slot];mark=marks[a['symbol']][-1,3]
            if math.isnan(float(mark)):mark=data[a['symbol']][-1,3];sk['cutoff_mark_proxy']+=1
            close(slot,'cutoff_mark',float(mark)*(1-a['side']*slip),end)
    assert math.isclose(sum(a['pnl_usd'] for a in ledger),wallet-300,abs_tol=1e-7)
    assert len(ledger)==pos_count and len({a['id'] for a in ledger})==pos_count
    for slot in range(2):
        rr=[a for a in ledger if a['slot']==slot];assert all(a['closed']<b['time'] for a,b in zip(rr,rr[1:]))
    c=[a for a in ledger if a['status']!='cutoff_mark'];wins=[a['pnl_usd'] for a in c if a['pnl_usd']>0];loss=[a['pnl_usd'] for a in c if a['pnl_usd']<0]
    bal=pk=300.;rd=0;groups=defaultdict(float)
    for a in ledger:groups[a['closed']]+=a['pnl_usd']
    for t,v in sorted(groups.items()):bal+=v;pk=max(pk,bal);rd=max(rd,(pk-bal)/pk*100)
    avg=lambda a:float(statistics.mean(a)) if a else None
    ss=dict(balance=wallet,net=wallet-300,dd=100*dd,realized_dd=rd,closed=len(c),cutoff=len(ledger)-len(c),wins=len(wins),win_pct=100*len(wins)/len(c) if c else None,stops=sum(a['status']=='stop' for a in c),targets=sum(a['status']=='target' for a in c),worst_trade=min((a['pnl_usd'] for a in ledger),default=None),avg_stop_pnl=avg([a['pnl_usd'] for a in c if a['status']=='stop']),avg_win=avg(wins),avg_loss=avg(loss),avg_plan_risk=avg([a['planned_stop_risk'] for a in ledger]),fees=sum(a['entry_fee']+a['exit_fee'] for a in ledger),funding=sum(a['funding_usd'] for a in ledger),max_combined_planned_stop_usd=biggest,max_combined_planned_stop_pct_of_equity_at_open=bigpct,peak_slots=peak_slots,hours_two_open=occupied2/60,mark_bars=equity_observations,min_estimated_cross_buffer=min_room if np.isfinite(min_room) else None,checks=dict(sk),executed_limit=sum(a['entry_mode']=='limit_fill' for a in ledger),executed_fallback=sum(a['entry_mode']=='timeout_market' for a in ledger),downsized=sum(a['margin']<20-1e-9 for a in ledger),margin_avg=avg([a['margin'] for a in ledger]),margin_min=min((a['margin'] for a in ledger),default=None))
    return ss,ledger,orders
