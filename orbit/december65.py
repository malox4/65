"""December H1 replay on archived market candles, no daily trade cap.
Every eligible closed-candle sweep or EMA recross, no monthly recross limit.
No broker orders or model API; cash balance is paper realized balance."""
import argparse,json
from pathlib import Path
from collections import Counter
import pandas as pd
from orbit import year65 as Y, learner65 as L

START=pd.Timestamp('2026-12-01T00:00:00Z')
END=pd.Timestamp('2026-12-19T07:00:00Z') # latest verified closed archive boundary
def main():
    a=argparse.ArgumentParser()
    a.add_argument('--archive',default='perp')
    a.add_argument('--reuse',action='store_true')
    x=a.parse_args()
    L.PERIODS=Y.YEAR
    if x.reuse:
        dec=pd.read_csv('orbit/december65_shadows.csv')
        coverage=pd.read_csv('orbit/year65_coverage.csv')
    else:
        seed,coverage=Y.seed(x.archive)
        seed=seed[(seed.t>=START)&(seed.t<END)]
        print(f'Sweep triggers {len(seed)}; archived symbols {len(coverage)}',flush=True)
        dec=L.candidates(x.archive,seed,unlimited_pullback=True,start=START,end=END,symbols=coverage.coin.tolist())
        dec.to_csv('orbit/december65_shadows.csv',index=False)
    print(f'December shadow plans {len(dec)}, opportunities {len(dec.groupby(["t","coin"]))}, symbols {dec.coin.nunique()}',flush=True)
    # Prior closed shadow labels are admitted solely on their observed exit timestamp.
    prior=pd.read_csv('orbit/year65_shadows.csv')
    prior=prior[(pd.to_datetime(prior.t,utc=True)<START)]
    rows=pd.concat([prior,dec],ignore_index=True)
    report,trades,decisions=Y.run(rows,x.archive,margin=True,risk_fraction=.02,start_at=START,cutoff=END)
    by=Counter()
    for v in decisions.attempts:
        for d in json.loads(v):
            if isinstance(d,dict):
                by.update(d.get('blockers',[]));by.update(d.get('governance',[]))
            else:by['DATA_GAP']+=1
    report.update(start_utc=START.isoformat(),end_exclusive_utc=END.isoformat(),
        scanned_symbols=len(coverage),symbols_with_candidates=int(dec.coin.nunique()),shadow_plans=len(dec),
        opportunities=int(dec.groupby(['t','coin']).ngroups),triggers=dec.drop_duplicates(['t','coin']).trigger.value_counts().to_dict(),
        risk_fraction=.02,aggregate_risk_fraction=.03,leverage=20,min_margin=20,max_positions=3,
        daily_entry_limit=None,monthly_pullback_limit=None,mode='ARCHIVED_H1_RULE_COUNCIL_PAPER',
        actual_model_api=False,actual_funding=False,actual_liquidation=False,minute_strategy=False,
        fee_assumption=.0022,source='Archived Binance USDT-M hourly OHLCV, not TradingView live',
        rejection_reasons=dict(by),profit_factor=float(trades.loc[trades.pnl>0,'pnl'].sum()/-trades.loc[trades.pnl<0,'pnl'].sum()) if len(trades) and (trades.pnl<0).any() else None)
    report['win_rate_pct']=100*report['wins']/report['closed'] if report['closed'] else None
    report['daily_closed']={} if not len(trades) else trades.assign(day=pd.to_datetime(trades.end,utc=True).dt.strftime('%Y-%m-%d')).groupby('day').agg(trades=('pnl','size'),pnl=('pnl','sum'),balance=('equity','last')).to_dict('index')
    trades.to_csv('orbit/december65_trades.csv',index=False);decisions.to_csv('orbit/december65_decisions.csv',index=False)
    Path('orbit/december65_report.json').write_text(json.dumps(report,indent=2,allow_nan=False))
    print(json.dumps({k:v for k,v in report.items() if k!='role_scores'},indent=2),flush=True)
if __name__=='__main__':main()
