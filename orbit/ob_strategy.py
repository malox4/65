"""Fixed strategy replay. No optimization, broker API or order submission."""
import argparse
from .ob_win import replay,stats

MODES={'late':('late',3,1.5,8),'short':('short',1.5,.5,8),'original':('all',3,3,8)}

def backtest(mode='late',early=False):
    return replay(early,MODES[mode])

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--mode',choices=MODES,default='late')
    parser.add_argument('--early',action='store_true')
    parser.add_argument('--csv')
    options=parser.parse_args()
    trades=backtest(options.mode,options.early)
    if options.csv:trades.to_csv(options.csv,index=False)
    print(stats(trades))
