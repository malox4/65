from sweep_data import pairs,quote,urlopen,ThreadPoolExecutor,Path
import json,sys
m=sys.argv[1]
folder=Path(m)
folder.mkdir(exist_ok=True)
base='https://fapi.binance.com/fapi/v1' if m=='perp' else 'https://api.binance.com/api/v3'
def fetch_recent(s):
 f=folder/(s+'.json')
 if f.exists():return
 try:
  a=json.load(urlopen(base+'/klines?symbol='+quote(s)+'USDT&interval=1h&limit=500&endTime=1797667199999',timeout=20))
  assert len(a)==500
  f.write_text(json.dumps(a))
 except Exception as e:print(s,e)
with ThreadPoolExecutor(6) as pool:list(pool.map(fetch_recent,pairs))
