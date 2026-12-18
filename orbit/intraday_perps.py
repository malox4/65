"""Cross-check the chosen intraday setup on complete Tashkent days in November."""
from .intraday import *


def run():
    market={}
    for s,pair in pd.read_csv(DIR/'futures/map.csv',keep_default_na=False).values:
        if not pair:continue
        f=pd.read_csv(DIR/f'futures/{pair}-15m-2026-11.zip')
        fees=pd.read_csv(DIR/f'futures/{pair}-fundingRate-2026-11.zip')
        assert np.array_equal(f.open_time//1000,np.arange(stamp(11),stamp(12),900))
        market[s]=(stamp(11),f[['open','high','low','close']].values,
                   fees.calc_time.values/1000,fees.last_funding_rate.values)
    leader=pd.read_csv(ROOT/'intraday_results.csv').iloc[0]
    k=NAMES.index(leader.mix)
    rows=[r for r in pd.read_csv(DIR/'intraday.csv',float_precision='round_trip').itertuples(index=False,name=None)
          if r[0]==k and stamp(11,2)-OFFSET<=r[1]<stamp(12)-OFFSET]
    df=simulate(rows,leader.hours,market)
    print(leader.mix,leader.hours,len(market),metrics(df,'2026-11-02','2026-12-01'))
    df.to_csv(ROOT/'intraday_perps.csv',index=False,float_format='%.7f')


if __name__=='__main__':run()
