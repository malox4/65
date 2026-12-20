"""Paper cross-margin account arithmetic, no broker/client/automatic orders.

Computed from explicit, timestamped mark/funding/maintenance inputs. No
synthetic liquidation price; account-level maintenance breach is a modeled
warning, not a prediction of exchange liquidation execution.
"""
from dataclasses import dataclass
import math
import sqlite3
import json
from orbit.signal_fusion65 import stamp
@dataclass(frozen=True)
class MarkedPosition:
    symbol: str
    direction: int
    quantity: float
    entry: float
    mark: float
    mark_time: str
    maintenance_rate: float
    maintenance_deduction: float=0.
    funding_cash: float=0. # signed settled cash, counted once here
    fee_reserve: float=0.

def account_snapshot(wallet, positions, asof, leverage=20, max_age_seconds=60):
    now=stamp(asof); seen=set()
    if not math.isfinite(wallet) or wallet<0 or not math.isfinite(leverage) or leverage<=0:
        raise ValueError('Invalid paper wallet/leverage')
    result=dict(wallet=wallet,unrealized=0.,funding_cash=0.,fee_reserve=0.,
                maintenance=0.,initial_margin=0.,positions=len(positions))
    for p in positions:
        nums=(p.quantity,p.entry,p.mark,p.maintenance_rate,p.maintenance_deduction,p.funding_cash,p.fee_reserve)
        if (not all(math.isfinite(v) for v in nums) or min(p.quantity,p.entry,p.mark)<=0
            or not 0<p.maintenance_rate<1 or min(p.maintenance_deduction,p.fee_reserve)<0
            or p.direction not in (-1,1) or not p.symbol or p.symbol in seen):
            raise ValueError('Missing or invalid mark/contract tier')
        age=(now-stamp(p.mark_time)).total_seconds()
        if not 0<=age<=max_age_seconds:raise ValueError('Stale/future mark; block new positions')
        seen.add(p.symbol)
        value=p.quantity*p.mark
        result['unrealized']+=p.direction*p.quantity*(p.mark-p.entry)
        result['funding_cash']+=p.funding_cash
        result['fee_reserve']+=p.fee_reserve
        result['maintenance']+=max(0,value*p.maintenance_rate-p.maintenance_deduction)
        result['initial_margin']+=value/leverage
    result['equity']=wallet+result['unrealized']+result['funding_cash']-result['fee_reserve']
    result['available_after_margin']=result['equity']-result['initial_margin']
    result['maintenance_breach']=bool(positions) and result['equity']<=result['maintenance']
    result['new_entry_allowed']=not result['maintenance_breach'] and result['available_after_margin']>0
    return result

def initialize(path, profile_path='orbit/margin65_profile.json'):
    """Create a persistent empty virtual account once; never reset existing equity."""
    with open(profile_path) as f: profile=json.load(f)
    db=sqlite3.connect(path)
    with db:
        db.execute('CREATE TABLE IF NOT EXISTS paper_account (id INTEGER PRIMARY KEY CHECK(id=1), initial_equity REAL, wallet REAL, profile TEXT)')
        db.execute('INSERT OR IGNORE INTO paper_account VALUES(1,?,?,?)',
                   (profile['virtual_equity_usd'],profile['virtual_equity_usd'],json.dumps(profile,sort_keys=True)))
        row=db.execute('SELECT initial_equity,wallet,profile FROM paper_account WHERE id=1').fetchone()
        if json.loads(row[2])!=profile:raise ValueError('Existing paper account profile differs; no reset')
    db.close()
    return dict(initial_equity=row[0],wallet=row[1],mode='PAPER_ONLY',live_status='NOT_CONNECTED')

if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('--db',default='margin65.sqlite');a=p.parse_args()
    print(json.dumps(initialize(a.db),indent=2))
