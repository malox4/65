"""Offline paper-only entry gate. Never sends orders."""
from orbit.video30 import P,features
import pandas as pd

def advise(coin,tf,closed,asof):
    stamp=pd.Timestamp(asof)
    if stamp.tzinfo is None:raise ValueError('Use timezone-aware timestamps')
    if stamp<pd.Timestamp('2026-12-01',tz='UTC'):raise ValueError('Training not finished')
    book=pd.read_csv(P/'allowlist.csv')
    profile=book[(book.coin==coin)&(book.tf==tf)]
    if profile.empty:return {'action':'WAIT','reason':'no validated profile'}
    delta=pd.Timedelta(minutes=tf)
    b=closed[closed.index+delta<=stamp].tail(2000)
    if len(b)<300 or b.index[-1]+delta!=stamp or not (b.index.to_series().diff().dropna()==delta).all():
        return {'action':'WAIT','reason':'incomplete history'}
    rules,atr=features(b)
    for r in profile.itertuples():
        if rules[r.id][-1]==r.side:
            return dict(action='PAPER_REVIEW',side=int(r.side),rule=int(r.id),asof=str(stamp),atr=float(atr[-1]),requires_next_open_risk_check=True)
    return {'action':'WAIT','reason':'trigger absent'}
