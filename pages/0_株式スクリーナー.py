"""株式スクリーナー (日経225 + JPX日経400)。起動: streamlit run app.py"""
from __future__ import annotations

import streamlit as st

from stockscreener.tvchart import render_chart
from stockscreener.prices import update_prices
from stockscreener.screening import CONDITIONS, DESCRIPTIONS, MODE_ALL, MODES, condition_label, screen
from stockscreener.ui import TIMEFRAMES, chart_settings, get_prices, is_mobile, is_server, page_header, start_page, user_watchlist
from stockscreener.universe import load_universe

st.set_page_config(page_title="株式スクリーナー", page_icon="📈", layout="wide")
user = start_page()


@st.cache_data(show_spinner="銘柄一覧を取得中...")
def get_universe(refresh_token: int):
    return load_universe(refresh=refresh_token > 0)


st.session_state.setdefault("price_version", 0)
st.session_state.setdefault("universe_token", 0)
st.session_state.setdefault("result", None)

try:
    universe = get_universe(st.session_state.universe_token)
except Exception as e:  # ネットワーク・形式変更
    st.error(f"銘柄一覧を取得できませんでした: {e}")
    st.stop()

# ---------------- サイドバー ----------------
with st.sidebar:
    st.header("① データ")
    targets = st.multiselect("対象", ["日経225", "JPX日経400"], default=["日経225", "JPX日経400"])
    mask = False
    if "日経225" in targets:
        mask = mask | universe["n225"]
    if "JPX日経400" in targets:
        mask = mask | universe["jpx400"]
    uni = universe[mask] if targets else universe.iloc[0:0]
    prices = get_prices(st.session_state.price_version)
    have = sum(t in prices for t in uni["ticker"])
    st.caption(f"対象 {len(uni)} 銘柄 / 株価取得済み {have} 銘柄")

    if is_server():
        last = max((df.index[-1] for df in prices.values()), default=None)
        st.caption("株価は自動で更新されます" + (f"(最新: {last:%Y-%m-%d})" if last is not None else ""))
    else:
        c1, c2 = st.columns(2)
        if c1.button("株価を更新", width="stretch", help="初回は全期間(数分)、2回目以降は直近1か月の差分のみ取得します"):
            bar = st.progress(0.0, "準備中...")
            _, failed = update_prices(universe["ticker"].tolist(), progress=lambda r, m: bar.progress(r, m))
            bar.empty()
            st.session_state.price_version += 1
            st.session_state.failed = failed
            st.rerun()
        if c2.button("銘柄表を更新", width="stretch", help="日経225・JPX400の構成銘柄を再取得します"):
            st.session_state.universe_token += 1
            get_universe.clear()
            st.rerun()
    if st.session_state.get("failed") and not is_server():
        st.warning(f"取得できなかった銘柄: {len(st.session_state.failed)} 件")

    st.header("② スクリーニング")
    screen_tf = st.radio("対象の時間足", TIMEFRAMES, index=0, horizontal=True)
    selected = st.pills("条件(複数選択できます)", CONDITIONS, selection_mode="multi", default=["PPP"]) or []
    mode = MODE_ALL
    if len(selected) >= 2:
        mode = st.radio("複数選んだとき", MODES, horizontal=True, help="「すべて満たす」は絞り込み、「いずれかを満たす」は和集合です")
    for name in selected:
        st.caption(f"**{name}**: {DESCRIPTIONS[name]}")
    if not selected:
        st.caption("条件を1つ以上選んでください。")
    with st.expander("全条件の詳細"):
        for name in CONDITIONS:
            st.markdown(f"**{name}**  \n{DESCRIPTIONS[name]}")
    run = st.button("抽出する", type="primary", width="stretch", disabled=have == 0 or not selected)

    st.header("③ チャート表示")
    shown_tfs, layout_mode, bars, styles = chart_settings()

# ---------------- 抽出 ----------------
if run:
    with st.spinner("抽出中..."):
        res = screen(uni, prices, screen_tf, selected, mode)
    st.session_state.result = dict(df=res, tf=screen_tf, cond=condition_label(selected, mode), total=len(uni))

result = st.session_state.result

page_header("STOCK SCREENER", "株式スクリーナー")
if have == 0:
    st.info("左の「株価を更新」を押して株価データを取得してください(初回は数分かかります)。")
    st.stop()
if result is None:
    st.info("左のサイドバーで時間足と条件を選び、「抽出する」を押してください。")
    st.stop()

df_res = result["df"]
mobile = is_mobile()
left, right = st.columns([1, 3.2], gap="medium")

with left:
    st.subheader(f"抽出結果 {len(df_res)} 件")
    st.caption(f"{result['tf']} / {result['cond']}　(対象 {result['total']} 銘柄中)")
    if df_res.empty:
        st.info("条件を満たす銘柄はありません。")
        st.stop()
    event = st.dataframe(
        df_res[["コード", "銘柄名", "終値"]] if mobile else df_res,
        hide_index=True, width="stretch", height=300 if mobile else 620,
        on_select="rerun", selection_mode="single-row",
        column_config={"終値": st.column_config.NumberColumn(format="%.1f")},
    )

rows = event.selection.rows
row = df_res.iloc[rows[0]] if rows else df_res.iloc[0]
code, name = row["コード"], row["銘柄名"]
daily = prices.get(f"{code}.T")

with right:
    st.subheader(f"{code}  {name}")
    if st.button("この銘柄でデモ取引", help="過去のある日付からチャートを進めながら売買の練習をします"):
        st.session_state.demo_code = code
        st.switch_page("pages/1_デモ取引.py")
    with st.expander("⭐ 観察銘柄に保存"):
        wl = user_watchlist(user)
        w1, w2 = st.columns(2)
        folder = w1.selectbox("保存先フォルダ", list(wl.folders), key="wl_folder")
        new_folder = w2.text_input("新しいフォルダ名(入力すると、こちらに保存)", key="wl_new")
        target = new_folder.strip() or folder
        b1, b2 = st.columns(2)
        if b1.button(f"この銘柄を「{target}」に保存", width="stretch"):
            n = wl.add(target, [(code, name)], note=f"{result['tf']} {result['cond']}")
            st.toast(f"「{target}」に保存しました" if n else f"「{target}」には登録済みです")
        if b2.button(f"抽出結果 {len(df_res)} 件を「{target}」に保存", width="stretch"):
            n = wl.add(target, list(zip(df_res["コード"], df_res["銘柄名"])), note=f"{result['tf']} {result['cond']}")
            st.toast(f"{n} 件を「{target}」に保存しました(登録済みは除く)")
    if not rows:
        st.caption("一覧から銘柄を選ぶとチャートが切り替わります(現在は先頭の銘柄)。")
    if daily is None or not shown_tfs:
        st.info("表示する時間足を選択してください。" if daily is not None else "株価データがありません。")
    else:
        cols = st.columns(len(shown_tfs)) if layout_mode == "横" else [st.container() for _ in shown_tfs]
        for col, tf in zip(cols, shown_tfs):
            with col:
                render_chart(daily, tf, f"{code} {name}", bars[tf], styles, height=380 if mobile else 460)
