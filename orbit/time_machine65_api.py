"""Read-only API adapter for bot.server. Explicit plan, no live data fetch."""
from pathlib import Path
import re
import math
import pandas as pd
from orbit.time_machine65 import load_bars, replay
from orbit.scenario65 import analyze_scenarios
from orbit.council65 import Position, features, track

def analyze(params, archive):
    def one(k):
        vals=params.get(k,[])
        if len(vals)!=1:
            raise ValueError('One '+k+' parameter required')
        return vals[0]
    coin=one('coin').upper()
    if not re.fullmatch(r'[A-Z0-9]{1,20}',coin):
        raise ValueError('Coin must be base symbol (e.g. BTC)')
    t=pd.Timestamp(one('time'))
    if t.tzinfo is None or t>pd.Timestamp.now(tz='UTC'):
        raise ValueError('Use historical or current timestamp with timezone')
    e,sl,tp=(float(one(k)) for k in ('entry','stop','target'))
    if not all(map(math.isfinite,(e,sl,tp))):
        raise ValueError('Invalid levels')
    data=load_bars(Path(archive),coin)
    # No synthetic replay using stale archives as if they were current.
    if t-pd.Timedelta(hours=1) not in data.index or not math.isfinite(data.loc[t-pd.Timedelta(hours=1),'close']):
        raise ValueError('Historical archive does not cover the last completed hour')
    if params.get('entry_review')==['1']:
        from orbit.entry_council65 import snapshot
        return {'mode':'offline_entry_review','coin':coin,
                'report':snapshot(data,t,Position.open(e,sl,tp)),
                'note':'Research gate only; no paid API or live order on GET.'}
    if 'review_time' in params:
        review=pd.Timestamp(one('review_time'))
        if review.tzinfo is None or review<t or review>pd.Timestamp.now(tz='UTC') or review!=review.floor('h'):
            raise ValueError('Invalid review time; use a closed hourly boundary')
        plan=Position.open(e,sl,tp)
        report=track(data,features(data),t,plan,until=review,logs=True)
        return {'mode':'offline_council','coin':coin,'entry_time':t.isoformat(),
                'requested_review_time':review.isoformat(),'report':report,
                'fresh':pd.Timestamp(report['asof'])==review,
                'note':'Paper replay, no forced time exit; no live data or news feed.'}
    return {'mode':'offline_scenario','coin':coin,'time':t.isoformat(),'entry':e,'sl':sl,'tp':tp,
            'fee_pct':.16,'horizon_hours':12,
            'replay':replay(data,t,e,sl,tp),
            'scenarios':analyze_scenarios(data,t,e,sl,tp)}
