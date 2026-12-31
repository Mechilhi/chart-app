"""TradingView 製の Lightweight Charts によるローソク足 + SMA チャート。

ピンチ/ホイールでの拡大縮小、ドラッグでの移動、縦軸の自動調整、十字カーソルなど、
TradingView と同じ操作ができる。
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

import pandas as pd
import streamlit.components.v1 as components

from .prices import RULES, resample
from .screening import add_sma

LIB_URL = "https://unpkg.com/lightweight-charts@4.2.0/dist/lightweight-charts.standalone.production.js"

# TradingView の標準色
UP_COLOR = "#26a69a"
DOWN_COLOR = "#ef5350"

# 移動平均線の初期設定(期間, 色)。期間は画面から変更できる。
DEFAULT_SMA_LINES = [
    (5, "#ff4d4f"),    # 赤
    (10, "#22c55e"),   # 緑
    (20, "#15803d"),   # 濃い緑
    (30, "#3b82f6"),   # 青
    (50, "#a855f7"),   # 紫
    (75, "#38bdf8"),   # 水色
    (100, "#facc15"),  # 黄
    (200, "#f472b6"),  # ピンク
    (300, "#fb923c"),  # オレンジ
]
DEFAULT_WIDTH = 1.5


@dataclass
class SmaStyle:
    period: int
    show: bool
    color: str
    width: float


@dataclass
class PriceLine:
    price: float
    color: str
    title: str


def _payload(
    df_daily: pd.DataFrame, timeframe: str, bars: int, styles: list[SmaStyle],
    history: int | None = None, with_dates: bool = False,
) -> dict:
    df = resample(df_daily, timeframe)
    if with_dates:
        # 週足・月足の各足が、実際に終わった営業日(休日で週末・月末とずれることがある)
        rule = RULES[timeframe]
        dates = pd.Series(df_daily.index, index=df_daily.index)
        last = dates if rule is None else dates.resample(rule).max()
        df = df.assign(_d=last.reindex(df.index))
    shown = sorted((s for s in styles if s.show), key=lambda s: s.period)
    df = add_sma(df, sorted({s.period for s in shown}))
    # 画面に出す本数(bars)より前も、左へスクロールして見られるよう余分に渡す
    df = df.tail(history or max(bars * 3, bars + 300))
    times = df.index.strftime("%Y-%m-%d")

    candles = [
        {"time": t, "open": round(o, 2), "high": round(h, 2), "low": round(lo, 2), "close": round(c, 2)}
        for t, o, h, lo, c in zip(times, df["Open"], df["High"], df["Low"], df["Close"])
    ]
    if with_dates:
        for cd, d in zip(candles, df["_d"].dt.strftime("%Y-%m-%d")):
            cd["d"] = d
    lines = []
    for s in shown:
        col = df[f"SMA{s.period}"]
        data = [{"time": t, "value": round(v, 2)} for t, v in zip(times, col) if pd.notna(v)]
        lines.append({"name": f"SMA{s.period}", "color": s.color, "width": s.width, "data": data})
    return {"candles": candles, "lines": lines, "bars": min(bars, len(candles))}


_TEMPLATE = """<!doctype html>
<html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1, user-scalable=no">
<style>
  html, body { margin:0; padding:0; background:#0b1220; overflow:hidden; font-family:-apple-system,"Hiragino Sans","Noto Sans JP",sans-serif; }
  #wrap { position:relative; width:100%; height:__HEIGHT__px; border:1px solid #1e2f52; border-radius:12px; overflow:hidden; box-sizing:border-box; }
  #chart { position:absolute; inset:0; }
  #legend { position:absolute; left:10px; top:6px; z-index:5; pointer-events:none; color:#c7d2e8; font-size:12px; line-height:1.55; max-width:calc(100% - 80px); }
  #legend .title { font-size:14px; font-weight:700; color:#e6edf7; }
    #legend .ohlc { display:flex; flex-wrap:wrap; gap:0 8px; }
  #legend .sma { display:flex; flex-wrap:wrap; gap:0 9px; }
  #legend .sma span { white-space:nowrap; }
  @media (max-width:520px){ #legend { font-size:10.5px; line-height:1.4; max-width:calc(100% - 64px); } #legend .title { font-size:12px; } }
</style></head>
<body>
<div id="wrap"><div id="chart"></div><div id="legend"></div></div>
<script src="__LIB__"></script>
<script>
const D = __DATA__;
const UP = "__UP__", DOWN = "__DOWN__";
const el = document.getElementById("chart");
const chart = LightweightCharts.createChart(el, {
  autoSize: true,
  layout: { background: { type: "solid", color: "#0b1220" }, textColor: "#9fb0cf", fontSize: 12 },
  grid: { vertLines: { color: "#142039" }, horzLines: { color: "#142039" } },
  crosshair: { mode: LightweightCharts.CrosshairMode.Normal },
  rightPriceScale: { borderColor: "#1e2f52", scaleMargins: { top: 0.2, bottom: 0.08 } },
  timeScale: { borderColor: "#1e2f52", rightOffset: 6, minBarSpacing: 0.5, fixLeftEdge: false },
  localization: { dateFormat: "yyyy/MM/dd" },
  // ホイール・ピンチで拡大縮小、ドラッグで移動。縦方向のスワイプはページのスクロールに使う。
  handleScroll: { mouseWheel: true, pressedMouseMove: true, horzTouchDrag: true, vertTouchDrag: false },
  handleScale: { mouseWheel: true, pinch: true, axisPressedMouseMove: true, axisDoubleClickReset: true },
  kineticScroll: { touch: true, mouse: false },
});

const candle = chart.addCandlestickSeries({
  upColor: UP, downColor: DOWN, borderUpColor: UP, borderDownColor: DOWN,
  wickUpColor: UP, wickDownColor: DOWN,
  priceFormat: { type: "price", precision: 1, minMove: 0.1 },
});
candle.setData(D.candles);

const lineSeries = D.lines.map(l => {
  const s = chart.addLineSeries({
    color: l.color, lineWidth: l.width, priceLineVisible: false, lastValueVisible: false,
    crosshairMarkerVisible: false,
    priceFormat: { type: "price", precision: 1, minMove: 0.1 },
  });
  s.setData(l.data);
  return s;
});

(D.priceLines || []).forEach(p => candle.createPriceLine({
  price: p.price, color: p.color, lineWidth: 1, lineStyle: LightweightCharts.LineStyle.Dashed,
  axisLabelVisible: true, title: p.title,
}));

const n = D.candles.length;
chart.timeScale().setVisibleLogicalRange({ from: n - D.bars, to: n + 6 });

// 凡例(十字カーソルの位置の値。カーソルが無いときは最新の値)
const legend = document.getElementById("legend");
const fmt = v => (v === undefined || v === null) ? "-" : v.toLocaleString("ja-JP", { minimumFractionDigits: 1, maximumFractionDigits: 1 });
function render(c, vals, hover) {
  let ohlc = "";
  if (c) {
    const col = c.close >= c.open ? UP : DOWN;
    ohlc = `<div class="ohlc" style="color:${col}"><span>始 ${fmt(c.open)}</span><span>高 ${fmt(c.high)}</span><span>安 ${fmt(c.low)}</span><span>終 ${fmt(c.close)}</span></div>`;
  }
  const narrow = el.clientWidth < 520;
  const sma = (narrow && !hover) ? "" : D.lines.map((l, i) => `<span style="color:${l.color}">${l.name} ${fmt(vals[i])}</span>`).join("");
  legend.innerHTML = `<div class="title">__TITLE__</div>${ohlc}<div class="sma">${sma}</div>`;
}
const last = D.candles[n - 1];
const lastVals = D.lines.map(l => l.data.length ? l.data[l.data.length - 1].value : undefined);
render(last, lastVals);
chart.subscribeCrosshairMove(param => {
  if (!param.time || !param.seriesData.get(candle)) { render(last, lastVals); return; }
  const c = param.seriesData.get(candle);
  render(c, lineSeries.map(s => { const d = param.seriesData.get(s); return d ? d.value : undefined; }), true);
});
</script></body></html>
"""


def render_chart(
    df_daily: pd.DataFrame,
    timeframe: str,
    title: str,
    bars: int,
    styles: list[SmaStyle],
    price_lines: list[PriceLine] | None = None,
    height: int = 460,
) -> None:
    data = _payload(df_daily, timeframe, bars, styles)
    data["priceLines"] = [{"price": p.price, "color": p.color, "title": p.title} for p in (price_lines or [])]
    safe = lambda obj: json.dumps(obj, ensure_ascii=False).replace("</", "<\\/")
    html = (
        _TEMPLATE
        .replace("__HEIGHT__", str(height))
        .replace("__LIB__", LIB_URL)
        .replace("__DATA__", safe(data))
        .replace("__UP__", UP_COLOR)
        .replace("__DOWN__", DOWN_COLOR)
        .replace("__TITLE__", (f"{title}　{timeframe}").replace("<", "&lt;").replace(">", "&gt;"))
    )
    components.html(html, height=height + 4)


# ---------------- 開始日をチャートから選ぶ ----------------
_date_picker = components.declare_component(
    "date_picker", path=str(Path(__file__).resolve().parent / "components" / "date_picker")
)


def pick_start_date(
    df_daily: pd.DataFrame,
    timeframe: str,
    code: str,
    title: str,
    bars: int,
    styles: list[SmaStyle],
    selected: str | None = None,
    height: int = 460,
    key: str = "start_picker",
) -> dict | None:
    """チャートをクリック/タップした足の最終営業日を返す。{"date", "code", "tf"} または None。"""
    data = _payload(df_daily, timeframe, bars, styles, history=3000, with_dates=True)
    sig = hashlib.md5(json.dumps([code, timeframe, data["lines"], len(data["candles"]), data["candles"][-1]],
                                 ensure_ascii=False).encode()).hexdigest()
    return _date_picker(
        key=key, default=None, sig=sig, selected=selected, height=height, code=code, tf=timeframe,
        title=f"{title}　{timeframe}".replace("<", "&lt;").replace(">", "&gt;"),
        up=UP_COLOR, down=DOWN_COLOR, **data,
    )
