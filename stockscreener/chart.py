"""Plotly によるローソク足 + SMA チャート。"""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd
import plotly.graph_objects as go

from .prices import resample
from .screening import add_sma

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


def build_chart(
    df_daily: pd.DataFrame,
    timeframe: str,
    title: str,
    bars: int,
    styles: list[SmaStyle],
    height: int = 460,
) -> go.Figure:
    df = resample(df_daily, timeframe)
    shown = sorted((ln for ln in styles if ln.show), key=lambda ln: ln.period)
    df = add_sma(df, sorted({ln.period for ln in shown})).tail(bars)

    fig = go.Figure()
    fig.add_trace(go.Candlestick(
        x=df.index, open=df["Open"], high=df["High"], low=df["Low"], close=df["Close"],
        name="価格",
        increasing=dict(line=dict(color="#e5e7eb"), fillcolor="#e5e7eb"),
        decreasing=dict(line=dict(color="#7c93bd"), fillcolor="#334a73"),
    ))
    for ln in shown:
        fig.add_trace(go.Scatter(
            x=df.index, y=df[f"SMA{ln.period}"], mode="lines", name=f"SMA{ln.period}",
            line=dict(color=ln.color, width=ln.width), hoverinfo="y+name",
        ))

    layout = dict(
        title=dict(text=f"{title}　{timeframe}", font=dict(size=16)),
        template="plotly_dark", height=height,
        paper_bgcolor="#0b1220", plot_bgcolor="#0f1a30", margin=dict(l=10, r=10, t=45, b=10),
        xaxis_rangeslider_visible=False, hovermode="x unified",
        legend=dict(orientation="h", y=1.02, x=1, xanchor="right"),
        yaxis=dict(side="right"),
    )
    if timeframe == "日足" and len(df) > 1:
        all_days = pd.date_range(df.index[0], df.index[-1], freq="D")
        layout["xaxis_rangebreaks"] = [dict(values=all_days.difference(df.index).strftime("%Y-%m-%d").tolist())]
    fig.update_layout(**layout)
    fig.update_xaxes(gridcolor="#1c2a47", zeroline=False)
    fig.update_yaxes(gridcolor="#1c2a47", zeroline=False)
    return fig
