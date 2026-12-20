"""Timestamp-safe paper evidence fusion; feed adapters must authenticate source upstream."""
from collections import defaultdict
from datetime import datetime, timezone, timedelta

FAMILIES = ('tradingview','own','pandich','news','whale','time_machine','session_stoch','sentiment')
TTL = dict(tradingview=4,own=4,pandich=4,news=24,whale=12,time_machine=4,session_stoch=.25,sentiment=4)

def stamp(v):
    t = datetime.fromisoformat(str(v).replace('Z','+00:00'))
    if t.tzinfo is None: raise ValueError('Timestamp must be timezone-aware')
    return t.astimezone(timezone.utc)

def fuse(events, symbol, asof, direction):
    """One independent family vote maximum; stale, conflicting or missing evidence abstains.
    source_ref is provenance, not proof of authentication; caller must verify feed.
    """
    if direction not in (-1,1): raise ValueError('Direction')
    now=stamp(asof); seen=set(); accepted=defaultdict(list); rejected=[]
    for e in events:
        try:
            f=e['family']; key=(f,str(e['id']))
            if f not in FAMILIES or not e.get('source_ref') or not e.get('id'): raise ValueError('Missing provenance')
            if e['symbol'].upper()!=symbol.upper(): continue
            observed,available=stamp(e['observed_at']),stamp(e['available_at'])
            if not observed<=available<=now: raise ValueError('Future or invalid timestamps')
            if now-observed>timedelta(hours=TTL[f]): raise ValueError('Stale')
            if e['direction'] not in (-1,0,1): raise ValueError('Bad direction')
            if f in ('news','whale','sentiment') and not str(e['source_ref']).startswith('https://'): raise ValueError('Missing event link')
            if key in seen: raise ValueError('Duplicate')
            seen.add(key); accepted[f].append(dict(e))
        except (KeyError,ValueError,TypeError,AttributeError) as err:
            rejected.append(str(err))
    votes={}
    for f in FAMILIES:
        rows=accepted[f]; dirs={e['direction'] for e in rows if e['direction']}
        v=next(iter(dirs)) if len(dirs)==1 else 0
        votes[f]={'vote':v,'state':'MISSING' if not rows else 'CONFLICT' if len(dirs)>1 else 'AVAILABLE',
                  'evidence':rows}
    support=[k for k,v in votes.items() if v['vote']==direction]
    oppose=[k for k,v in votes.items() if v['vote']==-direction]
    # TV and own scripts can share the same price feature: never claim statistical independence.
    return {'symbol':symbol,'asof':now.isoformat(),'direction':direction,'families':votes,
        'support':support,'oppose':oppose,'rejected':rejected,'mode':'PAPER_EVIDENCE_ONLY'}
