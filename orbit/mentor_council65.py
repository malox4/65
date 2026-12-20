"""Six source-inspired research roles. Optional, paper-only, fail closed.
A channel is not an independent probability estimate; the rules are proxies.
"""
from pathlib import Path
import math
import pandas as pd
from orbit.mentor6_agent import MentorEvidence

P = Path(__file__).parent / "mentor6"
FREEZE = pd.Timestamp("2026-12-01T00:00:00Z")
TF = (1, 5, 15, 30, 60, 240)
SPECS = {
    "MENTOR_ZVEZDIN": ("https://www.youtube.com/@uiartemzvezdin", ("zvezdin_retest", "zvezdin_false_break"), "Breakout retest, false breakout, candle/volume evidence."),
    "MENTOR_BROOKS": ("https://www.youtube.com/@brooksporter", ("brooks_ob_liquidity", "brooks_flow_proxy", "brooks_asia_sweep"), "Liquidity, order blocks, taker-flow proxy and Asian session sweep."),
    "MENTOR_SM_TRADING": ("https://www.youtube.com/@smart_money_trading", ("sm_poi", "sm_sweep_confirm", "sm_ote"), "POI, OB/FVG, sweep confirmation and OTE proxy."),
    "MENTOR_CRYPTODOHOD": ("https://www.youtube.com/@cryptodohod", ("crypto_po3",), "Compression, liquidity sweep and displacement (PO3 proxy); no proprietary indicator."),
    "MENTOR_SMOKE_FX": ("https://www.youtube.com/@smoke_fx", ("smoke_price_action_proxy",), "Support/resistance, candle rejection and volume."),
    "MENTOR_SMARTMONEY": ("https://www.youtube.com/@smartmoney6998", ("smart_fake_bos", "smart_double_trap"), "False structure break and double-trap proxies."),
}
MENTOR_ROLES = tuple(SPECS)
PERSONAS = {k: v[2] + " Challenge counterarguments using your own exact-profile evidence only; these are research proxies, not the author's verified method." for k,v in SPECS.items()}
RULE_ROLE = {rule: role for role, (_, rules, _) in SPECS.items() for rule in rules}

def utc(x):
    t = pd.Timestamp(x)
    if t.tzinfo is None or pd.isna(t): raise ValueError("timezone required")
    return t.tz_convert("UTC")

def prior_book(asof, events, memory):
    t = utc(asof)
    if t < FREEZE: raise ValueError("Frozen memory is unavailable before December 1")
    learner = MentorEvidence()
    if not events.empty:
        e = events.copy()
        e["t"] = pd.to_datetime(e.t, utc=True)
        e["end"] = pd.to_datetime(e.end, utc=True)
        # No future-start observations; outcomes only enter via advance at close.
        e = e[(e.t < t) & e["mix"].eq("mix")].sort_values(["t", "quality"], ascending=[True, False])
        for r in e.itertuples(index=False):
            if pd.notna(r.end) and r.end <= r.t: raise ValueError("invalid shadow duration")
            if pd.notna(r.end) and not math.isfinite(float(r.net)): raise ValueError("invalid shadow outcome")
            learner.observe(r)
        learner.advance(t)
    idx = memory.set_index(["coin", "tf", "rule", "side", "mode"], verify_integrity=True)
    return learner, idx

def build_panel(symbol, asof, direction, triggers, events, memory):
    """Triggers are closed-bar observations: (timeframe, rule, side).
    Evidence deliberately excludes future outcomes and December aggregate metrics.
    """
    t = utc(asof)
    if direction not in (-1, 1): raise ValueError("invalid direction")
    symbol = symbol.upper()
    learner, idx = prior_book(t, events, memory)
    roles = {k: dict(source=v[0], hypothesis=v[2], action="ABSTAIN", signals=[]) for k,v in SPECS.items()}
    for tf, rule, side in sorted(set(triggers)):
        if tf not in TF or rule not in RULE_ROLE or side not in (-1,1): raise ValueError("unknown trigger")
        k = (symbol, tf, rule, side, "mix")
        stat = learner.book[k]
        row = idx.loc[k] if k in idx.index else None
        prior = {c: float(row[c]) for c in ("fit_n","fit_pnl","val_n","val_pnl","nov_n","nov_pnl")} if row is not None else {}
        eligible = bool(prior and prior["fit_n"] >= 30 and prior["val_n"] >= 10 and prior["nov_n"] >= 10
                        and min(prior["fit_pnl"], prior["val_pnl"], prior["nov_pnl"]) > 0)
        confirmed = eligible and stat[0] >= 10 and stat[2] > 0
        roles[RULE_ROLE[rule]]["signals"].append(dict(tf=int(tf),rule=rule,side=int(side),prior=prior,
            shadow_closed=stat[0],shadow_wins=stat[1],shadow_pnl=stat[2],eligible=confirmed))
    for r in roles.values():
        valid = {s["side"] for s in r["signals"] if s["eligible"]}
        if valid == {direction}: r["action"] = "APPROVE"
        elif valid == {-direction}: r["action"] = "REJECT"
        r["reason"] = ("Validated directional proxy and prior settled shadows" if r["action"] != "ABSTAIN"
                       else "No unambiguous validated directional evidence; abstain")
    return dict(symbol=symbol,asof=t.isoformat(),direction=direction,roles=roles,
                coverage="independent approximations; no full video transcripts; frozen prior Dec 1",execution="PAPER_ONLY")

def closed_triggers(minutes, asof, *, btc_minutes, symbol, tick):
    """Binance-style minute table (UTC open index, numeric columns 1,2,3,4,5,7,10).
    Only fresh, contiguous, complete candles are allowed. Current signal at each native TF.
    """
    from orbit.mentor6 import rules
    from orbit.multitf65 import aggregate, arr
    from orbit.repo50_channels import fifty, native_series
    import numpy as np
    t = utc(asof)
    if t != t.floor("min") or minutes.index.tz is None or btc_minutes.index.tz is None: raise ValueError("minute timestamps must be timezone-aware")
    def clean(minutes):
        x = minutes.copy()
        x.index = x.index.tz_convert("UTC")
        x = x.loc[x.index + pd.Timedelta(minutes=1) <= t, [1,2,3,4,5,7,10]].sort_index()
        if len(x) < 240*60 or x.index[-1] + pd.Timedelta(minutes=1) != t or not (x.index.to_series().diff().dropna() == pd.Timedelta(minutes=1)).all():
            raise ValueError("need at least 60 complete H4 candles of fresh contiguous minutes")
        if not np.isfinite(x.values).all() or (x[[1,2,3,4]] <= 0).any().any() or (x[[5,7,10]] < 0).any().any() or (x[10]>x[7]).any() or (x[2]<x[[1,3,4]].max(axis=1)).any() or (x[3]>x[[1,2,4]].min(axis=1)).any():
            raise ValueError("invalid OHLCV")
        return x
    if not math.isfinite(tick) or tick<=0:raise ValueError("positive symbol tick required")
    x=clean(minutes);btc=clean(btc_minutes)
    common=x.index.intersection(btc.index);x=x.loc[common];btc=btc.loc[common]
    if len(common)<240*60:raise ValueError("insufficient common history")
    frames={tf:aggregate(x,1,tf) for tf in TF}
    bf={tf:aggregate(btc,1,tf) for tf in TF}
    context=(native_series(arr(frames[60]),60),native_series(arr(frames[240]),240),native_series(arr(bf[60]),60))
    out=[]
    for tf,z in frames.items():
        if len(z)<50 or z.index[-1]+pd.Timedelta(minutes=tf)!=t:continue
        signals,_=rules(z,frames,tf)
        if not any(int(v[-1]) in (-1,1) for v in signals.values()):continue
        delta=2*z[10].values/np.maximum(z[7].values,1e-12)-1
        old,_=fifty(arr(z),tick,symbol,arr(bf[tf]),delta,context,tf)
        groups=['trend_pullback ema_cross EMA2050','order_block choch sweep_fvg bos_retest old_OB old_CHoCH SweepBOS',
                'double head_shoulders flag triangle','DR tape matic brake','flow_break absorption trend_flow volume_shock',
                'rsi_exit bb_return failed_break','beta_lag btc_divergence residual_revert']
        groups.append(' '.join(k for k in old if k not in set(' '.join(groups).split())))
        votes=lambda d:sum(any((old[k][-3:]==d).any() for k in group.split() if k in old) for group in groups)
        out.extend((tf,name,int(v[-1])) for name,v in signals.items() if int(v[-1]) in (-1,1)
                   and votes(int(v[-1]))>=2 and votes(int(v[-1]))>votes(-int(v[-1])))
    return out

def from_minutes(symbol, asof, direction, minutes, btc_minutes, tick, events_path=P/"events.csv.gz", memory_path=P/"learned_memory.csv.gz"):
    return build_panel(symbol,asof,direction,closed_triggers(minutes,asof,btc_minutes=btc_minutes,symbol=symbol,tick=tick),pd.read_csv(events_path),pd.read_csv(memory_path))

def replay(events, memory, start=FREEZE, cutoff="2026-12-19T00:00:00Z"):
    """Offline deterministic mentor evidence audit, NOT a real LLM or portfolio replay."""
    start, cutoff = utc(start), utc(cutoff)
    e=events.copy();e["t"]=pd.to_datetime(e.t,utc=True);e["end"]=pd.to_datetime(e.end,utc=True)
    result=[]
    for (t,coin,side),g in e[(e.t>=start)&(e.t<cutoff)&e["mix"].eq("mix")].groupby(["t","coin","side"]):
        triggers=[(int(r.tf),r.strategy,int(r.side)) for r in e[(e.t==t)&(e.coin==coin)&e["mix"].eq("mix")].itertuples()]
        p=build_panel(coin,t,int(side),triggers,e,memory)
        actions={k:r["action"] for k,r in p["roles"].items()}
        result.append(dict(t=t.isoformat(),coin=coin,side=int(side),candidates=len(g),**actions,
                           decision="PAPER_REVIEW" if "APPROVE" in actions.values() and "REJECT" not in actions.values() else "WAIT"))
    return result

if __name__=="__main__":
    import argparse,json
    a=argparse.ArgumentParser();a.add_argument("--events",default=P/"events.csv.gz");a.add_argument("--memory",default=P/"learned_memory.csv.gz")
    a.add_argument("--out",default=P/"council_audit.json");x=a.parse_args()
    rows=replay(pd.read_csv(x.events),pd.read_csv(x.memory))
    report=dict(mode="deterministic evidence screening, not LLM debate",candidates=len(rows),
                approved=sum(r["decision"]=="PAPER_REVIEW" for r in rows),rows=rows)
    Path(x.out).write_text(json.dumps(report,indent=2)+"\n");print(json.dumps(report,indent=2))
