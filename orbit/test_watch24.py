from watch24 import *
from pathlib import Path
from unittest.mock import patch
db=init(':memory:')
def read(s):return [list(map(float,x)) for x in json.loads(Path('perp/'+s+'.json').read_text())]
b=read('BTC')
hits=[]
for s in symbols:
 a=read(s)
 for j in range(48,len(a)-12):
  if not weak(b[j-48:j+1]):continue
  d=signal(s,a[j-48:j+1])
  if d:hits.append(d)
print('replay',[(d['s'],stamp(d['t'])) for d in hits])
assert set(d['s'] for d in hits)>={'LDO','WLFI','ETHFI','TIA','WLD'}
d=next(x for x in hits if x['s']=='LDO')
print(d)
assert abs(d['sl']-.1890739286)<1e-8 and abs(d['tp']-.17551518)<1e-6
save(db,d);save(db,d)
for h,l,w in [(.19,.17,'SL'),(.186,.17,'TP'),(.19,.18,'SL')]:
 x=track(d.copy(),[[d['t'],.1852,h,l,.185]],d['t']+60000)
 assert x['status']==w
 if l==.17 and h==.19:assert x['ambiguous']
bars=[[d['t']+60000*i,.1852,.186,.18,.185] for i in range(720)]
x=track(d.copy(),bars,d['t']+12*H)
assert x['status']=='TIME' and x['low']==.18
save(db,x);save(db,x)
assert db.execute('select count(*) from events').fetchone()[0]==2
with patch.dict(os.environ,TELEGRAM_BOT_TOKEN='dummy',TELEGRAM_CHAT_ID='1'),patch('watch24.urlopen') as req:
 req.side_effect=TimeoutError
 send(db)
 assert db.execute('select sum(sent) from events').fetchone()[0]==0
 req.side_effect=None
 req.return_value.__enter__.return_value.read.return_value=b'{"ok":true}'
 send(db);send(db)
 assert req.call_count==3
print('OK')
