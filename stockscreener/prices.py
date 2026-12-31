"""株価(日足)の取得・キャッシュ・時間足変換。"""
from __future__ import annotations

import pickle
import time
from typing import Callable

import pandas as pd
import yfinance as yf

from .universe import DATA_DIR

PRICES_PKL = DATA_DIR / "prices.pkl"
CHUNK = 50
OHLCV = ["Open", "High", "Low", "Close", "Volume"]

RULES = {"日足": None, "週足": "W-FRI", "月足": "ME"}
AGG = {"Open": "first", "High": "max", "Low": "min", "Close": "last", "Volume": "sum"}


def load_cache() -> dict[str, pd.DataFrame]:
    if PRICES_PKL.exists():
        with open(PRICES_PKL, "rb") as f:
            return pickle.load(f)
    return {}


def _save_cache(data: dict[str, pd.DataFrame]) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    tmp = PRICES_PKL.with_suffix(".tmp")
    with open(tmp, "wb") as f:
        pickle.dump(data, f)
    tmp.replace(PRICES_PKL)


def _download(tickers: list[str], period: str, retries: int = 3) -> dict[str, pd.DataFrame]:
    """取得結果が空(レート制限など)のときは、間隔を空けて再試行する。"""
    for attempt in range(retries):
        try:
            raw = yf.download(
                tickers, period=period, interval="1d", auto_adjust=False,
                group_by="ticker", threads=True, progress=False,
            )
        except Exception:
            raw = pd.DataFrame()
        if not raw.empty:
            break
        time.sleep(2 * (attempt + 1))
    else:
        return {}
    out: dict[str, pd.DataFrame] = {}
    for t in tickers:
        try:
            df = raw[t][OHLCV].dropna(subset=["Close"])
        except KeyError:
            continue
        if df.empty:
            continue
        df.index = pd.DatetimeIndex(df.index).tz_localize(None).normalize()
        out[t] = df
    return out


def update_prices(
    tickers: list[str],
    full: bool = False,
    progress: Callable[[float, str], None] | None = None,
) -> tuple[dict[str, pd.DataFrame], list[str]]:
    """キャッシュを更新する。キャッシュに無い銘柄は全期間、ある銘柄は直近1か月を取得して結合する。"""
    cache = {} if full else load_cache()
    new = [t for t in tickers if t not in cache]
    old = [t for t in tickers if t in cache]
    jobs = [(new[i:i + CHUNK], "max") for i in range(0, len(new), CHUNK)]
    jobs += [(old[i:i + CHUNK], "1mo") for i in range(0, len(old), CHUNK)]
    for n, (chunk, period) in enumerate(jobs, 1):
        got = _download(chunk, period)
        for t, df in got.items():
            if t in cache:
                df = pd.concat([cache[t], df])
                df = df[~df.index.duplicated(keep="last")].sort_index()
            cache[t] = df
        if progress:
            progress(n / len(jobs), f"株価取得中 {n}/{len(jobs)}")
    _save_cache(cache)
    failed = [t for t in tickers if t not in cache]
    return cache, failed


def resample(df: pd.DataFrame, timeframe: str) -> pd.DataFrame:
    rule = RULES[timeframe]
    if rule is None:
        return df
    return df.resample(rule).agg(AGG).dropna(subset=["Close"])
