"""Compact learned profile book: every coin, strategy, direction, market phase and mix.
No test metric influences ranking. Rejected profiles retained for diagnosis, never authorized.
"""
import argparse
from pathlib import Path
import pandas as pd
KEY=['coin','tf','strategy','side','regime','mix']
def compact(roots,out):
    paths=sorted(p for root in roots for p in Path(root).glob('*_matrix.csv.gz'))
    if not paths:raise ValueError('No completed matrices')
    parts=[]
    for p in paths:
        if not Path(str(p).replace('_matrix.csv.gz','_coverage.json')).exists():continue
        x=pd.read_csv(p)
        # rank within profile on fit only; enough samples first, then fit score.
        x['fit_enough']=x.fit_n.ge(30)
        x['fit_candidate']=x.fit_enough & x.fit_score.gt(.05)
        x=x.sort_values(['fit_candidate','fit_enough','fit_score','sl_atr','tp_R','fit_n'],ascending=[False,False,False,True,True,False],kind='stable').drop_duplicates(KEY)
        x['status']='REJECT_FIT'
        x.loc[~x.fit_enough,'status']='INSUFFICIENT_FIT'
        x.loc[x.fit_candidate,'status']='REJECT_VALIDATION'
        x.loc[x.fit_candidate & x.validation_n.ge(10) & x.validation_mean_R.gt(0) & x.validation_score.gt(-.10),'status']='VALIDATED_RESEARCH_ONLY'
        parts.append(x.drop(columns=['fit_enough','fit_candidate']))
    result=pd.concat(parts,ignore_index=True)
    if result.duplicated(KEY).any():raise ValueError('Duplicate profile across inputs')
    result.to_csv(out,index=False,compression='gzip')
    print(len(result),result.status.value_counts().to_dict(),flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--roots',nargs='+',required=True);p.add_argument('--out',required=True);a=p.parse_args();compact(a.roots,a.out)
