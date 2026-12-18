const fs=require('fs'),{PineTS}=require('pinets')
const specs={
lesson_brake_bar:[36,'brakeBot','brakeTop'],lesson_dr_setup:[40,'sigLong','sigShort'],
lesson_speed_tape:[38,'speedLong','speedShort'],lesson_matic_short:[39,'sweepLong','sweepShort'],
lesson_trendline_break:[79,'breakLong','breakShort'],lesson_liq_ob_map:[164,'sigLong','sigShort'],
lesson_level_defense:[129,'side'],lesson_limit_volume:[119,'side'],lesson_sessions_margin:[156,'side'],lesson_zoner_ribbon:[155,'side'],
liquidity_lesson:[55,'retestLong','retestShort'],liquidity_plan:[128,'phase == 3 and phase[1] == 2 ? dir : 0'],
ob_inside_lesson:[73,'ibBreakUp or classicBull','ibBreakDn or classicBear'],deltariver_clusters_lesson:[77,'longIdea','shortIdea'],
ultra_signals:[82,'sigL','sigS'],matematik_26:[58,'fireL','fireS'],zigzag_signals:[69,'buySig','sellSig'],
buy_sell_v1:[70,'flipUp','flipDn'],panda_scanner:[180,'rawDir'],lesson_signal_mix:[727,'rawLong','rawShort'],
zone_rank:[285,'sigDir'],mix_map_MIX_as_screenshot:[718,'longFire','shortFire'],mix_map:[669,'longFire','shortFire']}
async function run(name,set,size){
 const [end,up,dn]=specs[name]
 const data=JSON.parse(fs.readFileSync('inputs/'+set+'.json')).slice(0,size).map(([openTime,open,high,low,close,volume])=>({openTime,closeTime:openTime+899999,open,high,low,close,volume}))
 let src=fs.readFileSync('tv/'+name,'utf8').split('\n').slice(0,end).join('\n').replaceAll('syminfo.mintick','0.01').replaceAll('syminfo.tickerid','"BINANCE:BTCUSDT"').replaceAll('syminfo.ticker','"'+set.slice(0,3)+'USDT"').replaceAll('timeframe.in_seconds()','900').replace(/if useLtf[^]*?\/\/ fallback:/,'// fallback:')
 if(name==='zone_rank')src=src.replaceAll('$','USD').replace(/^htfBull = .*/m,'htfBull = 0')
 if(name.startsWith('mix_map'))src=src.replace(/htfTrend\(tf\) =>[^]*?f > s \? 1 : f < s \? -1 : 0/,'').replace('trend15 = htfTrend("15")','trend15 = trendChart').replace('trend4h = htfTrend(tf4h)',`var float fast4 = na
var float slow4 = na
if bar_index % 16 == 15
    fast4 := na(fast4) ? close : fast4 + 2.0 / 21 * (close - fast4)
    slow4 := na(slow4) ? close : slow4 + 2.0 / 51 * (close - slow4)
trend4h = fast4 > slow4 ? 1 : -1`)
 src+='\nplot('+(dn?'('+up+') ? 1 : ('+dn+') ? -1 : 0':up)+', "probe")\n'
 const r=await new PineTS(data,'','15',size).run(src)
 const v=r.plots.probe.data.map(x=>x.value||0)
 if(v.length!==size||v.some(x=>![-1,0,1].includes(x)))throw Error('unexpected result')
 console.log(name,set,v.filter(Boolean).length)
 if(size===20000)fs.writeFileSync('inputs/'+set+'_'+name+'.json',JSON.stringify(v))
}
;(async()=>{for(const n of process.argv.slice(4).length?process.argv.slice(4):Object.keys(specs))try{await run(n,process.argv[2],+process.argv[3])}catch(e){process.exitCode=1;console.log(n,'ERROR',e.message.slice(0,155))}})()
