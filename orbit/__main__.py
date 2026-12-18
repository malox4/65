import hashlib
import json
import os
import secrets
import sqlite3
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import engine as e

ROOT = Path(__file__).parent
DB = Path.home()/'.orbit65.sqlite3'
KEY = os.getenv('ORBIT_KEY') or secrets.token_urlsafe(24)
BOUNDS = dict(prob=(0,100),qty=(.001,100),fee=(0,10000),slip=(0,1000),
              target=(.01,1000),stop=(.01,1000),risk=(0,100),cap=(0,100),
              exposure=(0,100),drawdown=(0,100),maxdd=(0,100))


def initial():
    return dict(s=e.DEFAULT.copy(), paused=False, rev=0, runs=[], orders=[],
                models={}, history={}, note='Готово к проверке', active=None)


def dataset(db, rows, source):
    if not isinstance(rows,list) or not 80 <= len(rows) <= 5000:
        raise ValueError('Нужно от 80 до 5000 строк')
    good, audit, gaps = e.guardian(rows)
    if len(good)<80:
        raise ValueError('Недостаточно корректных записей')
    raw = json.dumps(rows,allow_nan=False)
    digest = hashlib.sha256(raw.encode()).hexdigest()
    db.execute('insert or ignore into raw values(?,?,?)',(digest,source,raw))
    prices = [x[1] for x in good]
    return dict(source=source, digest=digest, prices=prices, audit=list(zip(rows,audit))[-30:],
                rejected=len(rows)-len(good), gaps=gaps, fan=e.paths(prices),
                signals=[e.signal(prices,k,16) for k in range(4)])


def advance(st):
    order = st['active']
    if not order:
        return
    fraction = min(1,(time.time()-order['start'])/8)
    order['price'] = 2358+(order['exit']-2358)*fraction
    if fraction >= 1:
        st['orders'] = [order]+st['orders'][:99]
        st.update(active=None, note=order['kind']+' · сценарий закрыт', rev=st['rev']+1)


def action(st, req, db):
    op = req['op']
    data = st['data']
    if op == 'pause':
        st['paused'] = not st['paused']
        st['note'] = 'Новые входы остановлены' if st['paused'] else 'Стратегии возобновлены'
    elif op == 'settings':
        s = req['s']
        if s.keys()!=e.DEFAULT.keys() or type(s['allowed']) is not bool or any(
            type(s[k]) not in (int,float) or not lo<=s[k]<=hi for k,(lo,hi) in BOUNDS.items()):
            raise ValueError('Проверьте числовые поля и лимиты')
        st.update(s=s,note='Лимиты и параметры сохранены')
    elif op in ('demo','csv','BTCUSDT','ETHUSDT'):
        if op=='demo':
            rows=e.simulate()
        elif op=='csv':
            rows=req['rows']
        else:
            from bot.binance import fetch_klines
            bars=fetch_klines(op,'1m',901)
            rows=[[int(x.open_time.timestamp()),float(x.close),float(x.close)] for x in bars[:-1]]
        st.update(data=dataset(db,rows,op),note='Новая выборка · '+op)
    elif op in ('TP','SL','WAIT'):
        if st['active']:
            raise ValueError('Дождитесь закрытия сценария')
        s=st['s'].copy()
        if op=='WAIT':
            s['prob']=35
        decision=e.evaluate(s,st['paused'],data['source']=='demo')
        order=dict(kind=op, start=time.time(), s=s, decision=decision, digest=data['digest'])
        if decision['verdict']=='WAIT':
            order.update(kind='WAIT',net=None)
            st['orders']=[order]+st['orders'][:99]
            st['note']='WAIT · ордер не отправлен'
        elif op=='WAIT':
            raise ValueError('При этих настройках 35% дают допуск. Восстановите пример.')
        else:
            order.update(price=2358,exit=2358+(s['target'] if op=='TP' else -s['stop']),
                         net=decision['win' if op=='TP' else 'loss'])
            st.update(active=order,note='DEMO · открыта позиция')
    elif op in ('run','promote','rollback'):
        key=data['source']
        model=st['models'].get(key,[0,16])
        history=st['history'].setdefault(key,[])
        cost=st['s']['fee']+st['s']['slip']
        if op=='run':
            run=e.research(data['prices'],cost,model)
            run.update(digest=data['digest'],source=key,gaps=data['gaps'])
            st['runs']=[run]+st['runs'][:49]
            st['note']='Эксперимент сохранён'
        elif op=='promote':
            run=next(iter(st['runs']),{})
            if not (run.get('approved') and run['digest']==data['digest'] and
                    run['source']==key and run['champion']==model and run['cost']==cost and
                    not data['gaps'] and not run.get('used')):
                raise ValueError('Нет подтверждённого улучшения на текущей выборке')
            history.append(model)
            run['used']=True
            st['models'][key]=run['candidate']
            st['note']='Новая эталонная модель для исследований'
        elif history:
            st['models'][key]=history.pop()
            st['note']='Восстановлена предыдущая модель'
        else:
            raise ValueError('Нет предыдущей версии')
    else:
        raise ValueError('Неизвестная команда')
    st['rev']+=1


def process(req):
    if req['op']=='comparison':
        return json.loads((ROOT/'comparison.json').read_text(encoding='utf-8'))
    with sqlite3.connect(DB,timeout=30) as db:
        db.execute('begin immediate')
        db.execute('create table if not exists raw(digest text primary key,source text,body text)')
        db.execute('create table if not exists state(id integer primary key,body text)')
        db.execute('create table if not exists log(rev integer,ts real,event text,detail text)')
        row=db.execute('select body from state where id=1').fetchone()
        st=json.loads(row[0]) if row else initial()
        if not row:
            st['data']=dataset(db,e.simulate(),'demo')
        before=st['rev']
        advance(st)
        if req['op']=='raw':
            return json.loads(db.execute('select body from raw where digest=?',(st['data']['digest'],)).fetchone()[0])
        if req['op']!='get':
            if req.get('rev')!=st['rev']:
                raise ValueError('Состояние изменилось. Обновите страницу.')
            action(st,req,db)
        if not row or before!=st['rev']:
            db.execute('insert or replace into state values(1,?)',(json.dumps(st),))
            db.execute('insert into log values(?,?,?,?)',(st['rev'],time.time(),st['note'],
                json.dumps(dict(settings=st['s'],digest=st['data']['digest'],op=req['op'],
                                order=st['active'] or next(iter(st['orders']),None),run=st['runs'][:1]))))
        st['log']=db.execute('select ts,event from log order by rowid desc limit 15').fetchall()
        st['decision']=e.evaluate(st['s'],st['paused'],st['data']['source']=='demo')
        st['defaults']=e.DEFAULT
        st['runs']=st['runs'][:10]
        return st


class Handler(BaseHTTPRequestHandler):
    def reply(self,payload,status=200,mime='application/json'):
        body=payload if isinstance(payload,bytes) else json.dumps(payload,allow_nan=False).encode()
        self.send_response(status)
        self.send_header('Content-Type',mime+'; charset=utf-8')
        self.send_header('Cache-Control','no-store')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('X-Frame-Options','DENY')
        self.send_header('Content-Length',str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path not in ('/','/app.js','/style.css'):
            return self.reply({},404)
        name=self.path[1:] or 'index.html'
        self.reply((ROOT/name).read_bytes(),200,{'index.html':'text/html','app.js':'text/javascript','style.css':'text/css'}[name])

    def do_POST(self):
        if self.path!='/api' or not secrets.compare_digest(self.headers.get('Authorization','').encode(),('Bearer '+KEY).encode()):
            return self.reply({'error':'Нужен ключ из окна сервера'},403)
        try:
            n=int(self.headers.get('Content-Length','0'))
            if not 0<n<=500000:
                raise ValueError('Недопустимый размер запроса')
            result=process(json.loads(self.rfile.read(n)))
            self.reply(result)
        except (KeyError,ValueError,TypeError,OverflowError) as err:
            self.reply({'error':str(err)},400)
        except Exception:
            self.reply({'error':'Источник или хранилище недоступны. Проверьте соединение.'},503)


if __name__=='__main__':
    host=os.getenv('ORBIT_HOST','127.0.0.1')
    if host!='127.0.0.1' and len(os.getenv('ORBIT_KEY',''))<32:
        raise SystemExit('Для удалённого доступа задайте длинный ORBIT_KEY и используйте защищённый канал')
    server=ThreadingHTTPServer((host,8877),Handler)
    print(f'http://{host}:8877/#{KEY}',flush=True)
    server.serve_forever()
