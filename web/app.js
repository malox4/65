const INTERVALS = [
  ["1m", "1m"],
  ["3m", "3m"],
  ["5m", "5m"],
  ["15m", "15m"],
  ["30m", "30m"],
  ["1h", "1H"],
  ["2h", "2H"],
  ["4h", "4H"],
  ["6h", "6H"],
  ["8h", "8H"],
  ["12h", "12H"],
  ["1d", "1D"],
  ["3d", "3D"],
  ["1w", "1W"],
  ["1M", "1M"],
];
const STREAMS = {
  spot: "wss://data-stream.binance.vision/ws",
  futures: "wss://fstream.binance.com/ws",
};
const MARKET_LABEL = { spot: "Binance spot", futures: "Binance futures" };
const PAIRS = [
  "BTCUSDT", "ETHUSDT", "BNBUSDT", "XRPUSDT", "SOLUSDT", "DOGEUSDT", "ADAUSDT", "TRXUSDT",
  "AVAXUSDT", "SHIBUSDT", "LINKUSDT", "DOTUSDT", "BCHUSDT", "HBARUSDT", "LTCUSDT", "UNIUSDT",
  "NEARUSDT", "PEPEUSDT", "APTUSDT", "ICPUSDT", "ETCUSDT", "ATOMUSDT", "RENDERUSDT", "XLMUSDT",
  "FILUSDT", "VETUSDT", "IMXUSDT", "INJUSDT", "OPUSDT", "ARBUSDT", "TAOUSDT", "TIAUSDT",
  "SUIUSDT", "STXUSDT", "FETUSDT", "SEIUSDT", "AAVEUSDT", "GRTUSDT", "RUNEUSDT", "ALGOUSDT",
  "QNTUSDT", "WLDUSDT", "BONKUSDT", "FLOKIUSDT", "WIFUSDT", "ONDOUSDT", "ENAUSDT", "HYPEUSDT",
  "POLUSDT", "STRKUSDT",
];
const DAILY = new Set(["1d", "3d", "1w", "1M"]);

const INTERVAL_SECONDS = {
  "1m": 60, "3m": 180, "5m": 300, "15m": 900, "30m": 1800, "1h": 3600, "2h": 7200, "4h": 14400, "6h": 21600, "8h": 28800, "12h": 43200,
};
const MIN_COIN_SAMPLE = 8;
const SVG_NS = "http://www.w3.org/2000/svg";
const guides = [];
const paperGuides = [];
const tradeLines = [];

const state = {
  symbol: "BTCUSDT",
  interval: "15m",
  market: "spot",
  bars: [],
  signal: null,
  signalNote: "",
  scan: null,
  stats: null,
  families: null,
  corr: null,
  news: null,
  equityChart: null,
  draw: null,
  socket: null,
  loadingOlder: false,
  historyDone: false,
  shownTrade: null,
  view: "chart",
  tradeId: null,
  paper: null,
  returnSymbol: "BTCUSDT",
  returnInterval: "15m",
  pinned: false,
};

let requestId = 0;
let liveToken = 0;

const legend = document.getElementById("legend");
const live = document.getElementById("live");
const chart = LightweightCharts.createChart(document.getElementById("chart"), {
  autoSize: true,
  layout: {
    background: { type: "solid", color: "#0B0E11" },
    textColor: "#848E9C",
    fontFamily: "Segoe UI, Arial, sans-serif",
    fontSize: 12,
  },
  grid: {
    vertLines: { color: "rgba(43, 49, 57, 0.7)" },
    horzLines: { color: "rgba(43, 49, 57, 0.7)" },
  },
  rightPriceScale: {
    borderColor: "#2B3139",
    scaleMargins: { top: 0.08, bottom: 0.22 },
  },
  timeScale: {
    borderColor: "#2B3139",
    timeVisible: true,
    secondsVisible: false,
    rightOffset: 6,
    barSpacing: 8,
  },
  crosshair: {
    mode: LightweightCharts.CrosshairMode.Normal,
    vertLine: {
      color: "#5E6673",
      style: LightweightCharts.LineStyle.LargeDashed,
      labelBackgroundColor: "#2B3139",
    },
    horzLine: {
      color: "#5E6673",
      style: LightweightCharts.LineStyle.LargeDashed,
      labelBackgroundColor: "#2B3139",
    },
  },
});

const candleSeries = chart.addCandlestickSeries({
  upColor: "#0ECB81",
  downColor: "#F6465D",
  borderVisible: false,
  wickUpColor: "#0ECB81",
  wickDownColor: "#F6465D",
  autoscaleInfoProvider: (original) => {
    const base = original();
    const trade = state.view === "trades" ? currentTrade() : null;
    if (!base || !trade) return base;
    const prices = [trade.entry, trade.stop, trade.target];
    if (trade.status !== "open") prices.push(trade.exit);
    const levels = prices.map(Number).filter((price) => price > 0);
    if (!levels.length) return base;
    const extra = (Math.max(...levels) - Math.min(...levels)) * 0.08;
    return {
      priceRange: {
        minValue: Math.min(base.priceRange.minValue, ...levels) - extra,
        maxValue: Math.max(base.priceRange.maxValue, ...levels) + extra,
      },
    };
  },
});

const volumeSeries = chart.addHistogramSeries({
  priceScaleId: "volume",
  priceFormat: { type: "volume" },
  priceLineVisible: false,
  lastValueVisible: false,
});

chart.priceScale("volume").applyOptions({
  scaleMargins: { top: 0.8, bottom: 0 },
});

chart.subscribeCrosshairMove((param) => {
  const bar = param.seriesData.get(candleSeries);
  renderLegend(bar || state.bars.at(-1));
});

chart.timeScale().subscribeVisibleLogicalRangeChange(() => positionOverlays());
new ResizeObserver(() => positionOverlays()).observe(document.getElementById("stage"));

chart.timeScale().subscribeVisibleLogicalRangeChange(async (range) => {
  if (!range || state.loadingOlder || state.historyDone || state.bars.length === 0) return;
  if (range.from > 15) return;
  state.loadingOlder = true;
  const oldest = state.bars[0].openTime;
  try {
    const older = await getJson(
      `/api/klines?symbol=${state.symbol}&interval=${state.interval}&market=${state.market}&limit=500&endTime=${oldest * 1000 - 1}`,
    );
    const seen = new Set(state.bars.map((bar) => String(bar.time)));
    const fresh = older
      .map((bar) => decorate(bar))
      .filter((bar) => !seen.has(String(bar.time)) && stamp(bar.time) < stamp(state.bars[0].time));
    if (fresh.length === 0) {
      state.historyDone = true;
      return;
    }
    const added = fresh.length;
    const visible = chart.timeScale().getVisibleLogicalRange();
    state.bars = fresh.concat(state.bars);
    paint();
    redrawChart();
    if (visible) {
      chart.timeScale().setVisibleLogicalRange({
        from: visible.from + added,
        to: visible.to + added,
      });
    }
  } catch (error) {
    setLive(error.message);
  } finally {
    state.loadingOlder = false;
  }
});

document.getElementById("markets").addEventListener("click", (event) => {
  const button = event.target.closest("[data-market]");
  if (!button || button.dataset.market === state.market) return;
  leaveOtherViews();
  load(state.symbol, state.interval, button.dataset.market);
});

document.getElementById("views").addEventListener("click", (event) => {
  const button = event.target.closest("[data-view]");
  if (!button || button.dataset.view === state.view) return;
  setView(button.dataset.view);
});

document.getElementById("symbol-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const symbol = document.getElementById("symbol").value.toUpperCase().replace("/", "").trim();
  if (!symbol) return;
  leaveOtherViews();
  load(symbol, state.interval);
});

const intervalBar = document.getElementById("intervals");
for (const [value, label] of INTERVALS) {
  const button = document.createElement("button");
  button.type = "button";
  button.className = "interval";
  button.dataset.interval = value;
  button.textContent = label;
  button.addEventListener("click", () => {
    leaveOtherViews();
    load(state.symbol, value);
  });
  intervalBar.append(button);
}

const pairBar = document.getElementById("pairs");
renderPairs(PAIRS);

function renderPairs(symbols) {
  const names = symbols.filter((symbol, index) => symbols.indexOf(symbol) === index);
  const current = [...pairBar.querySelectorAll(".pair")].map((button) => button.dataset.pair);
  if (current.join() === names.join()) return;
  pairBar.replaceChildren();
  for (const pair of names) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "pair";
    button.dataset.pair = pair;
    button.textContent = pair.replace("USDT", "");
    button.addEventListener("click", () => {
      leaveOtherViews();
      load(pair, state.interval, state.market);
    });
    pairBar.append(button);
  }
  markActive();
}

load(state.symbol, state.interval);
setInterval(() => {
  refreshTicker().catch(() => {});
}, 15000);

async function load(symbol, interval, market = state.market, endTime = null) {
  const id = ++requestId;
  stopLive();
  state.symbol = symbol;
  state.interval = interval;
  state.market = market;
  state.historyDone = false;
  state.pinned = endTime != null;
  document.getElementById("symbol").value = symbol;
  document.title = `${prettySymbol(symbol)} — ${MARKET_LABEL[market]}`;
  markActive();
  chart.applyOptions({
    timeScale: { timeVisible: !DAILY.has(interval), secondsVisible: false },
  });
  setLive("загрузка");
  if (state.signal?.symbol !== symbol) state.signal = null;
  try {
    let candles = `/api/klines?symbol=${symbol}&interval=${interval}&market=${market}&limit=500`;
    if (endTime) candles += `&endTime=${endTime}`;
    const [ticker, bars] = await Promise.all([
      getJson(`/api/ticker?symbol=${symbol}&market=${market}`),
      getJson(candles),
    ]);
    if (id !== requestId) return;
    state.bars = bars.map((bar) => decorate(bar));
    applyPriceFormat(state.bars.at(-1)?.close);
    paint();
    renderTicker(ticker);
    renderLegend(state.bars.at(-1));
    if (state.view === "trades") {
      const trade = currentTrade();
      if (trade && trade.symbol === state.symbol) paintTrade(trade, true);
      else clearTradePaint();
      if (state.pinned) setLive(MARKET_LABEL[state.market]);
      else startLive();
    } else {
      refreshDrawings();
      const count = state.bars.length;
      chart.timeScale().setVisibleLogicalRange({ from: Math.max(0, count - 120), to: count + 5 });
      startLive();
      refreshSignal().catch(() => {});
    }
  } catch (error) {
    if (id !== requestId) return;
    setLive(error.message);
    legend.textContent = `${prettySymbol(symbol)} · ${market === "futures" ? "фьючерс" : "спот"} · ${error.message}`;
  }
}

function applyPriceFormat(price) {
  const abs = Math.abs(Number(price));
  const precision = abs >= 1000 ? 2 : abs >= 1 ? 4 : abs > 0 ? Math.min(10, Math.ceil(-Math.log10(abs)) + 3) : 2;
  candleSeries.applyOptions({
    priceFormat: { type: "price", precision, minMove: 10 ** -precision },
  });
}

function paint() {
  candleSeries.setData(state.bars.map(toCandle));
  volumeSeries.setData(state.bars.map(toVolume));
}

function redrawChart() {
  if (state.view !== "trades") {
    refreshDrawings();
    return;
  }
  const trade = currentTrade();
  if (trade && trade.symbol === state.symbol) paintTrade(trade, false);
}

async function refreshSignal() {
  if (state.view !== "chart" || state.market !== "spot") {
    refreshDrawings();
    return;
  }
  const symbol = state.symbol;
  try {
    const [coin, live] = await Promise.all([
      getJson(`/api/strategy/coin?symbol=${symbol}`),
      getJson(`/api/correlation/coin?symbol=${symbol}`).catch(() => null),
    ]);
    if (symbol !== state.symbol) return;
    state.signal = coin.error ? null : coin;
    state.signalNote = coin.error || "";
    if (state.signal && live && !live.error) state.signal.liveCorr = live;
  } catch (error) {
    if (symbol !== state.symbol) return;
    state.signal = null;
    state.signalNote = error.message;
  }
  refreshDrawings();
}

function currentSignal() {
  if (state.view !== "chart" || state.market !== "spot") return null;
  return state.signal?.symbol === state.symbol ? state.signal : null;
}

function refreshDrawings() {
  const coin = currentSignal();
  const strong = coin?.strong.find((item) => item.paperEligible && item.outcome.status === "active") || null;
  const watch = coin && !strong ? pickWatch(coin.watch) : null;
  const map = coin?.map?.ok ? coin.map : null;
  candleSeries.setMarkers(coin ? signalMarkers(coin, map) : []);
  setGuides(strong, watch, map);
  renderAlert(coin, strong, watch, map);
  state.draw = coin ? {
    watch: coin.watch.filter((item) => item.boxHigh != null),
    map,
  } : null;
  requestAnimationFrame(positionOverlays);
}

function pickWatch(items) {
  return [...items].sort((left, right) => left.missing.length - right.missing.length)[0] || null;
}

function barTime(unix) {
  const seconds = INTERVAL_SECONDS[state.interval];
  if (!seconds || !state.bars.length) return null;
  const time = Math.floor(unix / seconds) * seconds;
  if (time < stamp(state.bars[0].time) || time > stamp(state.bars.at(-1).time)) return null;
  return time;
}

function signalMarkers(coin, map) {
  const markers = [];
  const outcomeName = { target: "цель", stop: "стоп", time: "время" };
  for (const item of coin.strong.concat(coin.recent)) {
    const long = item.side > 0;
    const time = barTime(item.entryTime - 1);
    if (time == null) continue;
    const done = outcomeName[item.outcome.status];
    markers.push({
      time,
      position: long ? "belowBar" : "aboveBar",
      color: long ? "#0ECB81" : "#F6465D",
      shape: long ? "arrowUp" : "arrowDown",
      text: done ? `${item.letter} был сильный` : `${item.letter} сильный`,
    });
    const exit = item.outcome.time != null ? barTime(item.outcome.time) : null;
    if (done && exit != null) {
      markers.push({
        time: exit,
        position: long ? "aboveBar" : "belowBar",
        color: item.outcome.status === "target" ? "#0ECB81" : item.outcome.status === "stop" ? "#F6465D" : "#848E9C",
        shape: "circle",
        text: done,
      });
    }
  }
  if (map?.events) {
    for (const event of map.events) {
      const time = barTime(event.time);
      if (time == null) continue;
      const long = event.side > 0;
      const color = event.kind === "sweep" ? "#C99400" : event.kind === "choch" ? "#F0B90B" : long ? "#0ECB81" : "#F6465D";
      markers.push({
        time,
        position: long ? "belowBar" : "aboveBar",
        color,
        shape: event.kind === "sweep" ? "circle" : long ? "arrowUp" : "arrowDown",
        text: event.title,
      });
    }
  }
  const unique = new Map();
  for (const marker of markers) unique.set(String(marker.time) + marker.position + (marker.text || ""), marker);
  return [...unique.values()].sort((left, right) => left.time - right.time);
}

function positionOverlays() {
  const svg = document.getElementById("figures");
  const width = svg.clientWidth;
  const height = svg.clientHeight;
  svg.setAttribute("viewBox", `0 0 ${width} ${height}`);
  svg.replaceChildren();
  const model = state.draw;
  if (!model || !width || !state.bars.length) return;
  for (const item of model.watch || []) {
    drawSvgBox(svg, item.since, item.boxHigh, item.boxLow, {
      fill: item.ready ? "rgba(240, 185, 11, 0.14)" : "rgba(240, 185, 11, 0.06)",
      stroke: "#F0B90B",
      dash: "5 4",
      label: item.ready ? "сжатие · пробой даст сильный сигнал" : "сжатие · может стать сильным",
      labelColor: "#F0B90B",
    });
  }
  const map = model.map;
  if (!map) return;
  for (const box of map.boxes || []) {
    const style = mapBoxStyle(box);
    drawSvgBox(svg, box.since, box.top, box.bottom, style);
  }
  const dbl = map.pending || {};
  if (dbl.doubleUp) drawNeck(svg, dbl.doubleUp.neck, "#0ECB81", "шея · двойное дно");
  if (dbl.doubleDn) drawNeck(svg, dbl.doubleDn.neck, "#F6465D", "шея · двойная вершина");
  if (map.fib) {
    const fib = map.fib;
    const since = fib.side < 0 ? fib.highTime : fib.lowTime;
    drawSvgBox(svg, since, fib.zoneHi, fib.zoneLo, {
      fill: fib.signal ? "rgba(139, 92, 246, 0.22)" : fib.inZone ? "rgba(139, 92, 246, 0.14)" : "rgba(139, 92, 246, 0.07)",
      stroke: "#8B5CF6",
      dash: fib.signal ? "" : "4 3",
      label: `SK Fib ${fib.side < 0 ? "шорт" : "лонг"} 0.5–0.786 · ${fib.state}`,
      labelColor: "#A78BFA",
    });
  }
  if (map.ghost) drawGhostCandle(svg, map.ghost);
}

function mapBoxStyle(box) {
  if (box.kind === "squeeze") {
    return { fill: "rgba(240, 185, 11, 0.1)", stroke: "#F0B90B", dash: "5 4", label: box.text, labelColor: "#F0B90B" };
  }
  if (box.kind === "ob") {
    const green = box.side > 0;
    return {
      fill: green ? "rgba(14, 203, 129, 0.12)" : "rgba(246, 70, 93, 0.12)",
      stroke: green ? "#0ECB81" : "#F6465D",
      dash: "",
      label: box.text,
      labelColor: green ? "#0ECB81" : "#F6465D",
    };
  }
  const green = box.side > 0;
  return {
    fill: green ? "rgba(14, 203, 129, 0.08)" : "rgba(246, 70, 93, 0.08)",
    stroke: green ? "rgba(14, 203, 129, 0.7)" : "rgba(246, 70, 93, 0.7)",
    dash: "3 3",
    label: box.text,
    labelColor: green ? "#0ECB81" : "#F6465D",
  };
}

function drawSvgBox(svg, sinceUnix, top, bottom, style) {
  const start = barTime(sinceUnix);
  const x1 = start == null ? null : chart.timeScale().timeToCoordinate(start);
  const x2 = chart.timeScale().timeToCoordinate(state.bars.at(-1).time);
  const y1 = candleSeries.priceToCoordinate(top);
  const y2 = candleSeries.priceToCoordinate(bottom);
  if ([x1, x2, y1, y2].some((value) => value == null)) return;
  const rect = document.createElementNS(SVG_NS, "rect");
  rect.setAttribute("x", String(Math.min(x1, x2)));
  rect.setAttribute("y", String(Math.min(y1, y2)));
  rect.setAttribute("width", String(Math.max(4, Math.abs(x2 - x1) + 8)));
  rect.setAttribute("height", String(Math.max(2, Math.abs(y2 - y1))));
  rect.setAttribute("fill", style.fill);
  rect.setAttribute("stroke", style.stroke);
  if (style.dash) rect.setAttribute("stroke-dasharray", style.dash);
  svg.appendChild(rect);
  if (style.label) {
    const text = document.createElementNS(SVG_NS, "text");
    text.setAttribute("x", String(Math.min(x1, x2) + 4));
    text.setAttribute("y", String(Math.min(y1, y2) - 5));
    text.setAttribute("fill", style.labelColor || style.stroke);
    text.setAttribute("font-size", "11");
    text.textContent = style.label;
    svg.appendChild(text);
  }
}

function drawNeck(svg, price, color, label) {
  const x1 = chart.timeScale().timeToCoordinate(state.bars[Math.max(0, state.bars.length - 40)].time);
  const x2 = chart.timeScale().timeToCoordinate(state.bars.at(-1).time);
  const y = candleSeries.priceToCoordinate(price);
  if ([x1, x2, y].some((value) => value == null)) return;
  const line = document.createElementNS(SVG_NS, "line");
  line.setAttribute("x1", String(x1));
  line.setAttribute("x2", String(x2 + 24));
  line.setAttribute("y1", String(y));
  line.setAttribute("y2", String(y));
  line.setAttribute("stroke", color);
  line.setAttribute("stroke-dasharray", "6 4");
  line.setAttribute("stroke-width", "1.5");
  svg.appendChild(line);
  const text = document.createElementNS(SVG_NS, "text");
  text.setAttribute("x", String(x2 + 6));
  text.setAttribute("y", String(y - 4));
  text.setAttribute("fill", color);
  text.setAttribute("font-size", "11");
  text.textContent = label;
  svg.appendChild(text);
}

function drawGhostCandle(svg, ghost) {
  const last = state.bars.at(-1);
  if (!last) return;
  const step = INTERVAL_SECONDS[state.interval] || 900;
  const t0 = stamp(last.time) + step;
  const t1 = t0 + step;
  // приближаем координаты «следующей» свечи справа от последней
  const xLast = chart.timeScale().timeToCoordinate(last.time);
  const xPrev = state.bars.length > 1 ? chart.timeScale().timeToCoordinate(state.bars.at(-2).time) : null;
  if (xLast == null) return;
  const width = xPrev == null ? 8 : Math.max(4, Math.abs(xLast - xPrev) * 0.7);
  const x = xLast + (xPrev == null ? 12 : Math.abs(xLast - xPrev));
  const yO = candleSeries.priceToCoordinate(ghost.open);
  const yH = candleSeries.priceToCoordinate(ghost.high);
  const yL = candleSeries.priceToCoordinate(ghost.low);
  const yC = candleSeries.priceToCoordinate(ghost.close);
  if ([yO, yH, yL, yC].some((value) => value == null)) return;
  const color = ghost.bull ? "#0ECB81" : "#F6465D";
  const wick = document.createElementNS(SVG_NS, "line");
  wick.setAttribute("x1", String(x + width / 2));
  wick.setAttribute("x2", String(x + width / 2));
  wick.setAttribute("y1", String(yH));
  wick.setAttribute("y2", String(yL));
  wick.setAttribute("stroke", color);
  wick.setAttribute("stroke-width", "2");
  wick.setAttribute("opacity", "0.85");
  svg.appendChild(wick);
  const bodyTop = Math.min(yO, yC);
  const bodyBot = Math.max(yO, yC);
  const body = document.createElementNS(SVG_NS, "rect");
  body.setAttribute("x", String(x));
  body.setAttribute("y", String(bodyTop));
  body.setAttribute("width", String(width));
  body.setAttribute("height", String(Math.max(2, bodyBot - bodyTop)));
  body.setAttribute("fill", ghost.bull ? "rgba(14, 203, 129, 0.45)" : "rgba(246, 70, 93, 0.45)");
  body.setAttribute("stroke", color);
  body.setAttribute("stroke-width", "1.5");
  svg.appendChild(body);
  const text = document.createElementNS(SVG_NS, "text");
  text.setAttribute("x", String(x + width + 4));
  text.setAttribute("y", String(ghost.bull ? yH : yL));
  text.setAttribute("fill", color);
  text.setAttribute("font-size", "11");
  text.textContent = ghost.text || "потенц. свеча";
  svg.appendChild(text);
  void t1;
}

function leaveOtherViews() {
  if (state.view === "chart") return;
  state.view = "chart";
  document.body.classList.remove("trades", "strategy");
  markViews();
  clearTradePaint();
  state.draw = null;
}

function setView(view) {
  if (view === state.view) return;
  const from = state.view;
  if (view === "trades" && from === "chart") {
    state.returnSymbol = state.symbol;
    state.returnInterval = state.interval;
  }
  state.view = view;
  document.body.classList.toggle("trades", view === "trades");
  document.body.classList.toggle("strategy", view === "strategy");
  markViews();
  if (view === "strategy") {
    clearTradePaint();
    openStrategy();
    return;
  }
  if (view === "trades") {
    setGuides(null);
    setPaperGuides(null);
    state.draw = null;
    positionOverlays();
    const trades = journalTrades(state.paper || {});
    const trade = trades.find((item) => item.id === state.tradeId) || trades[0];
    if (trade) openTrade(trade);
    else renderJournal(state.paper || {});
    return;
  }
  clearTradePaint();
  candleSeries.setMarkers([]);
  if (from === "trades") load(state.returnSymbol || state.symbol, state.returnInterval || state.interval, state.market);
  else load(state.symbol, state.interval, state.market);
}

function markViews() {
  for (const button of document.querySelectorAll(".view")) {
    button.classList.toggle("active", button.dataset.view === state.view);
  }
}

function journalTrades(paper) {
  const open = [...(paper.positions || [])].sort((left, right) => right.id - left.id);
  const seen = new Set(open.map((trade) => trade.id));
  return open.concat((paper.trades || []).filter((trade) => !seen.has(trade.id)));
}

function currentTrade() {
  return journalTrades(state.paper || {}).find((trade) => trade.id === state.tradeId) || null;
}

function tradeExitUnix(trade) {
  if (!trade?.closedAt) return null;
  const ms = Date.parse(trade.closedAt);
  return Number.isFinite(ms) ? Math.floor(ms / 1000) : null;
}

function tradeStatus(trade) {
  if (trade.status === "open") return "открыта";
  if (trade.status === "target") return "выход по цели";
  if (trade.status === "time") return "выход по времени";
  return "выход по стопу";
}

function renderJournal(paper) {
  const list = document.getElementById("journal-list");
  const title = document.querySelector("#journal strong");
  if (paper.equity != null) title.textContent = `Сделки · ${money(paper.equity)} USDT`;
  const trades = journalTrades(paper);
  list.replaceChildren();
  if (!trades.length) {
    const empty = document.createElement("p");
    empty.className = "desk-note";
    empty.style.padding = "10px 12px";
    empty.textContent = "Сделок пока нет";
    list.append(empty);
    return;
  }
  for (const trade of trades) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = `trade${trade.id === state.tradeId ? " active" : ""}`;
    const side = trade.side === "short" ? "Шорт" : "Лонг";
    const heading = document.createElement("b");
    heading.className = trade.side === "short" ? "down" : "up";
    heading.textContent = `${prettySymbol(trade.symbol)} · ${side} · ${tradeStatus(trade)}`;
    const when = document.createElement("span");
    const entered = trade.entryTime ? clock(trade.entryTime) : "";
    const left = tradeExitUnix(trade);
    when.textContent = left ? `${entered} → ${clock(left)}` : entered;
    const detail = document.createElement("span");
    if (trade.status === "open") {
      detail.textContent = `Вход ${formatPrice(trade.entry)} · стоп ${formatPrice(trade.stop)} · цель ${formatPrice(trade.target)} · сейчас ${signedMoney(trade.unrealized || 0)}`;
    } else {
      detail.textContent = `Вход ${formatPrice(trade.entry)} · выход ${formatPrice(trade.exit)} · ${signedMoney(trade.pnl)} · план ${formatPrice(trade.stop)} / ${formatPrice(trade.target)}`;
    }
    button.append(heading, when, detail);
    button.addEventListener("click", () => openTrade(trade));
    list.append(button);
  }
}

function openTrade(trade) {
  state.tradeId = trade.id;
  renderJournal(state.paper || {});
  const exit = tradeExitUnix(trade);
  const endTime = exit ? (exit + 45 * 60) * 1000 : null;
  load(trade.symbol, "1m", "spot", endTime);
}

function nearestBar(unix) {
  if (unix == null || !state.bars.length) return null;
  let best = null;
  let gap = Infinity;
  for (const bar of state.bars) {
    const next = Math.abs(stamp(bar.time) - unix);
    if (next < gap) {
      gap = next;
      best = bar.time;
    }
  }
  return gap <= 120 ? best : null;
}

function clearTradePaint() {
  while (tradeLines.length) candleSeries.removePriceLine(tradeLines.pop());
}

function paintTrade(trade, focus) {
  clearTradePaint();
  setGuides(null);
  setPaperGuides(null);
  if (state.draw) {
    state.draw = null;
    positionOverlays();
  }
  const markers = [];
  const entryTime = nearestBar(trade.entryTime);
  if (entryTime != null) {
    markers.push({
      time: entryTime,
      position: trade.side === "long" ? "belowBar" : "aboveBar",
      color: "#F0B90B",
      shape: trade.side === "long" ? "arrowUp" : "arrowDown",
      text: "вход",
    });
  }
  const exitUnix = tradeExitUnix(trade);
  const exitTime = nearestBar(exitUnix);
  if (exitTime != null) {
    const how = trade.status === "target" ? "цель" : trade.status === "time" ? "время" : "стоп";
    markers.push({
      time: exitTime,
      position: trade.side === "long" ? "aboveBar" : "belowBar",
      color: Number(trade.pnl) > 0 ? "#0ECB81" : "#F6465D",
      shape: trade.side === "long" ? "arrowDown" : "arrowUp",
      text: `выход · ${how}`,
    });
  }
  markers.sort((left, right) => stamp(left.time) - stamp(right.time));
  candleSeries.setMarkers(markers);
  const add = (price, color, title) => tradeLines.push(candleSeries.createPriceLine({
    price,
    color,
    title,
    lineWidth: 1,
    lineStyle: LightweightCharts.LineStyle.Dashed,
    axisLabelVisible: true,
  }));
  add(trade.entry, "#F0B90B", "вход");
  if (trade.status === "open") {
    add(trade.stop, "#F6465D", "выход по стопу");
    add(trade.target, "#0ECB81", "выход по цели");
  } else if (trade.status === "stop") {
    add(trade.stop, "#F6465D", "выход");
    add(trade.target, "#0ECB81", "цель");
  } else if (trade.status === "target") {
    add(trade.stop, "#F6465D", "стоп");
    add(trade.target, "#0ECB81", "выход");
  } else {
    add(trade.stop, "#F6465D", "стоп");
    add(trade.target, "#0ECB81", "цель");
    if (trade.exit != null) add(trade.exit, "#F0B90B", "выход");
  }
  renderTradeAlert(trade);
  if (focus) focusTrade(trade);
}

function focusTrade(trade) {
  if (!state.bars.length) return;
  const first = stamp(state.bars[0].time);
  const last = stamp(state.bars.at(-1).time);
  const entry = trade.entryTime || first;
  const exit = tradeExitUnix(trade) || last;
  const from = Math.max(first, Math.min(entry, exit) - 20 * 60);
  const to = Math.min(last + 60, Math.max(entry, exit) + 25 * 60);
  if (to <= from) return;
  chart.timeScale().setVisibleRange({ from, to });
}

function renderTradeAlert(trade) {
  const node = document.getElementById("alert");
  const side = trade.side === "short" ? "Шорт" : "Лонг";
  node.className = `alert ${trade.side}`;
  const head = `<div class="alert-head"><em>${prettySymbol(trade.symbol || state.symbol)} · ${trade.reason || "сделка"}</em><strong>${side} · ${trade.status === "open" ? "открыта" : tradeStatus(trade)}</strong></div>`;
  const pnl = trade.status === "open" ? Number(trade.unrealized || 0) : Number(trade.pnl);
  const exitCell = trade.status === "open"
    ? `<div><span>Сейчас</span><b class="${toneOf(pnl)}">${signedMoney(pnl)} USDT</b></div>`
    : `<div><span>Выход</span><b class="${toneOf(pnl)}">${formatPrice(trade.exit)}</b><small>${signedMoney(pnl)} USDT</small></div>`;
  node.innerHTML = head
    + `<div class="levels"><div><span>Вход</span><b>${formatPrice(trade.entry)}</b></div>${exitCell}`
    + `<div><span>Стоп</span><b class="down">${formatPrice(trade.stop)}</b></div><div><span>Цель</span><b class="up">${formatPrice(trade.target)}</b></div></div>`;
}

function clock(unix) {
  return new Date(unix * 1000).toLocaleTimeString("ru-RU", { hour: "2-digit", minute: "2-digit" });
}

function setPaperGuides(position) {
  while (paperGuides.length) candleSeries.removePriceLine(paperGuides.pop());
  if (!position) return;
  const add = (price, color, title) => paperGuides.push(candleSeries.createPriceLine({
    price,
    color,
    title,
    lineWidth: 1,
    lineStyle: LightweightCharts.LineStyle.Dashed,
    axisLabelVisible: true,
  }));
  add(position.entry, "#F0B90B", "позиция");
  add(position.stop, "#F6465D", "стоп");
  add(position.target, "#0ECB81", "цель");
}

function tile(label, value, tone = "", note = "") {
  const node = document.createElement("div");
  node.className = `tile${tone ? ` ${tone}` : ""}`;
  const head = document.createElement("span");
  head.textContent = label;
  const body = document.createElement("b");
  body.textContent = value;
  node.append(head, body);
  if (note) {
    const small = document.createElement("small");
    small.textContent = note;
    node.append(small);
  }
  return node;
}

function toneOf(value) {
  return value > 0 ? "up" : value < 0 ? "down" : "";
}

function renderDesk(paper) {
  const node = document.getElementById("desk-body");
  node.replaceChildren();
  const positions = paper.positions || [];
  const mix = paper.summary?.mix;
  const total = paper.equity - paper.start;
  node.append(
    tile("Бумажный счёт", `${money(paper.equity)} USDT`, "", `старт ${money(paper.start)} · итог ${signedMoney(total)} (${signed((total / paper.start) * 100, 1)}%)`),
    tile("Сегодня", `${signedMoney(paper.dayPnl)} USDT`, toneOf(paper.dayPnl)),
    tile("Режим", paper.paused ? "Пауза" : positions.length ? "В сделках" : "Ищу вход", paper.paused ? "warn" : "up",
      paper.paused ? "новых входов нет, стратегия на проверке" : `риск ${Math.round((paper.risk || 0.05) * 100)}% · плечо до ${paper.leverageCap || 20}`),
    tile("По стратегии «микс»", mix ? `${mix.n} сделок · ${signedMoney(mix.pnl)}` : "—", mix ? toneOf(mix.pnl) : "",
      mix ? `цель ${mix.target} · стоп ${mix.stop} · время ${mix.time}` : ""),
    tile("Смотрю", `${paper.watched || 50} монет`, "", "15m · поиск каждые 5 минут"),
  );
  for (const position of positions) {
    const side = position.side === "short" ? "Шорт" : "Лонг";
    node.append(tile(
      `${prettySymbol(position.symbol)} · ${side} · ${position.leverage.toFixed(1)}x`,
      `${signedMoney(position.unrealized)} USDT`,
      toneOf(position.unrealized),
      `вход ${formatPrice(position.entry)} · стоп ${formatPrice(position.stop)} · цель ${formatPrice(position.target)}`,
    ));
  }
  const note = document.createElement("span");
  note.className = "desk-note tile-note";
  note.textContent = paper.note;
  node.append(note);
  const newest = positions.at(-1);
  if (newest && !positions.some((position) => position.symbol === state.symbol) && state.shownTrade !== newest.id) {
    state.shownTrade = newest.id;
    load(newest.symbol, "5m", state.market);
  }
  const shown = positions.find((position) => position.symbol === state.symbol) || null;
  if (shown && state.shownTrade !== shown.id) {
    state.shownTrade = shown.id;
  }
  setPaperGuides(shown);
}

function money(value) {
  return Number(value).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

function signedMoney(value) {
  const number = Number(value);
  return `${number > 0 ? "+" : ""}${money(number)}`;
}

async function refreshPaper() {
  const paper = await getJson("/api/paper");
  state.paper = paper;
  if (state.view === "trades") {
    const trades = journalTrades(paper);
    const selected = trades.find((trade) => trade.id === state.tradeId);
    renderJournal(paper);
    if (!selected && trades[0]) openTrade(trades[0]);
    else if (selected && selected.symbol === state.symbol && state.interval === "1m") paintTrade(selected, false);
    return;
  }
  if (state.view === "strategy") {
    renderStatus(paper);
    return;
  }
  renderDesk(paper);
}

function setGuides(strong, watch, map) {
  while (guides.length) candleSeries.removePriceLine(guides.pop());
  const add = (price, color, title, style) => guides.push(candleSeries.createPriceLine({
    price,
    color,
    title,
    lineWidth: 1,
    lineStyle: style,
    axisLabelVisible: true,
  }));
  if (strong) {
    add(strong.entry, "#F0B90B", `сильный ${strong.letter}: вход`, LightweightCharts.LineStyle.Solid);
    add(strong.stop, "#F6465D", "стоп", LightweightCharts.LineStyle.Dashed);
    add(strong.target, "#0ECB81", "цель 2 к 1", LightweightCharts.LineStyle.Dashed);
    return;
  }
  if (watch) {
    const arrow = watch.side > 0 ? "↑" : "↓";
    add(watch.level, "#C99400", `может стать сильным ${arrow}`, LightweightCharts.LineStyle.Dotted);
    add(watch.stop, "rgba(246, 70, 93, 0.55)", "стоп если сработает", LightweightCharts.LineStyle.Dotted);
    add(watch.target, "rgba(14, 203, 129, 0.55)", "цель если сработает", LightweightCharts.LineStyle.Dotted);
  }
  if (map?.levels?.high) add(map.levels.high.price, "rgba(246, 70, 93, 0.55)", "уровень H", LightweightCharts.LineStyle.Dotted);
  if (map?.levels?.low) add(map.levels.low.price, "rgba(14, 203, 129, 0.55)", "уровень L", LightweightCharts.LineStyle.Dotted);
  const plan = map?.plan;
  if (plan && plan.status !== "none" && plan.entry != null) {
    const enter = plan.status === "enter";
    const style = enter ? LightweightCharts.LineStyle.Solid : LightweightCharts.LineStyle.Dashed;
    add(plan.entry, "#A78BFA", `${enter ? "ВХОД" : "план вход"} ${plan.sideWord}`, style);
    add(plan.stop, enter ? "#F6465D" : "rgba(246, 70, 93, 0.6)", "план стоп", style);
    add(plan.tp1, enter ? "#0ECB81" : "rgba(14, 203, 129, 0.6)", "план тейк 1", style);
    if (plan.tp2 != null) add(plan.tp2, "rgba(14, 203, 129, 0.45)", "тейк 2", LightweightCharts.LineStyle.Dotted);
    return;
  }
  if (map?.ghost?.stop != null) add(map.ghost.stop, "rgba(246, 70, 93, 0.35)", "потенц. стоп", LightweightCharts.LineStyle.Dotted);
  if (map?.ghost?.target != null) add(map.ghost.target, "rgba(14, 203, 129, 0.35)", "потенц. цель", LightweightCharts.LineStyle.Dotted);
}

function planBlock(map) {
  const plan = map?.plan;
  if (!plan) return "";
  if (plan.status === "none") {
    return `<div class="plan-card none"><em>План входа</em><p class="alert-text">${escapeHtml(plan.why || "сценария нет")}</p></div>`;
  }
  const enter = plan.status === "enter";
  const tone = plan.side > 0 ? "long" : "short";
  const rr = plan.rr == null ? "—" : `${plan.rr.toFixed(1)} к 1`;
  const pct = plan.stopPct == null ? "" : `${plan.stopPct}% цены`;
  const fib = map.fib;
  const fibLine = fib && plan.name.startsWith("SK Fib")
    ? `<small class="plan-fib">0.5 ${formatPrice(fib.levels["0.5"])} · 0.618 ${formatPrice(fib.levels["0.618"])} · 0.786 ${formatPrice(fib.levels["0.786"])}</small>`
    : "";
  return `<div class="plan-card ${tone} ${enter ? "enter" : "wait"}">`
    + `<em>${enter ? "ВХОДИТЬ СЕЙЧАС" : "План входа · ждём триггер"}</em>`
    + `<strong>${plan.sideWord} · ${escapeHtml(plan.name)}</strong>`
    + `<div class="levels">`
    + `<div><span>${enter ? "Вход" : "Вход при"}</span><b>${formatPrice(plan.entry)}</b></div>`
    + `<div><span>Стоп</span><b class="down">${formatPrice(plan.stop)}</b><small>${pct}</small></div>`
    + `<div><span>Тейк 1</span><b class="up">${formatPrice(plan.tp1)}</b><small>${rr}</small></div>`
    + `<div><span>Тейк 2</span><b class="up">${plan.tp2 == null ? "—" : formatPrice(plan.tp2)}</b></div>`
    + `</div>`
    + `<p class="alert-text">${escapeHtml(plan.why || "")}</p>`
    + fibLine
    + `</div>`;
}

function sideName(side) {
  return side > 0 ? "Лонг" : "Шорт";
}

function trendWord(value) {
  return value > 0 ? "вверх" : value < 0 ? "вниз" : "боковик";
}

function signed(value, digits = 2) {
  const number = Number(value);
  return `${number > 0 ? "+" : ""}${number.toFixed(digits)}`;
}

function statsLine(stats) {
  if (!stats) return "";
  const coin = stats.coin;
  const use = coin && coin.n >= MIN_COIN_SAMPLE ? coin : stats.group || stats.all;
  if (!use) return "";
  const scope = use === coin ? "на этой монете" : use === stats.group ? `группа «${stats.groupName}»` : "все монеты";
  return `История за год (${scope}): ${use.n} сигн., цель достигнута в ${Math.round(use.hit2 * 100)}%, в среднем ${signed(use.r2)} стопа`;
}

function escapeHtml(text) {
  return String(text).replace(/[&<>"]/g, (char) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[char]));
}

function contextRows(coin, side = 0) {
  const rank = coin.atrRank == null ? null : Math.round(coin.atrRank * 100);
  const trend = (value) => (side ? value === side : value !== 0);
  const rows = [
    ["Тренд 4h", trendWord(coin.trends.h4), trend(coin.trends.h4)],
    ["Тренд 1h", trendWord(coin.trends.h1), trend(coin.trends.h1)],
    ["BTC 1h", trendWord(coin.trends.btc_h1), coin.symbol === "BTCUSDT" ? null : trend(coin.trends.btc_h1)],
    ["Волатильность", rank == null ? "—" : `${rank}% · нужно ≥66%`, rank == null ? null : rank >= 66],
    ["Группа", coin.label || "—", null],
  ];
  return `<div class="checks">${rows.map(([label, value, ok]) => (
    `<div class="check ${ok == null ? "" : ok ? "ok" : "no"}"><span>${label}</span><b>${escapeHtml(value)}</b></div>`
  )).join("")}</div>`;
}

function linkBlock(coin) {
  const link = coin.link;
  const live = coin.liveCorr;
  if (coin.symbol === "BTCUSDT") {
    const btc = live?.btc;
    const move = btc?.move1h == null ? "" : ` · 1h ${signed(btc.move1h, 2)}%`;
    return `<div class="link-box"><em>BTC · ведущая</em><p>Остальные монеты считаются относительно неё${move}.</p></div>`;
  }
  if (!link && !live) return "";
  const corr = (live?.corr1h ?? link?.corr1h);
  const beta = (live?.beta1h ?? link?.beta1h);
  const live7 = live?.live7d?.corr;
  const live30 = live?.live30d?.corr;
  const dump = (live?.dumpFollow ?? link?.dumpFollow);
  const vs = (live?.dumpMoveVsBtc ?? link?.dumpMoveVsBtc);
  const own = (live?.ownMovesShare ?? link?.ownMovesShare);
  return `<div class="link-box"><em>Связь с BTC</em>`
    + `<div class="levels">`
    + `<div><span>Корр. год</span><b>${corr == null ? "—" : corr.toFixed(2)}</b></div>`
    + `<div><span>Бета</span><b>${beta == null ? "—" : beta.toFixed(2)}</b></div>`
    + `<div><span>Корр. 7д</span><b>${live7 == null ? "—" : live7.toFixed(2)}</b></div>`
    + `<div><span>Корр. 30д</span><b>${live30 == null ? "—" : live30.toFixed(2)}</b></div>`
    + `<div><span>За сливом</span><b>${dump == null ? "—" : `${Math.round(dump * 100)}%`}</b>`
    + `${vs == null ? "" : `<small>x${vs}</small>`}</div>`
    + `<div><span>Свои</span><b>${own == null ? "—" : `${Math.round(own * 100)}%`}</b></div>`
    + `</div>`
    + `<p class="alert-text">${escapeHtml(coin.label || live?.label || "нет группы")}</p></div>`;
}

function levelRows(item, outcome) {
  const entry = item.entry ?? item.level;
  const stopPct = item.riskPct != null ? `${item.riskPct}%` : `${(Math.abs(entry - item.stop) / entry * 100).toFixed(2)}%`;
  const reward = Math.abs(item.target - entry) / Math.abs(entry - item.stop);
  return `<div class="levels">`
    + `<div><span>Вход</span><b>${formatPrice(entry)}</b></div>`
    + `<div><span>Стоп</span><b class="down">${formatPrice(item.stop)}</b><small>${stopPct} цены</small></div>`
    + `<div><span>Цель</span><b class="up">${formatPrice(item.target)}</b><small>${reward.toFixed(1)} стопа</small></div>`
    + (outcome ? `<div><span>Статус</span><b>${outcome}</b></div>` : "")
    + `</div>`;
}

function renderAlert(coin, strong, watch, map) {
  const node = document.getElementById("alert");
  if (!coin) {
    node.className = "alert quiet";
    if (state.market !== "spot") node.textContent = "Разметка стратегии есть только для спота";
    else node.textContent = state.signalNote || "Разбираю монету по стратегии";
    return;
  }
  const head = (title, kicker) => `<div class="alert-head"><em>${kicker}</em><strong>${title}</strong></div>`;
  const mapBlock = () => {
    if (!map?.ok) return "";
    const hi = map.levels?.high?.price;
    const lo = map.levels?.low?.price;
    const ghost = map.ghost;
    return `<div class="link-box"><em>SMC карта</em>`
      + `<div class="levels">`
      + `<div><span>Структура</span><b>${escapeHtml(map.structureWord || "—")}</b></div>`
      + `<div><span>Ждём</span><b>${escapeHtml(map.waiting || "—")}</b></div>`
      + `<div><span>Уровень H</span><b>${hi == null ? "—" : formatPrice(hi)}</b></div>`
      + `<div><span>Уровень L</span><b>${lo == null ? "—" : formatPrice(lo)}</b></div>`
      + `</div>`
      + (ghost
        ? `<p class="alert-text">Потенц. свеча: ${escapeHtml(ghost.text)}`
          + (ghost.stop != null ? ` · стоп ${formatPrice(ghost.stop)}` : "")
          + (ghost.target != null ? ` · цель ${formatPrice(ghost.target)}` : "")
          + `</p>`
        : "")
      + `</div>`;
  };
  if (strong) {
    const tone = strong.side > 0 ? "long" : "short";
    const status = strong.outcome.status === "active" ? "вход действует 30 мин" : "в работе до 8 часов";
    node.className = `alert ${tone}`;
    node.innerHTML = head(`${sideName(strong.side)} · ${strong.letter}. ${strong.name}`, "Сильный сигнал")
      + levelRows(strong, status)
      + planBlock(map)
      + contextRows(coin, strong.side)
      + linkBlock(coin)
      + mapBlock()
      + `<span class="alert-note">${statsLine(strong.stats)}</span>`;
    return;
  }
  if (watch) {
    const missing = watch.missing.length ? `Не хватает: ${watch.missing.join(", ")}` : "Остальные условия выполнены";
    node.className = "alert watch";
    node.innerHTML = head(`${sideName(watch.side)} · ${watch.letter}. ${watch.name}`, "Может стать сильным")
      + `<p class="alert-text">Нужно: ${escapeHtml(watch.condition)}.<br>${escapeHtml(missing)}</p>`
      + levelRows(watch, "жду условие")
      + planBlock(map)
      + contextRows(coin, watch.side)
      + linkBlock(coin)
      + mapBlock()
      + `<span class="alert-note">${statsLine(watch.stats)}</span>`;
    return;
  }
  const last = coin.recent[0];
  const outcome = { target: "цель", stop: "стоп", time: "по времени" };
  const lastLine = last
    ? `<p class="alert-text">Последний сильный: ${last.letter}, ${sideName(last.side).toLowerCase()}, ${clock(last.entryTime)} → <b class="${last.outcome.r > 0 ? "up" : "down"}">${outcome[last.outcome.status] || "в работе"}</b></p>`
    : `<p class="alert-text">За двое суток сильных сигналов не было</p>`;
  const plan = map?.plan;
  const planEnter = plan?.status === "enter";
  node.className = planEnter ? `alert ${plan.side > 0 ? "long" : "short"}` : (map?.ghost || plan?.status === "wait") ? "alert watch" : "alert quiet";
  node.innerHTML = head(
    planEnter ? `${plan.sideWord} · ${plan.name}` : map?.waiting && map.waiting !== "—" ? `Ждём: ${map.waiting}` : "Сильного сигнала нет",
    planEnter ? `Сигнал на закрытой свече · ${prettySymbol(coin.symbol)}` : `SMC + стратегия · ${prettySymbol(coin.symbol)}`,
  ) + planBlock(map) + contextRows(coin) + linkBlock(coin) + mapBlock() + lastLine;
}

function startLive() {
  const token = liveToken;
  const symbol = state.symbol.toLowerCase();
  const interval = state.interval;
  const socket = new WebSocket(`${STREAMS[state.market]}/${symbol}@kline_${interval}`);
  state.socket = socket;
  socket.onopen = () => {
    if (token === liveToken) setLive("онлайн", true);
  };
  socket.onmessage = (event) => {
    if (token !== liveToken) return;
    applyKline(JSON.parse(event.data).k);
  };
  socket.onclose = () => {
    if (token !== liveToken) return;
    setLive("переподключение");
    setTimeout(() => {
      if (token === liveToken) startLive();
    }, 2000);
  };
}

function stopLive() {
  liveToken += 1;
  const socket = state.socket;
  state.socket = null;
  if (socket) {
    socket.onclose = null;
    socket.close();
  }
}

function applyKline(kline) {
  const bar = decorate({
    time: Math.floor(kline.t / 1000),
    open: Number(kline.o),
    high: Number(kline.h),
    low: Number(kline.l),
    close: Number(kline.c),
    volume: Number(kline.v),
  });
  const last = state.bars.at(-1);
  if (last && String(last.time) === String(bar.time)) state.bars[state.bars.length - 1] = bar;
  else if (!last || stamp(bar.time) > stamp(last.time)) state.bars.push(bar);
  else return;
  candleSeries.update(toCandle(bar));
  volumeSeries.update(toVolume(bar));
  redrawChart();
  const lastPrice = document.getElementById("last");
  lastPrice.textContent = formatPrice(bar.close);
  renderLegend(state.bars.at(-1));
}

async function refreshTicker() {
  const ticker = await getJson(`/api/ticker?symbol=${state.symbol}&market=${state.market}`);
  if (ticker.symbol === state.symbol) renderTicker(ticker);
}

function renderTicker(ticker) {
  const percent = Number(ticker.priceChangePercent);
  const direction = percent < 0 ? "down" : "up";
  const last = document.getElementById("last");
  const change = document.getElementById("change");
  last.textContent = formatPrice(ticker.lastPrice);
  last.className = `last ${direction}`;
  change.textContent = `${percent > 0 ? "+" : ""}${percent.toFixed(2)}%`;
  change.className = `change ${direction}`;
  document.getElementById("high").textContent = formatPrice(ticker.highPrice);
  document.getElementById("low").textContent = formatPrice(ticker.lowPrice);
  document.getElementById("volume").textContent = `${formatCompact(ticker.quoteVolume)} USDT`;
}

function renderLegend(bar) {
  if (!bar) {
    legend.textContent = "";
    return;
  }
  const direction = bar.close < bar.open ? "down" : "up";
  const marketName = state.market === "futures" ? "фьючерс" : "спот";
  legend.innerHTML = `${prettySymbol(state.symbol)} · ${marketName} · ${labelFor(state.interval)} <b class="${direction}">O ${formatPrice(bar.open)} H ${formatPrice(bar.high)} L ${formatPrice(bar.low)} C ${formatPrice(bar.close)}</b>`;
}

function markActive() {
  for (const button of document.querySelectorAll(".interval")) {
    button.classList.toggle("active", button.dataset.interval === state.interval);
  }
  for (const button of document.querySelectorAll(".pair")) {
    button.classList.toggle("active", button.dataset.pair === state.symbol);
  }
  document.querySelector("#pairs .pair.active")?.scrollIntoView({ inline: "nearest", block: "nearest" });
  for (const button of document.querySelectorAll(".market")) {
    button.classList.toggle("active", button.dataset.market === state.market);
  }
  markViews();
}

function decorate(bar) {
  return { ...bar, openTime: bar.time, time: chartTime(bar.time) };
}

function chartTime(openSeconds) {
  if (!DAILY.has(state.interval)) return openSeconds;
  const date = new Date(openSeconds * 1000);
  const month = String(date.getUTCMonth() + 1).padStart(2, "0");
  const day = String(date.getUTCDate()).padStart(2, "0");
  return `${date.getUTCFullYear()}-${month}-${day}`;
}

function toCandle(bar) {
  return { time: bar.time, open: bar.open, high: bar.high, low: bar.low, close: bar.close };
}

function toVolume(bar) {
  const up = bar.close >= bar.open;
  return {
    time: bar.time,
    value: bar.volume,
    color: up ? "rgba(14, 203, 129, 0.45)" : "rgba(246, 70, 93, 0.45)",
  };
}

function stamp(time) {
  return typeof time === "number" ? time : Date.parse(`${time}T00:00:00Z`) / 1000;
}

function labelFor(interval) {
  return INTERVALS.find(([value]) => value === interval)?.[1] || interval;
}

function prettySymbol(symbol) {
  return symbol.endsWith("USDT") ? `${symbol.slice(0, -4)}/USDT` : symbol;
}

function formatPrice(value) {
  const number = Number(value);
  if (!Number.isFinite(number)) return "—";
  const abs = Math.abs(number);
  const digits = abs >= 1000 ? 2 : abs >= 1 ? 4 : abs > 0 ? Math.min(10, Math.ceil(-Math.log10(abs)) + 3) : 2;
  return number.toLocaleString("en-US", {
    minimumFractionDigits: Math.min(2, digits),
    maximumFractionDigits: digits,
  });
}

function formatCompact(value) {
  const number = Number(value);
  if (number >= 1e9) return `${(number / 1e9).toFixed(2)}B`;
  if (number >= 1e6) return `${(number / 1e6).toFixed(2)}M`;
  if (number >= 1e3) return `${(number / 1e3).toFixed(2)}K`;
  return number.toFixed(2);
}

function setLive(text, online = false) {
  live.textContent = online ? MARKET_LABEL[state.market] : text;
  live.classList.toggle("online", online);
}

refreshPaper().catch(() => {});
refreshNews().catch(() => {});
setInterval(() => refreshPaper().catch(() => {}), 5000);
setInterval(() => {
  if (state.view === "chart") refreshSignal().catch(() => {});
  if (state.view === "strategy") {
    refreshScan().then(() => {
      if (state.corr) renderMarket(state.corr, state.scan);
    }).catch(() => {});
  }
}, 30000);
setInterval(() => {
  refreshNews().catch(() => {});
  if (state.view === "strategy") refreshCorr().catch(() => {});
}, 300000);

async function openStrategy() {
  const body = document.getElementById("strategy-body");
  renderStatus(state.paper);
  renderRules();
  const tasks = [
    refreshScan(),
    refreshCorr(),
    refreshNews(),
    (async () => {
      try {
        if (!state.stats) state.stats = await getJson("/api/strategy/stats");
        if (state.stats.error) {
          body.textContent = state.stats.error;
          state.stats = null;
        } else {
          renderReport(state.stats);
        }
      } catch (error) {
        body.textContent = error.message;
      }
    })(),
    (async () => {
      try {
        if (!state.families) state.families = await getJson("/api/strategy/families");
        if (!state.families.error) renderLab(state.families);
      } catch (error) {
        document.getElementById("strategy-lab").textContent = error.message;
      }
    })(),
  ];
  await Promise.all(tasks);
}

async function refreshCorr() {
  const node = document.getElementById("strategy-corr");
  try {
    state.corr = await getJson("/api/correlation");
    renderMarket(state.corr, state.scan);
    renderCorr(state.corr);
  } catch (error) {
    node.textContent = error.message;
  }
}

async function refreshNews() {
  const meta = document.getElementById("chart-news-meta");
  const strategyNode = document.getElementById("strategy-news");
  try {
    state.news = await getJson("/api/news");
    renderChartNews(state.news);
    if (state.view === "strategy") renderNews(state.news);
  } catch (error) {
    if (meta) meta.textContent = error.message;
    if (strategyNode && state.view === "strategy") strategyNode.textContent = error.message;
  }
}

function impactRank(item) {
  return { high: 3, medium: 2, low: 1 }[item.impact] || 0;
}

function biasWord(bias) {
  return { up: "рост", down: "снижение", mixed: "смешанно", none: "нейтрально" }[bias] || "нейтрально";
}

function renderChartNews(news) {
  const list = document.getElementById("chart-news-list");
  const meta = document.getElementById("chart-news-meta");
  if (!list) return;
  list.replaceChildren();
  const updated = news.updated ? `обновлено ${clock(news.updated)}` : "";
  meta.textContent = `${updated}${news.error ? ` · ${news.error}` : ""} · оценка по заголовку, не прогноз`;
  const items = [...(news.items || [])].sort((a, b) => impactRank(b) - impactRank(a) || b.time - a.time);
  if (!items.length) {
    const empty = document.createElement("div");
    empty.className = "desk-note";
    empty.style.padding = "8px";
    empty.textContent = "Новостей сейчас нет";
    list.append(empty);
    return;
  }
  for (const item of items) {
    const link = newsCard(item, true);
    if (link) list.append(link);
  }
}

function renderStatus(paper) {
  const node = document.getElementById("strategy-status");
  node.replaceChildren();
  const hero = document.createElement("div");
  hero.className = `hero ${paper?.paused ? "warn" : "ok"}`;
  const mix = paper?.summary?.mix;
  const title = paper?.paused ? "Бот на паузе" : "Бумажный тест · подтверждённые сигналы";
  const why = paper?.paused
    ? "Новых входов нет. Разметка и исследование на месте."
    : "Входы только по подтверждённым A+B+C, без минимума сделок. Watch и сценарии SMC не открывают позиции. Только бумага, без заявок на Binance.";
  hero.innerHTML = `<em>${paper?.paused ? "Статус" : "Статус"}</em><strong>${title}</strong><p>${why}</p>`;
  const tiles = document.createElement("div");
  tiles.className = "tiles";
  if (paper) {
    const total = paper.equity - paper.start;
    tiles.append(
      tile("Счёт", `${money(paper.equity)} USDT`, toneOf(total), `${signedMoney(total)} от ${money(paper.start)}`),
      tile("Сделок по миксу", mix ? String(mix.n) : "0", "", mix ? `цель ${mix.target} · стоп ${mix.stop} · время ${mix.time}` : ""),
      tile("Итог микса", mix ? `${signedMoney(mix.pnl)} USDT` : "—", mix ? toneOf(mix.pnl) : ""),
      tile("Серия", escapeHtml(paper.executionModel || "confirmed-v2"), "", "отдельно от старого журнала"),
    );
  }
  hero.append(tiles);
  node.append(hero);
}

function renderRules() {
  const node = document.getElementById("strategy-rules");
  node.replaceChildren();
  const block = section(node, "Правила стратегии «микс»", "Три паттерна на 15m по 50 монетам. Вход только когда старшие таймфреймы и BTC согласны. Это проверка на прошлом, а не обещание прибыли.");
  const grid = document.createElement("div");
  grid.className = "rule-grid";
  const cards = [
    ["Что торгуем", ["A — сжатие и пробой с объёмом", "B — голова и плечи", "C — двойное дно / вершина", "Лонг и шорт по направлению фигуры"], "Остальные 12 паттернов отдельно в минусе за год."],
    ["Когда вход сильный", ["Тренд 4h по ходу сделки", "BTC 1h по ходу (кроме самого BTC)", "Волатильность в топ-34% за 30 дней (≥66%)", "Для C ещё тренд 1h", "До цели осталось ≥1.5 стопа"], "Сжатие A не берём на монетах, которые «живут сами» (TRX, QNT, STRK)."],
    ["Стоп, цель, размер", ["Стоп за структурой паттерна, не уже 0.5% цены", "Цель 2 стопа · выход через 8 часов", "Риск 5% счёта на сделку", "Плечо на сделку ≤5×, по счёту ≤20×"], "На бумаге вход по рынку в первые 30 минут; в истории считался лимит по цене сигнала."],
    ["Связь с BTC", ["Корреляция и бета за год и за 7/30 дней", "При срыве BTC смотрим, следует ли монета", "Монеты «живут сами» торгуем без опоры на BTC-лаг", "Новости ниже — фон, не сигнал входа"], "Сильный сигнал не берём против тренда BTC 1h."],
    ["Чего не делаем", ["Не входим против 4h", "Не усредняем после стопа", "Не сужаем стоп «чтобы влезло плечо»", "Не торгуем, пока бот на паузе без вашего «да»"], "Уроки бумажных сделок на LTC и ETH."],
    ["Как читать панель", ["Зелёные галочки — условие выполнено", "«Может стать сильным» — ждём закрытие за уровнем", "Красные точки на графике — прошлые сильные", "Жёлтый коридор — сжатие A"], "Полный текст: docs/STRATEGY.md и docs/RESEARCH.md."],
  ];
  for (const [title, lines, note] of cards) {
    const card = document.createElement("div");
    card.className = "rule";
    card.innerHTML = `<b>${title}</b><ul>${lines.map((line) => `<li>${line}</li>`).join("")}</ul><small>${note}</small>`;
    grid.append(card);
  }
  block.append(grid);
}

function trendLabel(value) {
  if (value > 0) return { text: "вверх", tone: "up" };
  if (value < 0) return { text: "вниз", tone: "down" };
  return { text: "боковик", tone: "" };
}

function renderMarket(corr, scan) {
  const node = document.getElementById("strategy-market");
  node.replaceChildren();
  const btc = corr?.btc;
  const block = section(node, "Рынок сейчас", "Фон для стратегии: куда смотрит BTC и сколько монет готовы к сильному сигналу.");
  const tiles = document.createElement("div");
  tiles.className = "tiles";
  const trend = trendLabel(btc?.trend4h || 0);
  tiles.append(
    tile("BTC 1h", btc?.move1h == null ? "—" : `${signed(btc.move1h, 2)}%`, toneOf(btc?.move1h), btc?.price ? `цена ${formatPrice(btc.price)}` : ""),
    tile("BTC 4h", btc?.move4h == null ? "—" : `${signed(btc.move4h, 2)}%`, toneOf(btc?.move4h), `тренд ${trend.text}`),
    tile("BTC 24h", btc?.move24h == null ? "—" : `${signed(btc.move24h, 2)}%`, toneOf(btc?.move24h)),
    tile("Сильных сейчас", String(scan?.strong?.length || 0), scan?.strong?.length ? "up" : "", "по стратегии «микс»"),
    tile("Могут стать", String(scan?.watch?.length || 0), "warn", "ждём закрытие / волатильность"),
    tile("Были за 48ч", String(scan?.recent?.length || 0), "", "уже закрытые или просроченные"),
  );
  block.append(tiles);
  if (corr?.groups) {
    const chips = document.createElement("div");
    chips.className = "chips";
    for (const [name, count] of Object.entries(corr.groups)) {
      const chip = document.createElement("span");
      chip.className = "chip static";
      chip.textContent = `${name}: ${count}`;
      chips.append(chip);
    }
    block.append(chips);
  }
}

function renderCorr(corr) {
  const node = document.getElementById("strategy-corr");
  node.replaceChildren();
  const updated = corr.updated ? `обновлено ${clock(corr.updated)}` : "";
  const block = section(node, "Связь с BTC", `Корреляция и бета за год + живые окна 7 и 30 дней по часовым свечам. ${updated}${corr.error ? ` · ${corr.error}` : ""}`);
  const note = document.createElement("p");
  note.className = "desk-note";
  note.textContent = "Корр. близко к 1 — монета ходит как BTC. Бета >1 — ходит сильнее. «За сливом» — доля случаев, когда при резком падении BTC монета тоже упала. Нажмите строку, чтобы открыть график.";
  block.append(note);
  const rows = (corr.coins || []).map((item) => [
    prettySymbol(item.symbol),
    item.label || "—",
    item.corr1h?.toFixed(2) ?? "—",
    item.beta1h?.toFixed(2) ?? "—",
    item.live7d ? item.live7d.corr.toFixed(2) : "—",
    item.live30d ? item.live30d.corr.toFixed(2) : "—",
    item.dumpFollow == null ? "—" : percent(item.dumpFollow),
    item.dumpMoveVsBtc == null ? "—" : `x${item.dumpMoveVsBtc}`,
    item.ownMovesShare == null ? "—" : percent(item.ownMovesShare),
    item.move1h == null ? "—" : { text: `${signed(item.move1h, 2)}%`, tone: toneOf(item.move1h) },
  ]);
  const tableNode = table(
    ["Монета", "Группа", "Корр. год", "Бета", "Корр. 7д", "Корр. 30д", "За сливом", "vs BTC", "Свои", "1h"],
    rows,
  );
  tableNode.classList.add("corr-table");
  const bodyRows = tableNode.tBodies[0]?.rows || [];
  for (let i = 0; i < bodyRows.length; i += 1) {
    const symbol = corr.coins[i].symbol;
    bodyRows[i].classList.add("click-row");
    if (symbol === state.symbol) bodyRows[i].classList.add("active");
    bodyRows[i].addEventListener("click", () => openCoin(symbol));
  }
  block.append(tableNode);
}

function newsAge(unix) {
  const minutes = Math.max(0, Math.round((Date.now() / 1000 - unix) / 60));
  if (minutes < 60) return `${minutes} мин`;
  if (minutes < 48 * 60) return `${Math.round(minutes / 60)} ч`;
  return `${Math.round(minutes / 1440)} дн`;
}

function newsCard(item, chart) {
  let url;
  try {
    if (typeof item.url !== "string" || /[\s\x00-\x1f\x7f]/u.test(item.url)) return null;
    url = new URL(item.url);
    if (!["http:", "https:"].includes(url.protocol) || !url.hostname || url.username || url.password) return null;
  } catch {
    return null;
  }
  const build = (tag, value, className = "") => {
    const element = document.createElement(tag);
    element.className = className;
    element.textContent = value ?? "";
    return element;
  };
  const impact = ["high", "medium", "low"].includes(item.impact) ? item.impact : "low";
  const bias = ["up", "down", "mixed", "none"].includes(item.bias) ? item.bias : "none";
  const link = build("a", "", chart ? `chart-news-card ${impact} ${bias}` : `news-item impact-${impact}`);
  link.href = url.href;
  link.target = "_blank";
  link.rel = "noopener noreferrer";
  const header = build("div", "", chart ? "news-top" : "news-meta");
  const dot = build("i", "", `impact-dot ${impact}`);
  const coins = Array.isArray(item.coins) && item.coins.length ? ` · ${item.coins.join(", ")}` : "";
  if (chart) {
    const label = { high: "высокий", medium: "средний", low: "низкий" }[impact];
    header.append(dot, build("span", label, "impact-tag"), build("span", biasWord(bias), `bias-${bias}`),
      build("span", newsAge(item.time)), build("span", item.source));
  } else {
    const source = build("span", "");
    source.append(dot, document.createTextNode(`${item.impactLabel || impact} · ${item.source || ""}`));
    header.append(source, build("span", newsAge(item.time)));
  }
  link.append(header, build("b", item.title), build("span", `Импакт: ${item.reason || "общий фон"}${coins}`,
    chart ? "impact-why" : `bias-${bias}`));
  if (!chart && item.summary) link.append(build("span", item.summary));
  return link;
}

function renderNews(news) {
  const node = document.getElementById("strategy-news");
  node.replaceChildren();
  const updated = news.updated ? `обновлено ${clock(news.updated)}` : "";
  const block = section(node, "Новости", `Google News и CoinDesk · импакт по заголовку, не сигнал входа · ${updated}${news.error ? ` · ${news.error}` : ""}`);
  if (!news.items?.length) {
    const empty = document.createElement("p");
    empty.className = "desk-note";
    empty.textContent = "Новостей сейчас нет или лента недоступна.";
    block.append(empty);
    return;
  }
  const list = document.createElement("div");
  list.className = "news-list";
  const items = [...news.items].sort((a, b) => impactRank(b) - impactRank(a) || b.time - a.time);
  for (const item of items) {
    const link = newsCard(item, false);
    if (link) list.append(link);
  }
  block.append(list);
}

function verdictBadge(verdict) {
  const tone = { "плюс": "up", "около нуля": "", "нестабильно": "warn", "минус": "down" }[verdict] || "";
  return { text: verdict, tone, badge: true };
}

function renderLab(lab) {
  const node = document.getElementById("strategy-lab");
  node.replaceChildren();
  const block = section(node, "Что проверено за год истории", "Каждая строка — семейство правил на 50 монетах. Обучение: первые 8 месяцев, проверка: последние 4. Итог в стопах после комиссии 0.1% за круг.");
  const tiles = document.createElement("div");
  tiles.className = "tiles";
  tiles.append(
    tile("Семейств проверено", String(lab.tested)),
    tile("В плюсе на обучении и проверке", String(lab.plus), lab.plus ? "up" : "down"),
    tile("С попаданием ≥70%", String(lab.highHit), "", `из них в плюсе: ${lab.highHitPlus}`),
    tile("Вывод", lab.highHitPlus ? "есть кандидат" : "70% и плюс вместе не нашлись", lab.highHitPlus ? "up" : "warn", "частое попадание съедает комиссия и мелкая цель"),
  );
  block.append(tiles);

  const filters = document.createElement("div");
  filters.className = "chips";
  const timeframes = [...new Set(lab.families.map((item) => item.timeframe))];
  let active = "все";
  const draw = () => {
    const rows = lab.families.filter((item) => active === "все" || item.timeframe === active);
    const existing = block.querySelector("table");
    if (existing) existing.remove();
    block.append(table(["Семейство", "Группа", "ТФ", "Стиль", "Цель", "Сигналов", "Попадание", "Обучение", "Проверка", "Вердикт"], rows.map((item) => [
      item.name, item.group, item.timeframe, item.style, item.target, item.n.toLocaleString("en-US"), percent(item.hit), toned(item.train), toned(item.test), verdictBadge(item.verdict),
    ])));
  };
  for (const name of ["все", ...timeframes]) {
    const chip = document.createElement("button");
    chip.type = "button";
    chip.className = `chip${name === active ? " active" : ""}`;
    chip.textContent = name;
    chip.addEventListener("click", () => {
      active = name;
      for (const other of filters.children) other.classList.toggle("active", other === chip);
      draw();
    });
    filters.append(chip);
  }
  block.append(filters);
  draw();

  const lessons = section(node, "Уроки из ошибок", "Что пошло не так на бумажных сделках и в исследовании, и какое правило из этого вытекло.");
  const grid = document.createElement("div");
  grid.className = "rule-grid";
  for (const lesson of lab.lessons) {
    const card = document.createElement("div");
    card.className = "rule lesson";
    card.innerHTML = `<b>${escapeHtml(lesson.title)}</b><p>${escapeHtml(lesson.text)}</p>`;
    grid.append(card);
  }
  lessons.append(grid);
}

async function refreshScan() {
  const node = document.getElementById("strategy-live");
  try {
    state.scan = await getJson("/api/strategy");
  } catch (error) {
    node.textContent = error.message;
    return;
  }
  renderScan(state.scan);
  if (state.view === "strategy" && state.corr) renderMarket(state.corr, state.scan);
}

function openCoin(symbol) {
  state.symbol = symbol;
  state.interval = "15m";
  state.market = "spot";
  setView("chart");
}

function coinButton(item, detail) {
  const button = document.createElement("button");
  button.type = "button";
  button.className = `signal ${item.side > 0 ? "long" : "short"}`;
  const title = document.createElement("b");
  title.textContent = `${prettySymbol(item.symbol)} · ${sideName(item.side)} · ${item.letter}. ${item.name}`;
  const text = document.createElement("span");
  text.innerHTML = detail;
  button.append(title, text);
  button.addEventListener("click", () => openCoin(item.symbol));
  return button;
}

function scanColumn(title, items, render, empty) {
  const column = document.createElement("div");
  column.className = "scan-column";
  const heading = document.createElement("h3");
  heading.textContent = `${title} · ${items.length}`;
  column.append(heading);
  if (!items.length) {
    const note = document.createElement("p");
    note.className = "desk-note";
    note.textContent = empty;
    column.append(note);
  }
  for (const item of items) column.append(coinButton(item, render(item)));
  return column;
}

function renderScan(scan) {
  const node = document.getElementById("strategy-live");
  node.replaceChildren();
  const updated = scan.updated ? `обновлено ${clock(scan.updated)}` : "первый проход по 50 монетам, около минуты";
  const block = section(node, "Сейчас на рынке", `Поиск по 50 монетам на 15m каждые 5 минут · ${updated}${scan.running ? " · идёт обновление" : ""}${scan.error ? ` · ошибка: ${scan.error}` : ""}`);
  const columns = document.createElement("div");
  columns.className = "scan";
  const outcome = { target: "цель", stop: "стоп", time: "по времени", open: "в работе", active: "вход действует" };
  columns.append(
    scanColumn("Сильные сейчас", scan.strong, (item) => (
      `Вход ${formatPrice(item.entry)} · стоп ${formatPrice(item.stop)} · цель ${formatPrice(item.target)}<br>${outcome[item.outcome.status]} · сигнал ${clock(item.entryTime)}<br>${statsLine(item.stats)}`
    ), "Сейчас ни одна монета не даёт сильного сигнала"),
    scanColumn("Могут стать сильными", [...scan.watch].sort((a, b) => a.missing.length - b.missing.length), (item) => (
      `Нужно: ${item.condition}<br>${item.missing.length ? `Не хватает: ${item.missing.join(", ")}` : "Остальные условия выполнены"}`
    ), "Заготовок с трендом по ходу сейчас нет"),
    scanColumn("Были сильные за 48 часов", scan.recent, (item) => (
      `${clock(item.entryTime)} · итог: <b class="${item.outcome.r > 0 ? "up" : "down"}">${outcome[item.outcome.status]}${item.outcome.r != null ? ` (${signed(item.outcome.r, 1)} стопа)` : ""}</b>`
    ), "За двое суток сильных сигналов не было"),
  );
  block.append(columns);
}

function percent(value) {
  return value == null ? "—" : `${Math.round(value * 100)}%`;
}

function table(headers, rows) {
  const element = document.createElement("table");
  const head = element.createTHead().insertRow();
  for (const text of headers) {
    const cell = document.createElement("th");
    cell.textContent = text;
    head.append(cell);
  }
  const body = element.createTBody();
  for (const row of rows) {
    const line = body.insertRow();
    for (const value of row) {
      const cell = line.insertCell();
      if (value && typeof value === "object" && value.badge) {
        const badge = document.createElement("span");
        badge.className = `badge ${value.tone || ""}`;
        badge.textContent = value.text;
        cell.append(badge);
      } else if (value && typeof value === "object") {
        cell.textContent = value.text;
        if (value.tone) cell.className = value.tone;
      } else {
        cell.textContent = value;
      }
    }
  }
  return element;
}

function toned(value, digits = 2) {
  if (value == null || Number.isNaN(value)) return "—";
  return { text: signed(value, digits), tone: value > 0 ? "up" : value < 0 ? "down" : "" };
}

function section(parent, title, note) {
  const block = document.createElement("section");
  block.className = "report-block";
  const heading = document.createElement("h3");
  heading.textContent = title;
  block.append(heading);
  if (note) {
    const text = document.createElement("p");
    text.className = "desk-note";
    text.textContent = note;
    block.append(text);
  }
  parent.append(block);
  return block;
}

function renderReport(stats) {
  const body = document.getElementById("strategy-body");
  body.replaceChildren();
  const folio = stats.portfolio;
  const total = stats.total;

  const result = section(body, "Микс за год истории", "Сильные сигналы A+B+C с фильтрами. Портфель: не больше 2 сделок одновременно, цель 2 стопа.");
  const tiles = document.createElement("div");
  tiles.className = "tiles";
  tiles.append(
    tile("Сильных сигналов", String(total.n), "", `~${folio.perDay} сделки в день в портфеле`),
    tile("Цель достигнута", percent(total.hit2), total.hit2 >= 0.34 ? "up" : "warn", "для безубытка при цели 2 стопа нужно 33%"),
    tile("Средний итог", `${signed(total.r2)} стопа`, toneOf(total.r2), `обучение ${signed(total.train)} · проверка ${signed(total.test)}`),
    tile("В портфеле", `${signed(folio.mean, 3)} стопа`, toneOf(folio.mean), `${folio.trades} сделок · серия минусов до ${folio.streak}`),
  );
  result.append(tiles);
  const risks = Object.entries(folio.risks);
  result.append(table(["Риск на сделку", "200$ через год", "Худшая просадка"], risks.map(([risk, item]) => [
    `${Math.round(Number(risk) * 100)}%`, `${money(item.final)}$`, { text: percent(item.drawdown), tone: "down" },
  ])));
  const equity = document.createElement("div");
  equity.id = "equity";
  result.append(equity);
  const legendNote = document.createElement("p");
  legendNote.className = "desk-note";
  legendNote.textContent = "Счёт с 200$ по сделкам портфеля: серый — риск 1%, жёлтый — 2%, красный — 5%.";
  result.append(legendNote);
  drawEquity(equity, folio.risks);

  const months = folded(body, "По месяцам", "Сумма результатов сделок портфеля в стопах.");
  months.append(table(["Месяц", "Сделок", "Итог"], folio.months.map((row) => [row.month, row.n, toned(row.r, 1)])));

  const groups = folded(body, "Паттерны по группам монет", "Цель — доля сделок, дошедших до 2 стопов. Итог — средний результат после комиссий.");
  const order = ["BTC", "повторяет BTC", "повторяет BTC с усилением", "живёт сама"];
  const rows = [];
  for (const [letter, item] of Object.entries(stats.patterns)) {
    for (const label of order) {
      const group = item.byGroup[label];
      if (group) rows.push([`${letter}. ${item.name}`, label, group.n, percent(group.hit2), toned(group.r2)]);
    }
  }
  groups.append(table(["Паттерн", "Группа", "Сигналов", "Цель", "Итог"], rows));

  const singles = folded(body, "15 паттернов по отдельности", "Без фильтров каждый в минусе: обучение (первые 8 месяцев) и проверка (последние 4).");
  singles.append(table(["Паттерн", "Сигналов", "Цель 2", "Обучение", "Проверка", "Комиссия, стопа"], stats.singles.map((item) => [
    item.name, item.n, percent(item.hit2), toned(item.train), toned(item.test), item.cost.toFixed(2),
  ])));

  const cards = folded(body, "Карточки 50 монет", `Цифры по монете показаны от ${MIN_COIN_SAMPLE} сигналов; иначе правила группы. Нажмите на монету, чтобы открыть её график. Полный текст: docs/STRATEGY.md.`);
  const grid = document.createElement("div");
  grid.className = "coin-grid";
  for (const card of stats.coins) grid.append(coinCard(card));
  cards.append(grid);
}

function folded(parent, title, note) {
  const block = document.createElement("details");
  block.className = "report-block";
  const summary = document.createElement("summary");
  summary.textContent = title;
  block.append(summary);
  if (note) {
    const text = document.createElement("p");
    text.className = "desk-note";
    text.textContent = note;
    block.append(text);
  }
  parent.append(block);
  return block;
}

function coinCard(card) {
  const node = document.createElement("button");
  node.type = "button";
  node.className = "coin-card";
  const title = document.createElement("b");
  title.textContent = `${prettySymbol(card.symbol)} · ${card.label || "нет данных"}`;
  node.append(title);
  const link = document.createElement("span");
  link.textContent = card.symbol === "BTCUSDT" || card.corr1h == null
    ? "Ведущая монета"
    : `Корреляция с BTC ${card.corr1h.toFixed(2)} · бета ${card.beta1h.toFixed(2)} · за провалом BTC ${percent(card.dumpFollow)}`;
  node.append(link);
  for (const [letter, item] of Object.entries(card.patterns)) {
    const line = document.createElement("span");
    if (!item.allowed) {
      line.textContent = `${letter}: не торгуем`;
      line.className = "down";
    } else if (item.coin && item.coin.n >= MIN_COIN_SAMPLE) {
      line.innerHTML = `${letter}: ${item.coin.n} сигн., цель ${percent(item.coin.hit2)}, <b class="${item.coin.r2 > 0 ? "up" : "down"}">${signed(item.coin.r2)}</b>`;
    } else {
      line.textContent = `${letter}: мало сигналов (${item.coin ? item.coin.n : 0}), по группе ${item.group ? signed(item.group.r2) : "—"}`;
    }
    node.append(line);
  }
  node.addEventListener("click", () => openCoin(card.symbol));
  return node;
}

function drawEquity(container, risks) {
  if (state.equityChart) state.equityChart.remove();
  const equityChart = LightweightCharts.createChart(container, {
    autoSize: true,
    layout: { background: { type: "solid", color: "#0B0E11" }, textColor: "#848E9C", fontFamily: "Segoe UI, Arial, sans-serif" },
    grid: { vertLines: { color: "rgba(43, 49, 57, 0.5)" }, horzLines: { color: "rgba(43, 49, 57, 0.5)" } },
    rightPriceScale: { borderColor: "#2B3139" },
    timeScale: { borderColor: "#2B3139" },
    handleScroll: false,
    handleScale: false,
  });
  const colors = { "0.01": "#848E9C", "0.02": "#F0B90B", "0.05": "#F6465D" };
  for (const [risk, item] of Object.entries(risks)) {
    const line = equityChart.addLineSeries({ color: colors[risk] || "#EAECEF", lineWidth: 2, priceLineVisible: false });
    const byTime = new Map();
    for (const [time, value] of item.curve) byTime.set(time, value);
    line.setData([...byTime.entries()].map(([time, value]) => ({ time, value })));
  }
  equityChart.timeScale().fitContent();
  state.equityChart = equityChart;
}

async function getJson(url) {
  const response = await fetch(url);
  const payload = await response.json();
  if (!response.ok) throw new Error(payload.error || "Ошибка загрузки");
  return payload;
}
