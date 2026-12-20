"""Fleet65 one-slot paper replay. No brokerage or network interface."""
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
import argparse
import csv
import hashlib
import json
import math
from statistics import median

FEE = .0022
WAIT = {1: 10, 5: 20, 15: 30, 60: 60, 240: 120}
RULES = (
    "first", "random_baseline", "fleet_quality", "direction_agreement",
    "validation_win", "validation_target", "validation_fills", "symbol_track_record",
    "symbol_mean_r", "smallest_target", "largest_target", "net_reward_risk",
    "fill_probability", "fastest", "validated_r", "robust_r", "defensive_r",
    "positive_shadow_r",
)

def dt(value):
    time = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if time.tzinfo is None:
        raise ValueError("Timestamps need an explicit UTC offset")
    return time.astimezone(timezone.utc)

def load(folder, start, end):
    folder = Path(folder)
    metadata = json.loads((folder / "summary.json").read_text())
    if not dt(metadata["start"]) <= start < end <= dt(metadata["end_exclusive"]):
        raise ValueError("Requested interval exceeds the verified Fleet65 archive")
    plans = {}
    with (folder / "audit.jsonl").open() as f:
        for line in f:
            a = json.loads(line)
            p = a.get("plan")
            if p and a.get("judge") == "JUDGE_PASS":
                key = (dt(a["t"]), a["symbol"], p["id"])
                if key in plans:
                    raise ValueError(f"Duplicate approved plan: {key}")
                plans[key] = a
    out = []
    seen = set()
    with (folder / "trades.csv").open() as f:
        for r in csv.DictReader(f):
            if r["mode"] != "COUNCIL" or not start <= dt(r["t"]) < end:
                continue
            t, sym, pid = dt(r["t"]), r["symbol"], r["plan"]
            key = (t, sym, pid)
            if key in seen:
                raise ValueError(f"Duplicate outcome: {key}")
            seen.add(key)
            a = plans[key]
            p = a["plan"]
            fill = r["filled"].lower() == "true"
            release = dt(r["exit_time"]) if fill else t + timedelta(minutes=p.get("wait", WAIT[int(r["tf"])]))
            net = float(r["net"])
            if release <= t or not math.isfinite(net) or (not fill and net):
                raise ValueError(f"Invalid outcome: {key}")
            if fill and not t <= dt(r["entry_time"]) < release:
                raise ValueError(f"Invalid fill: {key}")
            risk = float(p["risk_frac"]) + FEE
            if not 0 < risk <= .015 + 1e-9:
                raise ValueError(f"Invalid planned risk: {key}")
            out.append(dict(t=t, symbol=sym, id=pid, plan=p, release=release, filled=fill, net=net,
                            outcome=r, risk=risk, frames=a["aligned_frames"], libraries=a["aligned_libraries"]))
    expected = {k for k in plans if start <= k[0] < end}
    if seen != expected:
        raise ValueError(f"Missing matched outcome rows: {len(expected-seen)}")
    return out

def score(rule, x, history):
    p = x["plan"]
    v, f = p["validation"], p["fit"]
    hist = history.get(x["symbol"], ())
    n = len(hist)
    rho = (sum(hist) / (n + 5))
    risk = x["risk"]
    robust = min(f["mean"], v["mean"]) / risk
    # Features only. Never use realized outcome or forward fill for selection.
    return {
        "first": 0,
        "random_baseline": int(hashlib.sha256(f"65:{x['t']}:{x['symbol']}:{x['id']}".encode()).hexdigest()[:12],16),
        "fleet_quality": p["quality"],
        "direction_agreement": 10*x["frames"] + x["libraries"],
        "validation_win": (v["win"]*v["n"] + 1) / (v["n"] + 2),
        "validation_target": v["target_rate"],
        "validation_fills": min(f["n"], v["n"]),
        "symbol_track_record": n,
        "symbol_mean_r": rho,
        "smallest_target": -p["risk_frac"]*p["rr"],
        "largest_target": p["risk_frac"]*p["rr"],
        "net_reward_risk": p["net_rr"],
        "fill_probability": min(f["fill_rate"], v["fill_rate"]),
        "fastest": -v["median_minutes"],
        "validated_r": v["mean"] / risk,
        "robust_r": robust,
        "defensive_r": robust + .25*min(f["p05"], v["p05"])/risk,
        "positive_shadow_r": None if n < 5 or rho <= 0 else .65*robust + .35*rho,
    }[rule]

def replay(rows, rule, end, initial=300.):
    buckets = defaultdict(list)
    for r in rows:
        buckets[r["t"]].append(r)
    completions = sorted(rows, key=lambda r: (r["release"], r["symbol"], r["id"]))
    at = 0
    history = defaultdict(list)
    active = None
    wallet = peak = initial
    drawdown = 0.
    closed, log, comparisons = [], [], []
    reservations = no_fill = busy = skips = multicandidate_picks = 0

    def settle(now):
        nonlocal active, wallet, peak, drawdown, no_fill
        if active is None or active[0]["release"] > now:
            return
        r, notional = active
        active = None
        if r["filled"]:
            pnl = notional * r["net"]
            wallet += pnl
            peak = max(peak, wallet)
            drawdown = max(drawdown, (peak-wallet)/peak)
            closed.append(dict(r["outcome"], rule=rule, pnl_usd=pnl, wallet=wallet))
        else:
            no_fill += 1

    for t, cohort in sorted(buckets.items()):
        settle(t)
        while at < len(completions) and completions[at]["release"] <= t:
            r = completions[at]
            if r["filled"]:
                history[r["symbol"]].append(r["net"]/r["risk"])
            at += 1
        scored = [(score(rule, r, history), r) for r in cohort]
        ordered = sorted(((s,r) for s,r in scored if s is not None),
                         key=lambda item:(-item[0], item[1]["symbol"], item[1]["id"]))
        selected = None
        if active:
            busy += 1
            state = "SLOT_BUSY"
        elif not ordered:
            skips += 1
            state = "WAIT"
        else:
            selected = ordered[0][1]
            active = (selected, min(wallet*.005/selected["risk"], wallet))
            reservations += 1
            multicandidate_picks += len(cohort) > 1
            state = "RESERVED"
            if len(cohort) > 1 and all(r["release"] <= end for r in cohort):
                returns = [r["net"]/r["risk"] for r in cohort if r is not selected]
                chosen = selected["net"]/selected["risk"]
                # A hindsight diagnostic only: not a feasible policy or ranking input.
                comparisons.append((chosen-median(returns), max(0., max(returns)-chosen)))
        for s,r in sorted(scored, key=lambda z:(z[1]["symbol"],z[1]["id"])):
            log.append(dict(rule=rule, t=t.isoformat(), state=state, symbol=r["symbol"], plan=r["id"],
                            selection="SELECTED" if r is selected else "SHADOW", score=s,
                            frozen_plan=r["plan"],
                            outcome=r["outcome"] if r["release"] <= end else None))
    settle(end)
    wins = sum(r["pnl_usd"] > 0 for r in closed)
    return dict(rule=rule, reservations=reservations, closed=len(closed), wins=wins,
                win_rate_pct=100*wins/len(closed) if closed else None,
                no_fill=no_fill, busy_windows=busy, wait_windows=skips, open_at_cutoff=int(active is not None),
                head_to_head_picks=multicandidate_picks, end_wallet=wallet,
                pnl_usd=wallet-initial, return_pct=100*(wallet/initial-1),
                realized_drawdown_pct=drawdown*100,
                comparable_picks=len(comparisons),
                top_or_tied=sum(gap <= 1e-12 for _,gap in comparisons),
                mean_r_vs_shadow_median=sum(adv for adv,_ in comparisons)/len(comparisons) if comparisons else None,
                mean_r_vs_perfect_hindsight=-sum(gap for _,gap in comparisons)/len(comparisons) if comparisons else None), closed, log

def run(folder, out, start, end):
    rows = load(folder, start, end)
    if not rows:
        raise ValueError("No approved plans in the requested source interval")
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    summary = []
    selected = []
    with (out/"shadow.jsonl").open("w") as f:
        for rule in RULES:
            result, trades, shadow = replay(rows, rule, end)
            summary.append(result)
            selected.extend(trades)
            for event in shadow:
                f.write(json.dumps(event, allow_nan=False)+"\n")
    for filename, items in [("summary.csv",summary),("selected.csv",selected)]:
        with (out/filename).open("w") as f:
            if items:
                w = csv.DictWriter(f, fieldnames=items[0]); w.writeheader(); w.writerows(items)
    groups=defaultdict(int)
    for r in rows:
        groups[r["t"]]+=1
    meta=dict(start=start.isoformat(), end_exclusive=end.isoformat(), candidates=len(rows), windows=len(groups),
              competitive_windows=sum(n>1 for n in groups.values()), max_candidates=max(groups.values()),
              coins=sorted({r["symbol"] for r in rows}), initial=300, roundtrip_cost=FEE, per_ticket_planned_risk=.005, paper_only=True, results=summary)
    (out/"summary.json").write_text(json.dumps(meta, indent=2, allow_nan=False)+"\n")
    return meta

if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--source", required=True, help="Directory with Fleet65 audit.jsonl and trades.csv")
    cli.add_argument("--out", required=True)
    cli.add_argument("--start", required=True)
    cli.add_argument("--end", required=True, help="Exclusive verified source cutoff")
    a=cli.parse_args()
    print(json.dumps(run(a.source,a.out,dt(a.start),dt(a.end)), indent=2))

