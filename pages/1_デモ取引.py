"""デモ取引: 過去のチャートを1本ずつ進めながら、買い・売りの保有株数を変えて損益を確認する。"""
from __future__ import annotations

import unicodedata
from copy import deepcopy
from datetime import timedelta

import pandas as pd
import streamlit as st

from stockscreener.tvchart import PriceLine, pick_start_date, render_chart
from stockscreener.trading import Book
from stockscreener.ui import TIMEFRAMES, chart_settings, get_prices, is_mobile, page_header, row_marker, start_page
from stockscreener.universe import load_universe

st.set_page_config(page_title="デモ取引", page_icon="🎮", layout="wide")
start_page()
mobile = is_mobile()

universe = load_universe()
prices = get_prices(st.session_state.get("price_version", 0))
names = dict(zip(universe["code"], universe["name"]))
codes = [c for c in universe["code"] if f"{c}.T" in prices]
if not codes:
    st.info("株価データがありません。スクリーナーのページで「株価を更新」を押してください。")
    st.stop()

S = st.session_state


def start_demo(code: str, start: pd.Timestamp) -> None:
    daily = prices[f"{code}.T"]
    idx = int(daily.index.searchsorted(start))
    S.demo = dict(code=code, cursor=min(idx, len(daily) - 1), book=Book(), hist=[], snaps=[])
    S.demo["start"] = S.demo["cursor"]
    S.demo["hist"].append((daily.index[S.demo["cursor"]], 0.0))
    S.in_long = S.in_short = 0


def advance(n: int) -> None:
    d = S.demo
    daily = prices[f"{d['code']}.T"]
    for _ in range(n):
        if d["cursor"] >= len(daily) - 1:
            break
        # 進める前の状態(その日の注文を含む)を保存しておく
        d["snaps"].append((d["cursor"], deepcopy(d["book"]), list(d["hist"])))
        d["cursor"] += 1
        close = float(daily["Close"].iloc[d["cursor"]])
        d["hist"].append((daily.index[d["cursor"]], d["book"].total(close)))


def back(n: int) -> None:
    """n日前の終了時点の状態に戻す。戻した先より後の注文・損益は破棄される。"""
    d = S.demo
    target = max(d["cursor"] - n, d["start"])
    while d["snaps"]:
        cursor, book, hist = d["snaps"].pop()
        if cursor <= target:
            d["cursor"], d["book"], d["hist"] = cursor, book, hist
            break
    S.in_long, S.in_short = d["book"].long.qty, d["book"].short.qty


def apply_order(long_t: int, short_t: int) -> None:
    d = S.demo
    daily = prices[f"{d['code']}.T"]
    date, close = daily.index[d["cursor"]], float(daily["Close"].iloc[d["cursor"]])
    d["book"].set_long(int(long_t), close, date)
    d["book"].set_short(int(short_t), close, date)
    d["hist"][-1] = (date, d["book"].total(close))


def close_all() -> None:
    S.in_long = S.in_short = 0
    apply_order(0, 0)


# ---------------- サイドバー ----------------
with st.sidebar:
    st.header("① 銘柄と開始日")
    default_code = S.get("demo_code", codes[0])
    typed = unicodedata.normalize("NFKC", st.text_input("コードで検索(4桁)", placeholder="例: 7203", max_chars=4)).strip().upper()
    if typed and typed in codes:
        default_code = typed
    elif typed:
        st.warning(f"{typed} は対象銘柄(日経225・JPX400)にありません。")
    code = st.selectbox(
        "銘柄(一覧から選択)", codes, index=codes.index(default_code) if default_code in codes else 0,
        format_func=lambda c: f"{c} {names.get(c, '')}",
    )
    daily_all = prices[f"{code}.T"]
    first, last = daily_all.index[0].date(), daily_all.index[-1].date()
    # SMA300(月足は25年分)に十分な履歴を持てるよう、既定は約3年前
    default_start = max(first + timedelta(days=400), last - timedelta(days=3 * 365))
    mode = st.radio("開始日の指定方法", ["日付を入力", "チャートで選ぶ"], horizontal=True)
    start_ts = None
    if mode == "日付を入力":
        start = st.date_input("開始日", value=min(default_start, last), min_value=first, max_value=last)
        start_ts = pd.Timestamp(start)
    else:
        picked = S.get("start_picker")  # チャートをクリックした結果(前回までの操作)
        if picked and picked.get("code") == code:
            start_ts = pd.Timestamp(picked["date"])
            st.success(f"選択中の開始日: {picked['date']}")
        else:
            st.info("右の画面のチャートで、開始したい足をクリック(タップ)してください。")
    if st.button("この条件で開始 / やり直す", type="primary", width="stretch", disabled=start_ts is None):
        start_demo(code, start_ts)
        st.rerun()

    st.header("② チャート表示")
    shown_tfs, layout_mode, bars, styles = chart_settings()

page_header("TRADING SIMULATOR", "デモ取引")
if mode == "チャートで選ぶ":
    with st.expander("📍 開始日をチャートから選ぶ", expanded="demo" not in S):
        pick_tf = st.radio("時間足", TIMEFRAMES, index=1, horizontal=True, key="pick_tf")
        st.caption("週足・月足を選んだときは、その足の最終営業日から始まります。ホイールやピンチで拡大縮小、ドラッグで移動できます。")
        cur = S.get("start_picker")
        pick_start_date(
            daily_all, pick_tf, code, f"{code} {names.get(code, '')}",
            {"日足": 500, "週足": 300, "月足": 200}[pick_tf], styles, height=380 if mobile else 460,
            selected=cur["date"] if cur and cur.get("code") == code else None,
        )
if "demo" not in S:
    st.info("サイドバー(スマホは左上の「>>」)で銘柄と開始日を選び、「この条件で開始」を押してください。開始日より先のチャートは表示されません。")
    st.stop()

d = S.demo
daily = prices[f"{d['code']}.T"]
cursor = d["cursor"]
visible = daily.iloc[: cursor + 1]
date, close = visible.index[-1], float(visible["Close"].iloc[-1])
book: Book = d["book"]
at_end = cursor >= len(daily) - 1

# ---------------- 損益サマリー ----------------
st.subheader(f"{d['code']}  {names.get(d['code'], '')}")
m = st.columns(5)
with m[0]:
    row_marker("2x")
m[0].metric("現在日", date.strftime("%Y-%m-%d"))
m[1].metric("終値", f"{close:,.1f}")
m[2].metric("確定損益", f"{book.realized:,.0f}")
m[3].metric("含み損益", f"{book.unrealized(close):,.0f}")
m[4].metric("合計損益", f"{book.total(close):,.0f}", delta=f"{book.total(close):,.0f}")

p = st.columns(2)
for col, label, side, pnl in (
    (p[0], "買い", book.long, (close - book.long.avg) * book.long.qty),
    (p[1], "売り", book.short, (book.short.avg - close) * book.short.qty),
):
    col.markdown(
        f"**{label}** {side.qty:,} 株　平均 {side.avg:,.1f}　含み損益 **{pnl:,.0f}**"
        if side.qty else f"**{label}** 保有なし"
    )

# ---------------- 操作 ----------------
ctl = st.columns([3.2, 3.8])
with ctl[0]:
    st.markdown("**足を進める / 戻る**")
    b = st.columns(4)
    with b[0]:
        row_marker("4")
    for col, label, n in zip(b, ["+1日", "+5日", "+20日", "+60日"], [1, 5, 20, 60]):
        col.button(label, on_click=advance, args=(n,), disabled=at_end, width="stretch", key=f"adv{n}")
    at_start = cursor <= d["start"]
    b = st.columns(4)
    with b[0]:
        row_marker("4")
    for col, label, n in zip(b, ["-1日", "-5日", "-20日", "-60日"], [1, 5, 20, 60]):
        col.button(label, on_click=back, args=(n,), disabled=at_start, width="stretch", key=f"back{n}")
    if not at_start:
        st.caption("戻すと、戻した先より後の注文と損益は取り消されます。")
    if at_end:
        st.caption("データの最終日です。")
with ctl[1]:
    st.markdown("**保有株数を変更**(現在の終値で約定)")
    with st.form("order", border=False):
        f = st.columns([1, 1, 1])
        long_t = f[0].number_input("買い保有", 0, 10_000_000, key="in_long", step=100)
        short_t = f[1].number_input("売り保有", 0, 10_000_000, key="in_short", step=100)
        if not mobile:
            f[2].markdown("&nbsp;")  # PCでは「反映」ボタンを入力欄の高さにそろえる
        ordered = f[2].form_submit_button("反映", type="primary", width="stretch")
    if ordered:
        apply_order(long_t, short_t)
        st.rerun()
    st.button("全決済", on_click=close_all)

# ---------------- チャート ----------------
if not shown_tfs:
    st.info("表示する時間足を選択してください。")
else:
    cols = st.columns(len(shown_tfs)) if layout_mode == "横" else [st.container() for _ in shown_tfs]
    avg_lines = []
    if book.long.qty:
        avg_lines.append(PriceLine(book.long.avg, "#ffffff", "買い平均"))
    if book.short.qty:
        avg_lines.append(PriceLine(book.short.avg, "#38bdf8", "売り平均"))
    for col, tf in zip(cols, shown_tfs):
        with col:
            render_chart(visible, tf, f"{d['code']} {names.get(d['code'], '')}", bars[tf], styles, avg_lines,
                         height=380 if mobile else 460)

# ---------------- 履歴 ----------------
h1, h2 = st.columns([1.6, 1])
with h1:
    st.markdown("**合計損益の推移**")
    hist = pd.DataFrame(d["hist"], columns=["日付", "合計損益"]).set_index("日付")
    st.line_chart(hist, height=220)
with h2:
    st.markdown("**取引履歴**")
    if book.log:
        st.dataframe(pd.DataFrame(book.log[::-1]), hide_index=True, height=220, width="stretch")
    else:
        st.caption("まだ取引はありません。")
