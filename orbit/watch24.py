"""Paper alerts only. No exchange credentials or order endpoints."""
import os,json,sqlite3,time,statistics,sys
from urllib.parse import urlencode
from urllib.request import urlopen
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone,timedelta
H=3600000
symbols="A AAVE ADA AERO ALGO APT AR ARB ASTER ATOM AVAX AXS BAT BCH BNB BTC CAKE CFX COMP CRV DASH DOGE DOT ENA ENS ETC ETH ETHFI FET FF FIL GENIUS GRAM GRT HBAR ICP INJ IOTA JASMY JST JUP KAIA KITE KMNO LDO LINK LTC MANA MET MORPHO NEAR NEO NIGHT ONDO OP PENDLE PENGU POL PUMP PYTH QNT RAY RENDER RUNE S SEI SENT SKY SOL STRK STX SUI SUN TAO THETA TIA TRUMP TRX TWT UNI VET VIRTUAL WIF WLD WLFI XLM XPL XRP XTZ ZEC ZRO 币安人生".split()
def stamp(t):
 return datetime.fromtimestamp(t/1000,timezone(timedelta(hours=5))).strftime('%d.%m.%Y %H:%M')
def api(s,interval='1h',**kw):
 q=urlencode(dict(symbol=s+'USDT',interval=interval,**kw))
 with urlopen('https://fapi.binance.com/fapi/v1/klines?'+q,timeout=12) as r:
  return [list(map(float,x)) for x in json.load(r)]
def hourly(s,t):
 a=api(s,limit=50)[-49:]
 if len(a)!=49 or any(x[0]!=t+(i-48)*H for i,x in enumerate(a)):raise ValueError('stale')
 return a
def weak(a):
 return a[-2][4]<=statistics.mean(x[4] for x in a[-49:-1])
def signal(s,a):
 p=a[-26:-2]
 _,o,h,l,c,_,_,v,_,_,buy,*_=a[-2]
 t,e=a[-1][:2]
 edge=max(x[2] for x in p)
 if not (h>edge>max(c,e) and c<o and h-c>=.65*(h-l) and v>=max(500000,1.5*statistics.median(x[7] for x in p)) and buy<=.45*v):return
 atr=statistics.mean(max(x[2],y[4])-min(x[3],y[4]) for x,y in zip(a[-15:-1],a[-16:-2]))
 sl=h+.15*atr
 if .004<=(sl-e)/e<=.03:
  return dict(s=s,t=int(t),entry=e,sl=sl,tp=e-2.5*(sl-e),low=e,high=e,status='OPEN',cursor=int(t))
def track(d,bars,now):
 end=d['t']+12*H
 for x in bars:
  t,o,h,l,c=x[:5]
  if t<d['cursor']:continue
  if t!=d['cursor'] or t>=end:break
  d.update(low=min(l,d['low']),high=max(h,d['high']))
  if h>=d['sl'] and l<=d['tp']:d['ambiguous']=True
  if h>=d['sl']:why,z='SL',max(o,d['sl'])
  elif l<=d['tp']:why,z='TP',d['tp']
  elif t+60000>now:break
  elif t+60000==end:why,z='TIME',c
  else:
   d['cursor']+=60000
   continue
  d.update(status=why,exit=z,exit_minute=int(t),net_pct=round(100*(1-z/d['entry'])-.16,4))
  break
 return d
def message(d):
 txt=f"ДЕМО SHORT {d['s']}USDT · {d['status']}\n{stamp(d['t'])} Ташкент · H1\nВход {d['entry']:.9g} · TP {d['tp']:.9g} · SL {d['sl']:.9g}"
 if d['status']=='OPEN':return txt+'\nЛожный пробой 24ч. До '+stamp(d['t']+12*H)
 return txt+f"\nВыход {d['exit']:.9g} · {stamp(d['exit_minute'])}\nДиапазон минутных свечей {d['low']:.9g}–{d['high']:.9g}\nМодель {d['net_pct']:+.3f}% без фандинга"
def init(path):
 db=sqlite3.connect(path)
 db.executescript('CREATE TABLE IF NOT EXISTS signals(id TEXT PRIMARY KEY,state TEXT);CREATE TABLE IF NOT EXISTS events(id TEXT PRIMARY KEY,body TEXT,sent INTEGER DEFAULT 0);')
 return db
def save(db,d,notify=True):
 k=f"{d['s']}-{d['t']}"
 with db:
  db.execute('INSERT OR REPLACE INTO signals VALUES(?,?)',(k,json.dumps(d)))
  if notify:
   cur=db.execute('INSERT OR IGNORE INTO events(id,body) VALUES(?,?)',(k+d['status'],message(d)))
   if cur.rowcount:print(message(d),flush=True)
def send(db):
 token=os.getenv('TELEGRAM_BOT_TOKEN')
 chat=os.getenv('TELEGRAM_CHAT_ID')
 if not (token and chat):return
 for k,body in db.execute('SELECT id,body FROM events WHERE sent=0 ORDER BY rowid').fetchall():
  try:
   with urlopen('https://api.telegram.org/bot'+token+'/sendMessage',urlencode(dict(chat_id=chat,text=body)).encode(),timeout=10) as r:
    if not json.load(r)['ok']:break
   with db:db.execute('UPDATE events SET sent=1 WHERE id=?',(k,))
  except Exception:
   print('Telegram unavailable',flush=True);break
def cycle(db,done):
 now=int(time.time()*1000)
 t=now//H*H
 active=set()
 for k,z in db.execute('SELECT * FROM signals').fetchall():
  d=json.loads(z)
  if d['status']!='OPEN' and d['exit_minute']<t:continue
  active.add(d['s'])
  if d['status']!='OPEN':continue
  try:
   bars=api(d['s'],'1m',startTime=d['cursor'],endTime=min(now,d['t']+12*H-1),limit=750)
   if not bars or bars[0][0]!=d['cursor']:raise ValueError('missing minutes')
   track(d,bars,now)
   save(db,d,d['status']!='OPEN')
  except Exception as ex:print('pending',k,type(ex).__name__,flush=True)
 send(db)
 if done==t:return done
 btc=hourly('BTC',t)
 if not weak(btc):
  print(stamp(t),'BTC filter blocked',btc[-2][4],flush=True)
  return t
 def check(s):
  try:return signal(s,hourly(s,t))
  except Exception:return False
 failures=0
 with ThreadPoolExecutor(8) as pool:
  for d in pool.map(check,[s for s in symbols if s not in active]):
   if d is False:failures+=1
   elif d and int(time.time()*1000)-t<300000:
    save(db,d)
   elif d:print('stale, skipped',d['s'],flush=True)
 send(db)
 print(stamp(t),'failed',failures,flush=True)
 return done if failures else t
if __name__=='__main__':
 db=init(os.getenv('WATCH_DB','watch24.sqlite'))
 done=None
 while True:
  try:done=cycle(db,done)
  except Exception as ex:
   print('feed unavailable',type(ex).__name__,flush=True)
   if '--once' in sys.argv:raise SystemExit(1)
  if '--once' in sys.argv:break
  time.sleep(20)
