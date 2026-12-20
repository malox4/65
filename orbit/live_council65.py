"""Persistent minute-bar paper monitor. Feed-neutral; expects closed TradingView bars.
No scheduler, network, Telegram or exchange order side effects.
Usage: python -m orbit.live_council65 --db council.sqlite open BTC 2026-12-20T00:00:00Z 100 99 103
       python -m orbit.live_council65 --db council.sqlite ingest --archive perp < events.jsonl
"""
import argparse
import json
import sqlite3
from dataclasses import asdict
import numpy as np
import pandas as pd
from orbit.council65 import Position, council, hit, features
from orbit.time_machine65 import load_bars

M=pd.Timedelta(minutes=1)
H=pd.Timedelta(hours=1)

def utc(value):
    t=pd.Timestamp(value)
    if t.tzinfo is None or t!=t.floor('min'):raise ValueError('UTC-aware minute timestamp required')
    return t.tz_convert('UTC')

def db_open(path):
    db=sqlite3.connect(path)
    db.executescript("""CREATE TABLE IF NOT EXISTS positions(id TEXT PRIMARY KEY, symbol TEXT NOT NULL,
    start TEXT NOT NULL, cursor TEXT NOT NULL, state TEXT NOT NULL, status TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS candles(id TEXT NOT NULL, start TEXT NOT NULL, body TEXT NOT NULL,
    PRIMARY KEY(id,start));
    CREATE TABLE IF NOT EXISTS debates(id TEXT NOT NULL, time TEXT NOT NULL, body TEXT NOT NULL,
    PRIMARY KEY(id,time));""")
    return db

def open_position(db,symbol,t,entry,stop,target):
    if not symbol.isascii() or not symbol.isalnum() or len(symbol)>20:raise ValueError('Base symbol required')
    t=utc(t);symbol=symbol.upper()
    p=Position.open(entry,stop,target)
    k=symbol+'@'+t.isoformat()
    with db:db.execute('INSERT INTO positions VALUES(?,?,?,?,?,?)',(k,symbol,t.isoformat(),t.isoformat(),json.dumps(asdict(p)),'OPEN'))
    return k

def context(db,k,symbol,start,end,archive):
    rows=db.execute('SELECT start,body FROM candles WHERE id=? ORDER BY start',(k,)).fetchall()
    minutes=pd.DataFrame([json.loads(v) for _,v in rows],index=pd.to_datetime([t for t,_ in rows],utc=True))
    # Seed only candles closed before entry. Never use archived future candles.
    try:hist=load_bars(archive,symbol).loc[lambda x:x.index<start.floor('h')].tail(24*65)
    except ValueError:hist=pd.DataFrame(columns=['open','high','low','close'],index=pd.DatetimeIndex([],tz='UTC'))
    agg=minutes.resample('h',label='left',closed='left')
    hourly=agg.agg(dict(open='first',high='max',low='min',close='last'))
    hourly=hourly[(agg.close.count()==60)&(hourly.index+H<=end)]
    b=pd.concat([hist,hourly]).sort_index()
    # Only actual, complete hourly data; no forward fill of OHLC.
    row=None
    if len(b) and b.index[-1]+H==end.floor('h'):
        f=features(b.asfreq('h'))
        if len(f):row=f.loc[:end].iloc[-1]
    c=minutes.close
    scalp=None
    if len(c)>=21:
        delta=c.tail(8).mean()-c.tail(21).mean()
        scalp=int(np.sign(delta))
    return row,scalp

def ingest(db,event,archive,model_call=None):
    if event.get('source')!='TradingView' or event.get('closed') is not True:raise ValueError('Expected TradingView-labelled closed minute candle')
    k=event['id'];t=utc(event['start']);end=t+M
    if end>pd.Timestamp.now(tz='UTC'):raise ValueError('Candle not closed yet')
    v={a:float(event[a]) for a in ('open','high','low','close')}
    if not np.isfinite(list(v.values())).all() or min(v.values())<=0 or v['high']<max(v['open'],v['close']) or v['low']>min(v['open'],v['close']):raise ValueError('Malformed OHLC')
    payload=json.dumps(v,sort_keys=True)
    # BEGIN IMMEDIATE ensures one writer per event. All changes committed atomically.
    with db:
        db.execute('BEGIN IMMEDIATE')
        row=db.execute('SELECT symbol,start,cursor,state,status FROM positions WHERE id=?',(k,)).fetchone()
        if not row:raise ValueError('Unknown paper position')
        symbol,start,cursor,state,status=row
        prev=db.execute('SELECT body FROM candles WHERE id=? AND start=?',(k,t.isoformat())).fetchone()
        if prev:
            if prev[0]!=payload:raise ValueError('Conflicting duplicate candle')
            return {'action':'DUPLICATE','id':k}
        if status!='OPEN':return {'action':'ALREADY_CLOSED','id':k}
        if t!=utc(cursor):raise ValueError('Missing or out-of-order candle; backfill before review')
        p=Position(**json.loads(state))
        db.execute('INSERT INTO candles VALUES(?,?,?)',(k,t.isoformat(),payload))
        reason,fill=hit(p,v['open'],v['high'],v['low'])
        if reason:
            report=dict(action=reason,exit_price=fill,entry=p.entry,
                net_pct=(p.direction*(fill/p.entry-1)-.0016)*100,position=asdict(p))
            status=reason;new=p
        else:
            r,scalp=context(db,k,symbol,utc(start),end,archive)
            new,report=council(p,r,v['close'],scalp=scalp)
            # Optional model transport is injected by a trusted host (not stdin).
            # Debate only when a proposed modification exists; never delay existing hits.
            if model_call is not None and report['action']!='HOLD':
                from orbit.debate_llm65 import debate
                new,model=debate(model_call,p,new,report,expanded=True)
                report['model_debate']=model
                report['applied_action']=report['action'] if new!=p else 'HOLD'
                report['new']=asdict(new)
        report.update(id=k,time=end.isoformat(),source='TradingView',status=status)
        db.execute('UPDATE positions SET cursor=?,state=?,status=? WHERE id=?',(end.isoformat(),json.dumps(asdict(new)),status,k))
        db.execute('INSERT INTO debates VALUES(?,?,?)',(k,end.isoformat(),json.dumps(report)))
        return report

def main():
    p=argparse.ArgumentParser();p.add_argument('--db',default='council65.sqlite')
    sub=p.add_subparsers(dest='cmd',required=True)
    a=sub.add_parser('open');a.add_argument('symbol');a.add_argument('time')
    for key in ('entry','stop','target'):a.add_argument(key,type=float)
    i=sub.add_parser('ingest');i.add_argument('--archive',default='perp')
    args=p.parse_args();db=db_open(args.db)
    if args.cmd=='open':print(open_position(db,args.symbol,args.time,args.entry,args.stop,args.target))
    else:
        import sys
        for line in sys.stdin:
            try: print(json.dumps(ingest(db,json.loads(line),args.archive)),flush=True)
            except (ValueError,KeyError,TypeError) as ex:print(json.dumps({'action':'REJECT','error':str(ex)}),flush=True)

if __name__=='__main__':main()
