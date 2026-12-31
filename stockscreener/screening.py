"""PPP / 逆PPP の判定。"""
from __future__ import annotations

import pandas as pd

from .prices import resample

PERIODS = [5, 10, 30, 50, 100]
PPP = "PPP (5>10>30>50>100 かつ全て上向き)"
REVERSE_PPP = "逆PPP (5<10<30<50<100 かつ全て下向き)"
CONDITIONS = [PPP, REVERSE_PPP]


def add_sma(df: pd.DataFrame, periods: list[int]) -> pd.DataFrame:
    out = df.copy()
    for p in periods:
        out[f"SMA{p}"] = out["Close"].rolling(p).mean()
    return out


def check(df: pd.DataFrame, condition: str) -> bool:
    """最後の足と1本前の足を比べて判定する。SMAが算出できない場合は False。"""
    if len(df) < max(PERIODS) + 1:
        return False
    sma = add_sma(df.tail(max(PERIODS) + 1), PERIODS)
    cur, prev = sma.iloc[-1], sma.iloc[-2]
    vals = [cur[f"SMA{p}"] for p in PERIODS]
    prevs = [prev[f"SMA{p}"] for p in PERIODS]
    if any(pd.isna(v) for v in vals + prevs):
        return False
    if condition == PPP:
        ordered = all(a > b for a, b in zip(vals, vals[1:]))
        direction = all(c > p for c, p in zip(vals, prevs))
    else:
        ordered = all(a < b for a, b in zip(vals, vals[1:]))
        direction = all(c < p for c, p in zip(vals, prevs))
    return ordered and direction


def screen(
    universe: pd.DataFrame, prices: dict[str, pd.DataFrame], timeframe: str, condition: str
) -> pd.DataFrame:
    rows = []
    for r in universe.itertuples():
        df = prices.get(r.ticker)
        if df is None:
            continue
        tf = resample(df, timeframe)
        if check(tf, condition):
            last = tf.iloc[-1]
            rows.append({
                "コード": r.code,
                "銘柄名": r.name,
                "日経225": "●" if r.n225 else "",
                "JPX400": "●" if r.jpx400 else "",
                "終値": round(float(last["Close"]), 1),
                "最終日": df.index[-1].strftime("%Y-%m-%d"),
            })
    return pd.DataFrame(rows, columns=["コード", "銘柄名", "日経225", "JPX400", "終値", "最終日"])
