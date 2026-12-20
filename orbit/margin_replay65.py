"""Offline 2026 comparison using existing chronological shadow outcomes.
No order, current live market, actual mark price, or funding ledger."""
import json
from pathlib import Path
import pandas as pd
from orbit import year65
from orbit import learner65

def main():
    learner65.PERIODS=year65.YEAR
    rows=pd.read_csv('orbit/year65_shadows.csv')
    report,trades,decisions=year65.run(rows,'perp',margin=True)
    report.update(mode='ARCHIVED_H1_PAPER_REPLAY',source='existing Binance futures OHLCV, not TradingView live',
        leverage=20,min_margin=20,min_notional=400,risk_fraction=.01,aggregate_risk_fraction=.03,
        max_positions=3,margin_cap_fraction=.5,actual_funding=False,actual_mark_liquidation=False,
        actual_model_api=False,new_5m_strategy=False,
        coverage_symbols=int(rows.coin.nunique()),candidate_groups=len(rows.groupby(['t','coin'])),
        drawdown_type='realized balance only',
        assumptions='0.16% round-trip modeled commission + 0.04% slippage reserve + 0.02% funding stress per closed position; no exchange liquidation emulation')
    report['profit_factor']=float(trades.loc[trades.pnl>0,'pnl'].sum()/-trades.loc[trades.pnl<0,'pnl'].sum()) if len(trades) and (trades.pnl<0).any() else None
    Path('orbit/margin65_report.json').write_text(json.dumps(report,indent=2,allow_nan=False))
    trades.to_csv('orbit/margin65_trades.csv',index=False)
    decisions.to_csv('orbit/margin65_decisions.csv',index=False)
    print(json.dumps({k:v for k,v in report.items() if k!='role_scores'},indent=2),flush=True)

if __name__=='__main__':main()
