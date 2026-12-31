"""観察銘柄: フォルダ別に保存した銘柄を一覧し、チャートを確認する。"""
from __future__ import annotations

import pandas as pd
import streamlit as st

from stockscreener.tvchart import render_chart
from stockscreener.ui import chart_settings, get_prices, is_mobile, page_header, start_page, user_watchlist
from stockscreener.watchlist import DEFAULT_FOLDER, Watchlist

st.set_page_config(page_title="観察銘柄", page_icon="⭐", layout="wide")
user = start_page()

prices = get_prices(st.session_state.get("price_version", 0))
wl = user_watchlist(user)

with st.sidebar:
    st.header("① フォルダ")
    folder = st.radio(
        "フォルダ", list(wl.folders), key="wl_view_folder",
        format_func=lambda f: f"{f} ({len(wl.folders[f])})", label_visibility="collapsed",
    )
    with st.form("newfolder", clear_on_submit=True, border=False):
        name = st.text_input("新しいフォルダ", placeholder="フォルダ名", label_visibility="collapsed")
        if st.form_submit_button("フォルダを作成", width="stretch"):
            if wl.create_folder(name):
                st.rerun()
            else:
                st.warning("空のフォルダ名、または同名のフォルダがあります。")
    if folder != DEFAULT_FOLDER and st.button("このフォルダを削除", help="中の銘柄は「未分類」に移ります"):
        wl.delete_folder(folder)
        st.rerun()

    st.header("② チャート表示")
    shown_tfs, layout_mode, bars, styles = chart_settings()

page_header("WATCHLIST", "観察銘柄")
items = wl.folders.get(folder, [])
if not items:
    st.info(f"「{folder}」に銘柄がありません。スクリーナーの「観察銘柄に保存」から追加できます。")
    st.stop()

mobile = is_mobile()
left, right = st.columns([1, 3.2], gap="medium")
df = pd.DataFrame(items).rename(columns={"code": "コード", "name": "銘柄名", "added": "追加日", "note": "メモ"})
with left:
    st.subheader(f"{folder}  {len(df)} 件")
    event = st.dataframe(
        df[["コード", "銘柄名", "追加日", "メモ"]], hide_index=True, width="stretch", height=280 if mobile else 560,
        on_select="rerun", selection_mode="single-row",
    )

rows = event.selection.rows
row = df.iloc[rows[0]] if rows else df.iloc[0]
code, nm = row["コード"], row["銘柄名"]
daily = prices.get(f"{code}.T")

with right:
    st.subheader(f"{code}  {nm}")
    a, b, c = st.columns([1, 1.6, 1])
    if a.button("デモ取引へ", width="stretch"):
        st.session_state.demo_code = code
        st.switch_page("pages/1_デモ取引.py")
    others = [f for f in wl.folders if f != folder]
    if others:
        dst = b.selectbox("移動先", others, key="wl_move_dst", label_visibility="collapsed")
        if b.button(f"「{dst}」へ移動", width="stretch"):
            wl.move(folder, dst, code)
            st.rerun()
    if c.button("削除", width="stretch"):
        wl.remove(folder, code)
        st.rerun()
    if not rows:
        st.caption("一覧から銘柄を選ぶとチャートが切り替わります(現在は先頭の銘柄)。")
    if daily is None:
        st.info("この銘柄の株価データがありません。")
    elif not shown_tfs:
        st.info("表示する時間足を選択してください。")
    else:
        cols = st.columns(len(shown_tfs)) if layout_mode == "横" else [st.container() for _ in shown_tfs]
        for col, tf in zip(cols, shown_tfs):
            with col:
                render_chart(daily, tf, f"{code} {nm}", bars[tf], styles, height=380 if mobile else 460)
