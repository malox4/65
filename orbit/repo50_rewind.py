"""Rewind the same December using its already-observed end-of-month coin whitelist.
Explicit in-sample diagnostic, not independent test or forward evidence. Reset balance
and positions; old trade outcomes are not booked again. Standard family learner is
chronological, with prior November warmup. The frozen whitelist leaks December
outcomes by design at user request. No real orders.
"""
import json,hashlib
from pathlib import Path
import pandas as pd
from orbit.repo50_replay import load_universe,run
from orbit.december65 import START,END

def load_knowledge(path):
    raw=Path(path).read_bytes();r=json.loads(raw)
    if not r.get('adaptive') or r.get('start_utc')!=str(START) or r.get('end_utc')!=str(END):
        raise ValueError('Wrong training report period')
    return r,hashlib.sha256(raw).hexdigest()

if __name__=='__main__':
    import argparse
    ap=argparse.ArgumentParser();ap.add_argument('--feedback',action='store_true');args=ap.parse_args()
    r,digest=load_knowledge('orbit/repo50_adaptive_report.json')
    knowledge=r['coin_status']
    allowed=sorted(k for k,v in knowledge.items() if v['status']=='PASS')
    print('Frozen prior whitelist',allowed,flush=True)
    rows,cache,covers,counts=load_universe()
    result,trades,decisions=run(rows,cache,adaptive=True,retained_knowledge=knowledge,retained_mode='feedback' if args.feedback else 'frozen')
    result.update(mode='IN_SAMPLE_RETROSPECTIVE_REWIND',independent_validation=False,prior_sha256=digest,
                  prior_allowlist=allowed if not args.feedback else None,prior_loss_excluded=sorted(k for k,v in knowledge.items() if v.get('actual_n',0)>0 and v.get('actual_R',0)<0 and v['status']!='PASS') if args.feedback else None,prior_period_start=str(START),prior_period_end=str(END),
                  prior_closed=r['closed'],prior_result=r['ending_realized'],channel_count=50,symbols=len(covers),
                  start_utc=str(START),end_utc=str(END),leverage=20,risk_fraction=.02,min_margin=20,
                  daily_limit=None,minute=False,news=False)
    result['win_rate']=100*result['wins']/result['closed'] if result['closed'] else None
    result['profit_factor']=sum(x['pnl'] for x in trades if x['pnl']>0)/-sum(x['pnl'] for x in trades if x['pnl']<0) if any(x['pnl']<0 for x in trades) else None
    prefix='orbit/repo50_feedback_rewind' if args.feedback else 'orbit/repo50_rewind'
    Path(prefix+'_report.json').write_text(json.dumps(result,indent=2,allow_nan=False))
    pd.DataFrame(trades).to_csv(prefix+'_trades.csv',index=False)
    pd.DataFrame(decisions).to_csv(prefix+'_decisions.csv',index=False)
    print(json.dumps({k:v for k,v in result.items() if k not in ('role_scores','coin_status')},indent=2),flush=True)
