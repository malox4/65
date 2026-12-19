"""Rebuild research inputs from the 65 checkout. Run from repository root."""
import json
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import numpy as np
from bot.research.indicators import Series
from bot.research import patterns, winrate
from bot import strategy
from .compare import load, replay, STEP, WARM, PRO, SWEEP, ST, EZ

END = 1797552000000
DATA = Path("inputs")
SETS = [f'{s}{i}' for i in range(4) for s in ('BTC','ETH')]


def prepare():
    DATA.mkdir(exist_ok=True)
    Path('tv').mkdir(exist_ok=True)
    cache=Path.home()/'.orbit-bars'
    cache.mkdir(exist_ok=True)
    for name in SETS:
        bars=load(name[:3],END-int(name[-1])*20000*STEP,20,cache)
        (DATA/f'{name}.json').write_text(json.dumps(bars))
    for path in Path('tradingview').glob('*.pine'):
        (Path('tv')/path.stem).write_bytes(path.read_bytes())
    for branch in ['cursor/pandich-scripts-9e64','cursor/signal-mix-pro-9e64']:
        ref='origin/'+branch
        files=subprocess.check_output(['git','ls-tree','-r','--name-only',ref,'tradingview'],text=True)
        for f in files.splitlines():
            if f.endswith('.pine') and ('pandich/' in f or f.endswith('/signal_mix_pro.pine')):
                (Path('tv')/Path(f).stem).write_bytes(subprocess.check_output(['git','show',ref+':'+f]))


def series(bars,n):
    rows=[]
    for i in range(0,len(bars)-n+1,n):
        w=bars[i:i+n]
        rows.append((w[0][0]//1000,w[0][1],max(x[2] for x in w),min(x[3] for x in w),
                     w[-1][4],sum(x[5] for x in w),sum(x[5]*x[4] for x in w)))
    return Series(rows,n*900)


def read(name):
    return json.loads((DATA/f'{name}.json').read_text())


def build(name):
    bars,btc=read(name),read('BTC'+name[-1])
    s,b=series(bars,1),series(btc,1)
    symbol=name[:3]+'USDT'
    cov=np.cov(np.diff(np.log(s.close[:WARM])),np.diff(np.log(b.close[:WARM])))
    market=patterns.Market(symbol,s,series(bars,4),series(bars,16),b,series(btc,4),
        cov[0,1]/np.sqrt(cov[0,0]*cov[1,1]),cov[0,1]/cov[1,1])
    def empty():
        return np.zeros(len(bars),dtype=np.int8)
    out={k:empty() for k in list(patterns.NAMES)+['ABC','65_volume',PRO,SWEEP,ST,EZ,
         'bb_rsi','bb15','fade_prev','ema20','zscore','rsi_exit','orbit_any']}
    for event in patterns.detect(market):
        k,i,d=event['pattern'],event['i'],event['side']
        out[k][i]=d
        if k in strategy.PATTERNS and event['h1']==event['h4']==1 and event['btc_h1']>=0 and event['atr_rank']>=.75:
            out['ABC'][i]=d
        if not strategy.check(k,event['h1'],event['h4'],event['btc_h1'],event['atr_rank'],'linked',.35):
            out['65_volume'][i]=d
    with patch.object(winrate,'series',return_value=s):
        for row in winrate.detect(symbol).itertuples():
            k=row.pattern.removesuffix('_long').removesuffix('_short')
            out[k][s.index[row.time]]=row.side
    base,trades=replay(bars,btc)
    for i,items in base.items():
        out['orbit_any'][i]=bool(items)
    for order in trades:
        out[order['name']][order['i']]=order['side']
    out['h4']=np.array([market.h4_trend(i) for i in range(len(bars))],dtype=np.int8)
    np.savez_compressed(DATA/f'{name}.npz',atr=market.atr,**out)


if __name__=='__main__':
    if sys.argv[1:] == ['prepare']:
        prepare()
    else:
        for name in sys.argv[1:] or SETS:
            build(name)
