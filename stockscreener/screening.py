"""スクリーニング条件の判定。"""
from __future__ import annotations

from typing import Callable

import pandas as pd

from .prices import resample

PERIODS = [5, 10, 30, 50, 100]
BODY_RATIO = 0.385  # 下半身系: 実体のうち SMA の上(下)に出ている部分の割合のしきい値


def add_sma(df: pd.DataFrame, periods: list[int]) -> pd.DataFrame:
    out = df.copy()
    for p in periods:
        out[f"SMA{p}"] = out["Close"].rolling(p).mean()
    return out


# ---------------- 各条件の判定(最後の足が条件を満たすか) ----------------
def _ppp(df: pd.DataFrame, reverse: bool) -> bool:
    if len(df) < max(PERIODS) + 1:
        return False
    sma = add_sma(df.tail(max(PERIODS) + 1), PERIODS)
    cur, prev = sma.iloc[-1], sma.iloc[-2]
    vals = [cur[f"SMA{p}"] for p in PERIODS]
    prevs = [prev[f"SMA{p}"] for p in PERIODS]
    if any(pd.isna(v) for v in vals + prevs):
        return False
    if reverse:
        return all(a < b for a, b in zip(vals, vals[1:])) and all(c < p for c, p in zip(vals, prevs))
    return all(a > b for a, b in zip(vals, vals[1:])) and all(c > p for c, p in zip(vals, prevs))


def _body_share(o: float, c: float, sma: float, above: bool) -> float:
    """実体(始値〜終値)のうち、SMA より上(above=True)または下に出ている部分の割合。実体が無い足は 0。"""
    lo, hi = min(o, c), max(o, c)
    body = hi - lo
    if body <= 0 or pd.isna(sma):
        return 0.0
    part = hi - max(lo, sma) if above else min(hi, sma) - lo
    return max(part, 0.0) / body


def _hanshin(df: pd.DataFrame, periods: list[int], above: bool) -> bool:
    """今の足が陽線(above=True)または陰線(above=False)で、実体の BODY_RATIO 以上が全ての SMA の上(下)に出ている。
    前の足では、(色は問わず)実体の位置が同じ状態になっていない = 今の足で初めて SMA の上(下)に出た。"""
    need = max(periods) + 1
    if len(df) < need:
        return False
    sma = add_sma(df.tail(need), periods)

    def positioned(i: int) -> bool:
        row = sma.iloc[i]
        return all(_body_share(row["Open"], row["Close"], row[f"SMA{p}"], above) >= BODY_RATIO for p in periods)

    cur = sma.iloc[-1]
    right_color = cur["Close"] > cur["Open"] if above else cur["Close"] < cur["Open"]
    return right_color and positioned(-1) and not positioned(-2)


def _sma5_direction(df: pd.DataFrame, up: bool) -> bool:
    if len(df) < 6:
        return False
    s = df["Close"].tail(6).rolling(5).mean()
    cur, prev = s.iloc[-1], s.iloc[-2]
    if pd.isna(cur) or pd.isna(prev):
        return False
    return cur > prev if up else cur < prev


def _candles(df: pd.DataFrame, pattern: str) -> bool:
    """最新の3本が、古い順に pattern(例: "陽陰陽")の並びか。始値=終値の足はどちらにも数えない。"""
    if len(df) < 3:
        return False
    last3 = df.tail(3)
    kinds = ["陽" if c > o else "陰" if c < o else "" for o, c in zip(last3["Open"], last3["Close"])]
    return "".join(kinds) == pattern


# ---------------- 条件の一覧(名前, 補足説明, 判定関数) ----------------
_SHARE = f"{BODY_RATIO * 100:g}%"
_CONDITIONS: dict[str, tuple[str, Callable[[pd.DataFrame], bool]]] = {
    "PPP": (
        "SMA5・10・30・50・100 が上から順に並び(5>10>30>50>100)、5本とも前の足より上向き。",
        lambda df: _ppp(df, False),
    ),
    "逆PPP": (
        "SMA5・10・30・50・100 が下から順に並び(5<10<30<50<100)、5本とも前の足より下向き。",
        lambda df: _ppp(df, True),
    ),
    "下半身": (
        f"陽線で、ローソク足の実体(始値〜終値)のうち、SMA5 より上に出ている部分が実体全体の{_SHARE}以上。"
        "前の足では実体がこの位置になっていない(今回の足で初めて SMA5 の上に出た)。前の足の色は問わない。",
        lambda df: _hanshin(df, [5], True),
    ),
    "逆下半身": (
        f"陰線で、ローソク足の実体のうち、SMA5 より下に出ている部分が実体全体の{_SHARE}以上。"
        "前の足では実体がこの位置になっていない(今回の足で初めて SMA5 の下に出た)。前の足の色は問わない。",
        lambda df: _hanshin(df, [5], False),
    ),
    "W下半身": (
        f"陽線で、ローソク足の実体のうち、SMA5 と SMA10 の両方より上に出ている部分が、それぞれ実体全体の{_SHARE}以上。"
        "前の足では(両方は)その位置になっていない。前の足の色は問わない。",
        lambda df: _hanshin(df, [5, 10], True),
    ),
    "W逆下半身": (
        f"陰線で、ローソク足の実体のうち、SMA5 と SMA10 の両方より下に出ている部分が、それぞれ実体全体の{_SHARE}以上。"
        "前の足では(両方は)その位置になっていない。前の足の色は問わない。",
        lambda df: _hanshin(df, [5, 10], False),
    ),
    "赤上昇": (
        "SMA5 が前の足より上昇している(今の足のSMA5 > 前の足のSMA5)。",
        lambda df: _sma5_direction(df, True),
    ),
    "赤下降": (
        "SMA5 が前の足より下降している(今の足のSMA5 < 前の足のSMA5)。",
        lambda df: _sma5_direction(df, False),
    ),
    "陽陰陽": (
        "最新の3本の足が、古い順に 陽線 → 陰線 → 陽線 の並び(陽線は終値>始値、陰線は終値<始値。同値の足は対象外)。",
        lambda df: _candles(df, "陽陰陽"),
    ),
    "陰陽陰": (
        "最新の3本の足が、古い順に 陰線 → 陽線 → 陰線 の並び(同値の足は対象外)。",
        lambda df: _candles(df, "陰陽陰"),
    ),
}

CONDITIONS = list(_CONDITIONS)  # 選択肢に出す名前(PPP, 逆PPP, ...)
DESCRIPTIONS = {name: desc for name, (desc, _) in _CONDITIONS.items()}


def check(df: pd.DataFrame, condition: str) -> bool:
    """最後の足が condition を満たすか。"""
    return _CONDITIONS[condition][1](df)


MODE_ALL = "すべて満たす"
MODE_ANY = "いずれかを満たす"
MODES = [MODE_ALL, MODE_ANY]


def check_many(df: pd.DataFrame, conditions: list[str], mode: str = MODE_ALL) -> bool:
    """複数の条件をまとめて判定する。mode が MODE_ALL なら全て、MODE_ANY ならいずれか。"""
    results = (check(df, c) for c in conditions)  # 遅延評価で、結果が決まった時点で打ち切る
    return all(results) if mode == MODE_ALL else any(results)


def condition_label(conditions: list[str], mode: str = MODE_ALL) -> str:
    return (" + " if mode == MODE_ALL else " / ").join(conditions)


def screen(
    universe: pd.DataFrame, prices: dict[str, pd.DataFrame], timeframe: str,
    conditions: list[str] | str, mode: str = MODE_ALL,
) -> pd.DataFrame:
    if isinstance(conditions, str):
        conditions = [conditions]
    rows = []
    for r in universe.itertuples():
        df = prices.get(r.ticker)
        if df is None:
            continue
        tf = resample(df, timeframe)
        if check_many(tf, conditions, mode):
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
