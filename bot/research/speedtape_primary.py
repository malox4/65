"""Default frozen paper/research profile; never calls an exchange or the live bot.

Run: python -m bot.research.speedtape_primary --data-dir /path/to/prepared/data --verify
Use --rebuild-upstream to regenerate the ABC+AMD+OB+strong-D1 candidate stream.
"""
from __future__ import annotations
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
import argparse
import csv
import hashlib
import json
import math
import numpy as np
from numpy.lib.stride_tricks import sliding_window_view
from bot.execution import quote
from bot.research.speedtape_primary_engine import run_engine
from bot.research.speedtape_primary_upstream import W, PRE, S, SYMS, sec, stamp, rebuild_upstream

ROOT=Path(__file__).resolve().parents[2]
DEFAULT=ROOT/"research_profiles"/"default.json"
def read_json(p): return json.loads(Path(p).read_text())
def selected_profile():
    rel=read_json(DEFAULT)
    if rel.get("id")!="fleet65-speedtape-h1-veto-paper-v1" or rel.get("execution")!="paper_only":
        raise ValueError("Unexpected default paper profile")
    return DEFAULT.parent/rel["profile"]
PROFILE_PATH=selected_profile()
PROFILE=read_json(PROFILE_PATH)
PROFILE_DIR=PROFILE_PATH.parent
def sha256(path):
    h=hashlib.sha256()
    with Path(path).open("rb") as f:
        for b in iter(lambda:f.read(1<<20),b""): h.update(b)
    return h.hexdigest()
def verify_data(data,include_daily=False):
    manifest=read_json(PROFILE_DIR/"input_manifest.json")
    for item in manifest["normalized_inputs"]:
        if item["role"]=="daily" and not include_daily:continue
        p=Path(data)/item["path"]
        if not p.is_file() or sha256(p)!=item["sha256"]:
            raise ValueError(f"Pinned input missing/mismatch: {item['path']}")
    for filename,key in (("frozen_pre_fib_plans.json","frozen_pre_fib_sha256"),("expected_selected_plans.json","expected_selected_sha256"),("expected_results.json","expected_results_sha256")):
        if sha256(PROFILE_DIR/filename)!=manifest[key]:raise ValueError(f"Pinned regression fixture mismatch: {filename}")
    if sha256(ROOT/PROFILE["source_speedtape_pine"])!=PROFILE["source_pine_sha256"]:raise ValueError("Source Pine mismatch")
def quote_ok(d,m,s,t):return quote(d,m,s,t) is not None
def anchor(p,x,tf):
    d=p['side'];sig=p['time']-60;known=(p['time']-W)//60;end=((sig-W)//(tf*60))*tf;age=64 if tf==15 else 48
    start=max(0,end-(age+18)*tf);ar=x[start:end].reshape(-1,tf,x.shape[1]);n=len(ar)
    h=ar[:,:,1].max(axis=1);l=ar[:,:,2].min(axis=1);c=ar[:,-1,3];prev=np.roll(c,1);prev[0]=c[0]
    tr=np.maximum(h-l,np.maximum(abs(h-prev),abs(l-prev)))
    piv=[]
    for j in range(max(2,n-age),n-2):
        if np.all(h[j]>np.r_[h[j-2:j],h[j+1:j+3]]):piv.append((j,-1,float(h[j])))
        if np.all(l[j]<np.r_[l[j-2:j],l[j+1:j+3]]):piv.append((j,1,float(l[j])))
    for j,kind,B in reversed(piv):
        if kind!=-d or j<14:continue
        prevp=[q for q in piv if q[0]<j and q[1]==d]
        if not prevp:continue
        i,_,A=prevp[-1];dist=d*(B-A)
        atr=float(tr[j-14:j].mean())
        if not atr>0 or dist<1.5*atr:continue
        if d==1 and (A>min(l[i:j+1]) or B<max(h[i:j+1])):continue
        if d==-1 and (A<max(h[i:j+1]) or B>min(l[i:j+1])):continue
        # Need a genuine higher high / lower low than the earlier same-type pivot; prior terminal exists.
        earlier=[q for q in piv if q[0]<i and q[1]==-d]
        if not earlier or d*(B-earlier[-1][2])<=0:continue
        after=start+(j+3)*tf;confirm=W+after*60;assert confirm<=sig
        xx=x[after:known];postlo=float(xx[:,2].min()) if len(xx) else p['mid'];posthi=float(xx[:,1].max()) if len(xx) else p['mid']
        # Impulse origin not broken after its terminal point through the modeled order time.
        xx2=x[start+(j+1)*tf:known]
        if len(xx2):
            if d==1 and xx2[:,2].min()<=A:continue
            if d==-1 and xx2[:,1].max()>=A:continue
        if d*(p['mid']-A)<=0:continue
        return dict(tf=tf,side=d,A=A,B=B,range=dist,atr=atr,origin_ts=W+(start+(i+1)*tf)*60,terminal_ts=W+(start+(j+1)*tf)*60,confirmed_ts=confirm,confirmed_utc=stamp(confirm),prior_terminal=earlier[-1][2],post_low=postlo,post_high=posthi)
    return None

def fib_plan(p,x):
    """Exactly the selected 1.618 + risk-equivalent structural stop combination.
    Stop validated with old target first, then new target with resulting stop.
    """
    a=anchor(p,x,15);d=p["side"];m=p["mid"];s=p["stop"];t=p["target"];base_s=s;base_t=t;R=d*(m-s)
    out=dict(p,baseline_stop=base_s,baseline_target=base_t,baseline_mid=m,order_kind="market",limit_price=None,timeout_fallback=False,entry_fib=None,target_fib=None,stop_fib=None,fib_anchor=a)
    if a is None:return out
    sl=a["A"]-d*.1*a["atr"]
    if abs(sl-base_s)>1e-8*m and quote_ok(d,m,sl,t):
        s=float(sl);out.update(stop=s,stop_fib=1.0,stop_source="FIB_15m_origin")
    level=a["A"]+d*1.618*a["range"];target=level-d*.05*a["atr"]
    untouched=(a["post_high"]<level if d==1 else a["post_low"]>level)
    if untouched and d*(target-m)>0 and d*(target-m)<=3*R and quote_ok(d,m,s,target) and abs(target-base_t)>1e-8*m:
        out.update(target=float(target),target_fib=1.618,target_source="FIB_15m_extension_1.618")
    assert quote_ok(d,m,out["stop"],out["target"])
    return out

def active_sessions(signal_ts):
    result=[]
    for n,z,lo,hi in (("Tokyo","Asia/Tokyo",9,18),("London","Europe/London",8,17),("NewYork","America/New_York",8,17)):
        local=datetime.fromtimestamp(signal_ts,timezone.utc).astimezone(ZoneInfo(z))
        if lo<=local.hour<hi:result.append(n)
    return result

def speed_state_h1(x,tick):
    """Exact default 65 SpeedTape side-memory from closed H1 bars.
    Its name is not exchange tick count: this Pine uses base volume / candle range.
    Signal bar plus five subsequent closed H1 bars are fresh; zero means WAIT.
    """
    n=len(x)//60
    if n<20:return np.zeros(n,dtype=np.int8)
    a=x[:n*60].reshape(n,60,6)
    o,h,l,c,v=a[:,0,0],a[:,:,1].max(axis=1),a[:,:,2].min(axis=1),a[:,-1,3],a[:,:,4].sum(axis=1)
    rng=np.maximum(h-l,tick);density=v/rng
    sma=np.full(n,np.nan);ds=sma.copy()
    sma[19:]=sliding_window_view(v,20).mean(axis=1)
    ds[19:]=sliding_window_view(density,20).mean(axis=1)
    upper=100*(h-np.maximum(o,c))/rng;lower=100*(np.minimum(o,c)-l)/rng
    active=(density>1.5*ds)|(v>1.3*sma)
    long=active&(lower>=30)&(c>(h+l)/2)
    short=active&(upper>=30)&(c<(h+l)/2)
    # ATR starts at bar 13; SMA20 already requires >=19. Positive wick/body geometry makes SL risk >0.
    last=-100;side=0;out=np.zeros(n,dtype=np.int8)
    for j in range(n):
        if long[j]:last=j;side=1
        elif short[j]:last=j;side=-1
        if j-last<=5:out[j]=side
    return out

def last_closed_h1(state,signal_ts):
    index=(signal_ts-W)//3600-1
    if index<0 or index>=len(state):return 0
    return int(state[index])

def select_primary(pre_fib,trade):
    """Select the primary paper plans; no orders and no live side effects."""
    ticks=PROFILE["tick_floors_from_warmup"]
    if set(trade)!=set(SYMS):raise ValueError("Unexpected profile universe")
    states={s:speed_state_h1(trade[s],ticks[s]) for s in SYMS}
    accepted=[];denied=[];session_pass=0
    last=(0,"")
    for p in pre_fib:
        if p["time"]<last[0] or p["symbol"] not in states or p["time"]%900!=60:
            raise ValueError("Invalid or unsorted pre-Fib candidate")
        last=(p["time"],p["id"])
        sig=p["time"]-60
        sess=active_sessions(sig)
        if not sess:
            denied.append({"id":p["id"],"reason":"outside_active_sessions"})
            continue
        session_pass+=1
        side=last_closed_h1(states[p["symbol"]],sig)
        if side==-p["side"]:
            denied.append({"id":p["id"],"reason":"opposite_fresh_65_speedtape_h1"})
            continue
        q=fib_plan(p,trade[p["symbol"]])
        q.update(primary_profile=PROFILE["id"],active_sessions=sess,speedtape_h1_side=side)
        accepted.append(q)
    return accepted,{"pre_fib":len(pre_fib),"session_pass":session_pass,"accepted":len(accepted),"denied":denied}

def load_arrays(data,end,verify,include_daily):
    data=Path(data);trade={};marks={};daily={}
    for s in SYMS:
        x=np.load(data/f"klines_{s}.npy",mmap_mode="r",allow_pickle=False)
        y=np.load(data/f"marks_{s}.npy",mmap_mode="r",allow_pickle=False)
        if x.ndim!=2 or x.shape[1]!=6 or len(x)<(end-W)//60 or y.ndim!=2 or y.shape[1]!=4 or len(y)<(end-S)//60:
            raise ValueError(f"Incomplete arrays: {s}")
        # Prepared arrays must cover all minutes consecutively from profile epoch, no future candles used.
        trade[s]=x[:(end-W)//60];marks[s]=y[:(end-S)//60]
        if not verify:
            for block in (trade[s][:,:4],marks[s]):
                if not np.isfinite(block).all() or (block<=0).any() or np.any(block[:,1]<block[:,[0,2,3]].max(axis=1)) or np.any(block[:,2]>block[:,[0,1,3]].min(axis=1)):
                    raise ValueError(f"Nonfinite or malformed OHLC: {s}")
            if not np.isfinite(trade[s][:,4:]).all() or np.any(trade[s][:,4:]<0):
                raise ValueError(f"Malformed volume: {s}")
        if include_daily:
            a=np.load(data/"trend-daily"/f"{s}.npy",allow_pickle=False)
            a=a[a[:,0]+86400<=end]
            if a.shape[1]!=7 or len(a)<100 or not np.array_equal(a[:,0],np.arange(PRE,a[-1,0]+86400,86400)):
                raise ValueError(f"Daily continuity mismatch: {s}")
            daily[s]=a
    return trade,marks,daily

def replay(data,trade,marks,plans,start,end,mode):
    if start<S or end<=start or mode not in ("base","stress"):raise ValueError("invalid replay interval")
    x={s:trade[s][(start-W)//60:(end-W)//60] for s in SYMS}
    y={s:marks[s][(start-S)//60:(end-S)//60] for s in SYMS}
    f=defaultdict(lambda:defaultdict(list))
    with (Path(data)/"funding.csv").open() as fp:
        for a in csv.DictReader(fp):
            ms=int(a["funding_time_ms"]);bar=(ms-1)//60000*60
            if start<=bar<end:f[a["symbol"]][bar].append((ms,float(a["funding_rate"]),float(a["mark_price"])))
    fee,slip={"base":(.0004,.0001),"stress":(.0008,.0002)}[mode]
    selected=[dict(p,i=(p["time"]-start)//60) for p in plans if start<=p["time"]<end]
    if any(p["order_kind"]!="market" for p in selected):raise ValueError("Primary uses only market-modeled paper entries")
    summary,trades,orders=run_engine(x,selected,f,y,start,end,fee,slip)
    assert not orders
    return summary,trades

def check_fixture(pre_fib,plans):
    old=read_json(PROFILE_DIR/"frozen_pre_fib_plans.json")
    assert len(pre_fib)==391 and [p["id"] for p in pre_fib]==[p["id"] for p in old]
    for p,q in zip(pre_fib,old):
        for key in ("time","side","symbol","mid","stop","target","original_order"):
            assert p[key]==q[key],(p["id"],key)
    expected=read_json(PROFILE_DIR/"expected_selected_plans.json")
    assert len(plans)==len(expected)==275
    for p,q in zip(plans,expected):
        for key in ("id","time","symbol","side","mid","stop","target","baseline_stop","baseline_target","fib_anchor"):
            assert p[key]==q[key],(p["id"],key)

def check_replay(case,summary,trades):
    exp=read_json(PROFILE_DIR/"expected_results.json")[case]
    for n in ("balance","dd","fees","funding"):
        assert abs(summary[n]-exp["summary"][n])<1e-7,(case,n,summary[n],exp["summary"][n])
    for n in ("closed","wins","cutoff","stops","targets"):
        assert summary[n]==exp["summary"][n]
    assert len(trades)==len(exp["trades"])
    for a,b in zip(trades,exp["trades"]):
        for k in ("id","time","closed","status","fill","stop","target"):
            assert a[k]==b[k],(case,k,a["id"])
        for k in ("pnl_usd","margin","planned_stop_risk","exit_fill","entry_fee","exit_fee","funding_usd"):
            assert abs(a[k]-b[k])<1e-8,(case,k,a["id"])

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir",required=True,type=Path)
    parser.add_argument("--output-dir",type=Path,required=True)
    parser.add_argument("--rebuild-upstream",action="store_true")
    parser.add_argument("--verify",action="store_true",help="Verify pinned official normalized inputs, then all 6 exact original portfolio results")
    parser.add_argument("--start",default="2025-12-20");parser.add_argument("--end",default="2026-12-20")
    args=parser.parse_args();s,e=sec(args.start),sec(args.end)
    if not __debug__:parser.error("Run without -O so causal/risk assertions remain active")
    if args.verify and (s!=S or e!=sec("2026-12-20")):parser.error("--verify requires the historical frozen dates")
    if (s!=S or e!=sec("2026-12-20")) and not args.rebuild_upstream:parser.error("New periods require --rebuild-upstream and complete supplied data")
    if args.verify:verify_data(args.data_dir,args.rebuild_upstream)
    trade,marks,daily=load_arrays(args.data_dir,e,args.verify,args.rebuild_upstream)
    if args.rebuild_upstream:pre,diag=rebuild_upstream(trade,daily,s,e)
    else:pre=read_json(PROFILE_DIR/"frozen_pre_fib_plans.json");diag={"candidate_source":"frozen fixture"}
    plans,counts=select_primary(pre,trade)
    if args.verify:check_fixture(pre,plans)
    args.output_dir.mkdir(parents=True,exist_ok=False)
    (args.output_dir/"selected_plans.json").write_text(json.dumps(plans,allow_nan=False))
    (args.output_dir/"selection.json").write_text(json.dumps(dict(counts,**diag),indent=1,allow_nan=False))
    intervals=[("year",s,e),("early",s,sec("2026-09-20")),("last",sec("2026-09-20"),e)] if args.verify else [("period",s,e)]
    result={}
    for part,a,b in intervals:
        for mode in ("base","stress"):
            summary,trades=replay(args.data_dir,trade,marks,plans,a,b,mode)
            case=f"{part}-{mode}"
            if args.verify:check_replay(case,summary,trades)
            result[case]=summary
            (args.output_dir/f"ledger_{case}.json").write_text(json.dumps(trades,allow_nan=False))
            print(case,round(summary["balance"],2),summary["closed"],summary["wins"],round(summary["dd"],4),flush=True)
    (args.output_dir/"summary.json").write_text(json.dumps(dict(profile=PROFILE["id"],verified=args.verify,selection=counts,results=result),indent=1,allow_nan=False))
    print("PRIMARY PAPER PROFILE ONLY — no orders sent.",flush=True)
if __name__=="__main__":main()
