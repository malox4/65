let state, page, busy=false
const $=s=>document.querySelector(s)
const dialog=$('dialog')
let key=location.hash.slice(1)||sessionStorage.keyOrbit||''
history.replaceState(null,'',location.pathname+location.search)
const pages=['Обзор','Поток данных','Агенты','Мировые события','Time Machine','Trade Lab','ULTRON','Исполнение','Исследования','Портфель','Управление','TradingView']
const strategies=['Импульс','Возврат к среднему','Пробой','Волатильность']
const fmt=x=>Number(x).toLocaleString('ru',{minimumFractionDigits:2,maximumFractionDigits:4})
const money=x=>x==null?'—':`<${x<0?'em':'i'}>${x>0?'+':''}${fmt(x)} $</${x<0?'em':'i'}>`
const esc=x=>String(x).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;')
const card=(title,body)=>`<section><h2>${title}</h2>${body}</section>`
const grid=(x,y)=>`<div class="grid">${x+y}</div>`
const row=(x,y)=>`<div class="row"><span>${x}</span><b>${y}</b></div>`
const rows=obj=>Object.entries(obj).map(a=>row(...a)).join('')
const stats=obj=>`<div class="stats">${Object.entries(obj).map(([a,b])=>`<section><small>${a}</small><b>${b}</b></section>`).join('')}</div>`
const button=(op,title,primary=false)=>`<button data-op="${op}" class="${primary?'primary':''}">${title}</button>`
const tools=(...items)=>'<div class="tools">'+items.join('')+'</div>'
const table=(heads,items)=>`<table><thead><tr>${heads.map(x=>'<th>'+x+'</th>').join('')}</tr></thead><tbody>${items.map(r=>'<tr>'+r.map(x=>'<td>'+x+'</td>').join('')+'</tr>').join('')}</tbody></table>`
const date=x=>new Date(x*1000).toLocaleString('ru')
const model=m=>strategies[m[0]]+' · '+m[1]
const yes=x=>x?'<i>PASS</i>':'<em>BLOCK</em>'
function chart(prices,fan=[],levels=[],candles=true){
 const data=prices.slice(-110), all=data.concat(fan.flat(),levels)
 const lo=Math.min(...all),hi=Math.max(...all), span=hi-lo||1
 const y=p=>270-240*(p-lo)/span, w=615/Math.max(1,data.length-1+(fan.length?60:0))
 const line=(a,start,color,opacity=1)=>`<polyline fill="none" stroke="${color}" stroke-width="2" opacity="${opacity}" points="${a.map((v,i)=>[(i+start)*w,y(v)].join(',')).join(' ')}"/>`
 let svg=''
 for(let i=0;i<5;i++){
  const p=lo+i*span/4
  svg+=`<path d="M0 ${y(p)}H620" stroke="#303644"/><text x="630" y="${y(p)+5}" fill="#aab2c6">${fmt(p)}</text>`
 }
 if(candles)data.forEach((p,i)=>{
  const prev=data[i-1]??p,c=p>=prev?'#74e9c3':'#ff899a'
  svg+=`<rect x="${i*w}" y="${Math.min(y(p),y(prev))}" width="${w*.72}" height="${Math.max(1,Math.abs(y(p)-y(prev)))}" fill="${c}"/>`
 })
 else svg+=line(data,0,'#b8afff')
 for(const a of fan)svg+=line(a,data.length-1,a.at(-1)>a[0]?'#74e9c3':'#ff899a',.34)
 levels.forEach((p,i)=>svg+=`<path d="M0 ${y(p)}H620" stroke="${['#74e9c3','#b8afff','#ff899a'][i]}" stroke-dasharray="6 5"/>`)
 return '<svg viewBox="0 0 765 296" role="img" aria-label="Динамика цены или результата">'+svg+'</svg>'
}
const chapters=[
 [0,'Командный центр','Проверьте источник, состояние модулей и капитал.'],
 [1,'Data Guardian','В последних строках демо одна перевёрнутая котировка. Она исключена из расчёта.'],
 [2,'Cognitive Core','Откройте результаты каждого модуля.'],
 [3,'Global Intelligence','Сравните ожидание и факт по CPI США.'],
 [3,'Intermarket','Сопоставьте реакции доллара, доходности и золота.'],
 [4,'Time Machine','Изучите альтернативные пути и долю незавершённых сценариев.'],
 [5,'Поиск возможности','Восстановите пример с вероятностью 60%. Ожидание составит +1,90 $.'],
 [6,'ULTRON','Проверьте лимиты до запуска.'],
 [7,'Сценарий A','Нажмите TP. Через 8 секунд результат составит +5,50 $ при исходных параметрах.'],
 [7,'Сценарий B','После закрытия A запустите SL. Это независимый результат −3,50 $.'],
 [7,'Сценарий C','Проверьте 35%. Ожидание −0,35 $ приводит к отказу.'],
 [8,'Research Lab','Запустите тест с независимой проверкой.'],
 [8,'Memory & Evolution','Сравните кандидата с эталоном. Откат доступен после смены модели.'],
 [9,'Портфель','Раскройте запись, чтобы проверить причины решения.'],
 [10,'Удалённый доступ','Подтвердите паузу. Для новых входов возобновите стратегии.'],
 [0,'Обзор','Результаты симуляции не подтверждают доходность стратегии.']
]
let chapter=-1
function guide(){
 if(chapter<0)return page===0?tools(button('tour0','Пройти 16 этапов демонстрации →')):''
 const [,title,desc]=chapters[chapter]
 return card((chapter+1)+' / 16 · '+title,desc+tools(chapter?button('tour'+(chapter-1),'Назад'):'',chapter<15?button('tour'+(chapter+1),'Далее',true):'',button('tour-1','Завершить')))
}
function barriers(fan,s){
 let hits=[0,0,0]
 for(const trace of fan.traces){
  let result=2
  for(const x of trace){
   if(x-trace[0]>=s.target){result=0;break}
   if(trace[0]-x>=s.stop){result=1;break}
  }
  hits[result]++
 }
 return card('Первое касание за 60 шагов · 40 видимых путей',rows({'Сначала TP':hits[0],'Сначала SL':hits[1],'Тайм-аут':hits[2]})+'<p>Расстояния от последней цены заданы в Trade Lab. Это отдельный расчёт по траекториям.</p>')
}
let report
function comparison(){
 if(!report)return card('TradingView · M15','Загрузите сохранённый отчёт по BTCUSDT и ETHUSDT. '+button('comparison','Показать результаты'))
 const parts=['BTC','ETH'].map(symbol=>{
  const a=report[symbol]
  return card(symbol+'USDT · '+a.start+' — '+a.end+' UTC',
   '<p>ORBIT отметил покупку на '+a.any_long+' из '+a.bars+' свечей. Совпадение означает покупку на той же свече. Конфликт означает продажу при покупке ORBIT.</p>'+
   table(['Индикатор','Long','Short','Совпало','Конфликт','До затрат, R','После, R','Только совпадения, R','Просадка, R'],
    a.rows.map(x=>[esc(x.name),x.long,x.short,x.match,x.conflict,fmt(x.gross),fmt(x.net),fmt(x.matched_net),fmt(x.dd)]))+
   '<details><summary>Сигналы Signal Mix PRO и причины</summary>'+
   table(['Открытие UTC','Сторона','Основание','Вход','ORBIT','До затрат, R'],a.pro.map(x=>[esc(x.time),x.side===1?'BUY':'SELL',esc(x.why),fmt(x.entry),x.orbit.map(i=>strategies[i]).join(', ')||'—',x.gross==null?'—':fmt(x.gross)]))+'</details>')
 })
 return card('Сравнение TradingView · исторический расчёт','<p>Перенос правил Pine на Python. Затраты за вход и выход вместе '+fmt(report.bps/100)+'%. 1R равен начальному риску сделки. Столбец совпадений использует выходы индикатора. Результаты не являются доходностью счёта.</p>')+parts.join('')
}

function render(){
 const {s,decision:d,data:a,orders,active,runs,models,paused}=state
 const {prices:p,source:src,fan}=a
 const demo=src==='demo', name=demo?'XAUUSD':src.toUpperCase()
 const last=p.at(-1), change=100*(last/p.at(-61)-1)
 const verdict=active?'FILLED':d.verdict
 const links=(...ids)=>tools(...ids.map(i=>button('go'+i,pages[i]+' →')))
 const log=()=>card('Журнал действий',state.log.map(([t,x])=>row(x,date(t))).join(''))
 const check=()=>card('Независимая проверка',Object.entries(d.checks).map(([k,v])=>row(k,yes(v))).join('')+`<div class="big">${verdict}</div><p>Допуск только для учебного XAUUSD. Реальные ордера отключены.</p>`)
 const candidate=()=>card('Учебная заявка · XAUUSD',rows({'Вход BUY':'2 358,00','Цель':fmt(2358+s.target),'Стоп':fmt(2358-s.stop),'Размер, унций':s.qty,'Издержки, $':fmt(s.fee+s.slip*s.qty),'Вероятность TP':s.prob+'%','Ожидание':money(d.ev)})+'<p>Вероятность задаётся вручную. Два исхода без тайм-аута.</p>')
 const scenarios=()=>tools(button('TP','Сценарий A · TP',true),button('SL','B · SL'),button('WAIT','C · проверка 35%'),button('reset','Вернуть параметры примера'))
 const summary=()=>stats({'Капитал DEMO':'10 000 $',[name]:fmt(last),'Решение':verdict,'Стратегии':paused?'Пауза':'Активны'})
 const markets={'DXY':'104,20   −0,12%','US10Y':'4,25%   −3,6 б.п.','EURUSD':'1,0720   +0,08%','BTCUSD':'64 380   +0,22%','S&P 500':'5 268   +0,10%'}
 const watch=()=>card('Рынки · пример',rows(markets))
 const current=models[src]||[0,16]
 const roles={'Data Guardian':a.rejected+' в карантине','Market Observer':fmt(change)+'% за 60 шагов','Macro Analyst':'CPI · пример −0,3 п.п.','Predictor':fan.groups[0]+'% роста','Strategy Factory':a.signals.filter(Boolean).length+' из 4','AI Scientist':runs.length?model(runs[0].candidate):'Нет экспериментов','ULTRON':d.verdict,'Execution':active?'FILLED':orders[0]?.kind||'Нет заявок'}
 $('nav').innerHTML=pages.map((x,i)=>`<a href="?p=${i}" data-op="go${i}" class="${page===i?'active':''}"><span>${String(i+1).padStart(2,'0')}</span>${x}</a>`).join('')
 $('h1').textContent=pages[page]
 $('#crumb').textContent='ORBIT   /   DEMO   /   '+name
 $('#pause').textContent=paused?'Возобновить стратегии':'Ⅱ  Пауза стратегий'
 $('#notice').textContent=state.note+'   ·   '+(demo?'Синтетические данные':src==='csv'?'Импорт CSV':'Снимок закрытых свечей 1m')+'   ·   LIVE выключен'
 let html=''
 if(page===0)html=summary()+grid(card(name+' · последние 110 значений',chart(p)+'<p>Столбцы соединяют соседние цены. Изменение за 60 шагов '+fmt(change)+'%.</p>'+links(1,4,5)),watch())+grid(card('Состояние модулей',rows(roles)),card('Торговый контур',rows({'Открыто':active?1:0,'Риск на вход':s.risk+'%','Ожидание XAU':money(d.ev),'Внешний ИИ':'Отключён'})+links(6,7)))
 if(page===1)html=card('Источник котировок',tools(button('demo','XAU · демо'),button('BTCUSDT','BTCUSDT · 1m'),button('ETHUSDT','ETHUSDT · 1m'),button('raw','Скачать оригинал'))+'<label>CSV без заголовка · timestamp в секундах,bid,ask · 80–5000 строк<input type="file" accept=".csv"></label><p>Для Binance обе цены равны закрытию. Спред неизвестен. В демо время отсчитывается от начала серии.</p><code>SHA-256 · '+a.digest+'</code>')+stats({'Принято':p.length,'Карантин':a.rejected,'Пропуски':a.gaps})+card('Журнал · последние 30 строк',table(['Время, с','Bid','Ask','Спред','Контроль'],a.audit.slice().reverse().map(([r,status])=>[...r.slice(0,3).map(esc),fmt(r[2]-r[1]),status==='PASS'?yes(true):'<em>'+esc(status)+'</em>'])))
 if(page===2)html=grid(card('Локальные модули · 8 ролей','<p>Данные → анализ → сценарии → риск → симуляция</p>'+Object.entries(roles).map(([k,v],i)=>row(button('go'+[1,0,3,4,5,8,6,7][i],k),v)).join('')),log())
 if(page===3){
 const series={DXY:[104.32,104.33,104.31,104.28,104.26,104.22,104.23,104.20],US10Y:[4.286,4.289,4.28,4.27,4.26,4.255,4.253,4.25],XAUUSD:[2354,2353,2355,2356,2357,2358,2357,2358]}
 html=stats({'CPI США · прогноз':'3,0%','Факт':'2,7%','Отклонение':'−0,3 п.п.','Публикация':'13:30 UTC'})+card('Реакция рынков · учебное событие','<p>Сопоставление по минутам после публикации. Совпадение движений не доказывает причинность. Событие не открывает сделку.</p>')+'<div class="stats">'+Object.entries(series).map(([k,v])=>card(k,chart(v,[],[],false)+row('Δ за 7 мин',fmt(v.at(-1)-v[0])))).join('')+'</div>'+watch()
 }
 if(page===4)html=grid(card(name+' · 60 шагов вперёд',chart(p,fan.traces)+'<p>Показаны 40 из 500 траекторий. Изменения случайно выбираются с возвращением из текущей выборки. Граница диапазона равна половине стандартного отклонения изменений × √60.</p>'),card('Распределение исходов',fan.groups.map((v,i)=>row(['Рост','Диапазон','Падение'][i],v+'%')+`<progress value="${v}" max="100"></progress>`).join('')+'<p>Без калибровки. Эти доли не задают вероятность TP.</p>'+links(5)))+candidate()
 if(page===5)html=grid(card('Сканер · '+name,strategies.map((x,i)=>row(x,a.signals[i]?'<i>Кандидат BUY</i>':'WAIT')).join('')+'<p>Окно 16 наблюдений. Сканер работает отдельно от фиксированной заявки из ролика.</p>'+links(8,6,7)),candidate())+card('Параметры сценария',fields(s,['prob','qty','fee','slip','target','stop'])+scenarios())
 if(page===6)html=grid(check(),candidate())+card('Лимиты DEMO',fields(s,['risk','exposure','cap','drawdown','maxdd','allowed'])+links(7))
 if(page===7){
 const o=active||orders[0], q=o?.s||s, price=active?.price??o?.exit??2358
 const line=Array.from({length:32},(_,i)=>2358+(price-2358)*i/31)
 html=card('Независимые сценарии XAUUSD',scenarios()+'<p>Каждый запуск моделирует один выбранный путь. Сценарии не меняют баланс. Пауза запрещает новые входы.</p>')+grid(card('Путь цены · DEMO',chart(equivalent().concat(line),[],[2358+q.target,2358,2358-q.stop])+row('Текущая цена',fmt(price))+row('Этап',!o?'Ожидание':o.kind==='WAIT'?'WAIT · отклонено':'Кандидат → допуск → исполнено'+(active?'':' → '+o.kind+' → закрыто'))+row(active?'Плавающий результат':'Результат',money(active?(price-2358)*q.qty-q.fee-q.slip*q.qty:o?.net))),check())+links(9)
 function equivalent(){return Array.from({length:72},(_,i)=>2358+.22*Math.sin(i*.8)*Math.cos(i*.33))}
 }

 if(page===8){
 const r=runs[0]
 html=card('Сравнение моделей · '+name,rows({'Эталон':model(current),'Издержки на единицу':fmt(s.fee+s.slip),'Объём выборки':p.length})+'<p>Гипотеза — длинная позиция на 6 шагов после сигнала. Подбор окна на первых 50%, выбор стратегии на следующих 25%, независимая проверка на последних 25%.</p>'+tools(button('run','Запустить тест',true),button('promote','Принять модель'),button('rollback','Откатить')))
 if(r)html+=card('Последний эксперимент · '+r.source+' · '+model(r.candidate),table(['Этап','Сделки','Успешные','Результат','Макс. спад'],[...r.stages,r.base].map((m,i)=>[['Train','Validation','OOS','Эталон OOS'][i],m.count,m.wins,money(m.net),fmt(m.dd)]))+chart(r.stages[2].curve,[],[],false)+row('Проверка',r.used?'Принята ранее':r.approved&&!r.gaps?'Есть улучшение':'Недостаточно доказательств')+'<p>Требуются минимум 5 сделок и положительный итог на каждом этапе, отсутствие пропусков и превосходство над эталоном на OOS. Повторные тесты могут привести к переобучению.</p><code>'+r.digest+'</code>')
 html+=card('История исследований',runs.map(r=>row(r.at+' · '+model(r.candidate),money(r.stages[2].net))).join('')||'Нет экспериментов')
 }
 if(page===9)html=stats({'TP · A':money(d.win),'SL · B':money(d.loss),'Входы':paused?'Пауза':'DEMO','LIVE':'—'})+card('Реестр сценариев','<p>Альтернативные исходы не суммируются. Нажмите на запись для просмотра расчёта.</p>'+ (orders.map(o=>`<details><summary>${date(o.start)} · ${o.kind} · ${money(o.net)}</summary>${rows({'Вероятность':o.s.prob+'%','Ожидание':money(o.decision.ev),'Объём':o.s.qty,'Цена выхода':o.exit||'—'})}${Object.entries(o.decision.checks).map(([k,v])=>row(k,yes(v))).join('')}</details>`).join('')||'Реестр пуст')+links(7))+log()
 if(page===10)html=summary()+grid(card('Удалённое управление','<p>Подключён общий сервер. Изменение паузы требует подтверждения и действует на всех устройствах. Обновление каждые 3 секунды.</p>'+tools(button('pause',paused?'Возобновить':'Пауза стратегий'),button('notify','Включить уведомления'),button('logout','Выйти'))+links(6,9)),log())
 if(page===11){
  $('#crumb').textContent='ORBIT   /   BTC + ETH   /   M15'
  $('#notice').textContent='Историческая проверка · параметры текущего демо не применяются'
  html=comparison()
 }
 if(page===8)html=links(11)+html
 if(page===4)html+=barriers(fan,s)
 $('article').innerHTML=guide()+html
}
function fields(s,keys){
 const titles={prob:'Вероятность TP, %',qty:'Объём, унций',fee:'Комиссия за сделку, $',slip:'Проскальзывание, $/унц.',target:'До цели, $',stop:'До стопа, $',risk:'Лимит риска, %',exposure:'Занято капитала, %',cap:'Лимит экспозиции, %',drawdown:'Просадка, %',maxdd:'Предел просадки, %',allowed:'Разрешить DEMO'}
 return '<form id="settings"><div class="fields">'+keys.map(k=>`<label>${titles[k]}<input name="${k}" ${k==='allowed'?'type="checkbox" '+(s[k]?'checked':''):'required type="number" min="0" step="any" value="'+s[k]+'"'}></label>`).join('')+'</div><button class="primary">Сохранить и пересчитать</button></form>'
}
async function api(op,extra={},poll=false){
 if(busy&&poll)return
 while(busy)await new Promise(resolve=>setTimeout(resolve,30))
 busy=true
 try{
 const res=await fetch('/api',{method:'POST',headers:{Authorization:'Bearer '+key},body:JSON.stringify({op,rev:state?.rev,...extra})})
 const result=await res.json()
 if(res.status===403){dialog.showModal();dialog.querySelector('p').textContent=result.error;return}
 if(!res.ok)throw Error(result.error)
 if(op==='comparison'){report=result;render();return}
 if(op==='raw'){
 const a=document.createElement('a')
 a.href=URL.createObjectURL(new Blob([JSON.stringify(result)]))
 a.download='market.json';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),2000);return
 }
 sessionStorage.keyOrbit=key
 const changed=state?.rev!==result.rev
 if(poll&&changed&&sessionStorage.alerts&&'Notification' in window&&Notification.permission==='granted'){try{new Notification('Orbit',{body:result.note})}catch{delete sessionStorage.alerts}}
 state=result
 if(!poll||changed||state.active&&page===7)render()
 }catch(e){$('#notice').textContent='Ошибка · '+e.message}
 finally{busy=false}
}
function go(n){
 page=pages[n]?n:0
 history.replaceState(null,'','?p='+page)
 if(state){render();$('nav .active').scrollIntoView({block:'nearest',inline:'center'});window.scrollTo(0,0)}
}
document.addEventListener('click',async event=>{
 const el=event.target.closest('[data-op],#pause')
 if(!el||!state)return
 event.preventDefault()
 const op=el.dataset.op||'pause'
 if(op.startsWith('tour')){
  chapter=+op.slice(4)
  return go(chapter<0?page:chapters[chapter][0])
 }
 if(op.startsWith('go')){chapter=-1;return go(+op.slice(2))}
 if(op==='logout'){sessionStorage.removeItem('keyOrbit');sessionStorage.removeItem('alerts');location.reload();return}
 if(op==='notify'){
 if(!('Notification' in window))return alert('Браузер не поддерживает уведомления')
 const ok=await Notification.requestPermission()==='granted'
 if(ok)sessionStorage.alerts='yes'
 return alert(ok?'Уведомления активны при открытой странице':'Нет разрешения')
 }
 if(op==='pause'&&!confirm('Изменить режим стратегий на всех устройствах?'))return
 if(op==='reset')return api('settings',{s:state.defaults})
 el.disabled=true
 await api(op)
 el.disabled=false
 if(['TP','SL','WAIT'].includes(op)&&state.active&&page!==7){chapter=-1;go(7)}
})
document.addEventListener('submit',e=>{
 e.preventDefault()
 if(e.target.id!=='settings'){key=$('dialog input').value;dialog.close();return api('get')}
 const s={...state.s}
 for(const x of e.target.querySelectorAll('input'))s[x.name]=x.type==='checkbox'?x.checked:+x.value
 api('settings',{s})
})
document.addEventListener('change',async e=>{
 const f=e.target.files?.[0]
 if(!f)return
 if(f.size>450000)return alert('Максимум 450 КБ')
 const rows=(await f.text()).trim().split(/\r?\n/).map(x=>x.split(',').map(v=>v.trim()))
 api('csv',{rows})
})
go(+new URLSearchParams(location.search).get('p'))
if(key)api('get');else dialog.showModal()
setInterval(()=>{if(state&&!busy&&!document.activeElement.matches('input')&&(state.active||Date.now()-window.last>=3000||!window.last)){window.last=Date.now();api('get',{},true)}},500)

