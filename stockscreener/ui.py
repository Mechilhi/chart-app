"""複数ページで共有する Streamlit UI 部品。"""
from __future__ import annotations

import hmac
import os
import re
from datetime import datetime, timedelta, timezone

import streamlit as st

from .tvchart import DEFAULT_SMA_LINES, DEFAULT_WIDTH, SmaStyle
from .prices import PRICES_PKL, load_cache, update_prices
from .universe import DATA_DIR, load_universe
from .watchlist import FileStore, GitHubStore, Watchlist

TIMEFRAMES = ["日足", "週足", "月足"]  # 表示順(チャートは上から日足・週足・月足)
DEFAULT_BARS = {"月足": 120, "週足": 150, "日足": 250}


JST = timezone(timedelta(hours=9))
MIN_COVERAGE = 0.5  # 取得できた銘柄がこの割合を下回ったら失敗とみなす


def _secret(name: str) -> str:
    """環境変数、なければ Streamlit の secrets から読む。"""
    if os.environ.get(name):
        return os.environ[name]
    try:
        return str(st.secrets.get(name, ""))
    except Exception:
        return ""


def is_server() -> bool:
    """公開サーバーとして動いているか。合言葉(APP_PASSWORD)が設定されていれば公開用とみなす。"""
    return bool(_secret("APP_PASSWORD"))


def _market_day_key() -> str:
    """最新のはずの取引日。平日16時(JST)以降は当日、それ以前は直前の平日。キーが変わると株価を再取得する。"""
    now = datetime.now(JST)
    day = now.date() if now.hour >= 16 else now.date() - timedelta(days=1)
    while day.weekday() >= 5:
        day -= timedelta(days=1)
    return day.isoformat()


@st.cache_resource(show_spinner="株価データを取得中です(初回は1分ほどかかります)...", max_entries=1)
def _server_prices(market_day: str):
    """公開サーバー用。メモリに保持し、取引日が変わったときだけ更新する。"""
    tickers = load_universe()["ticker"].tolist()
    data, _ = update_prices(tickers)
    got = sum(t in data for t in tickers)
    if got < len(tickers) * MIN_COVERAGE:  # 例外はキャッシュされないので、次のアクセスで再試行される
        raise RuntimeError(f"株価を取得できませんでした({got}/{len(tickers)}銘柄)")
    return data


@st.cache_resource(show_spinner="株価キャッシュを読み込み中...", max_entries=1)
def _load_prices(mtime: float):
    return load_cache()


def get_prices(version: int = 0):
    """株価データ(銘柄 -> 日足のDataFrame)。公開時は自動更新、手元ではファイルを読む。"""
    if is_server():
        try:
            return _server_prices(_market_day_key())
        except Exception as e:
            st.error(f"株価データを取得できませんでした。しばらくしてから再読み込みしてください。\n\n{e}")
            st.stop()
    mtime = PRICES_PKL.stat().st_mtime if PRICES_PKL.exists() else 0.0
    return _load_prices(mtime)


_CSS = """
<style>
.block-container{padding-top:3.4rem}
[data-testid="stAppViewContainer"]{
  background: radial-gradient(1200px 600px at 10% -10%, #14264a 0%, #0b1220 55%);
}
[data-testid="stSidebar"]{
  background: linear-gradient(180deg, #0f1c38 0%, #0b1426 100%);
  border-right: 1px solid #1e2f52;
}
h1{
  background: linear-gradient(90deg, #60a5fa, #22d3ee);
  -webkit-background-clip: text; background-clip: text; color: transparent;
  font-weight: 800; letter-spacing: .02em;
}
h2, h3{ color: #bfdbfe; }
[data-testid="stSidebar"] h2{
  font-size: 1.05rem; color: #93c5fd; border-left: 3px solid #3b82f6; padding-left: .5rem;
}
[data-testid="stMetric"]{
  background: linear-gradient(145deg, #13244a, #0f1a30);
  border: 1px solid #1e2f52; border-radius: 12px; padding: .7rem 1rem;
  box-shadow: 0 4px 14px rgba(8, 16, 36, .45);
}
[data-testid="stMetricLabel"]{ color: #93c5fd; }
[data-testid="stMetricValue"]{ font-size: 1.6rem; }
.stButton > button, [data-testid="stFormSubmitButton"] > button{
  border-radius: 10px; border: 1px solid #25407a; background: #112145; color: #dbeafe;
  transition: all .15s ease;
}
.stButton > button:hover, [data-testid="stFormSubmitButton"] > button:hover{
  border-color: #60a5fa; background: #1a3a78; color: #fff; transform: translateY(-1px);
}
.stButton > button[kind="primary"], [data-testid="stFormSubmitButton"] > button[kind="primary"]{
  background: linear-gradient(90deg, #2563eb, #0ea5e9); border: none; color: #fff; font-weight: 600;
}
[data-testid="stDataFrame"], [data-testid="stPlotlyChart"]{
  border: 1px solid #1e2f52; border-radius: 12px; overflow: hidden;
}

/* ---- ページ見出し ---- */
.ph{ margin: 0 0 1.4rem 0; }
.ph-eyebrow{ font-size: .72rem; font-weight: 600; letter-spacing: .34em; color: #60a5fa; margin-bottom: .2rem; }
.ph-title{
  font-size: 2.3rem; font-weight: 800; letter-spacing: .05em; line-height: 1.25;
  background: linear-gradient(90deg, #e6edf7 0%, #93c5fd 45%, #22d3ee 100%);
  -webkit-background-clip: text; background-clip: text; color: transparent;
}
.ph-line{ height: 3px; width: 56px; margin-top: .55rem; border-radius: 2px; background: linear-gradient(90deg, #3b82f6, #22d3ee); }

/* ---- スマホ(幅640px以下) ---- */
@media (max-width: 640px){
  .block-container{ padding: 3.2rem .8rem 2rem .8rem; }
  h1{ font-size: 1.6rem !important; line-height: 1.25; }
  .ph-title{ font-size: 1.65rem; }
  .ph-eyebrow{ font-size: .65rem; }
  h2, h3{ font-size: 1.15rem !important; }
  [data-testid="stMetric"]{ padding: .45rem .7rem; }
  [data-testid="stMetricValue"]{ font-size: 1.25rem !important; }
  [data-testid="stMetricLabel"]{ font-size: .75rem; }
  /* 目印(keep-*)を付けた列の並びは、縦に積まず横に並べる */
  [data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] > [data-testid="stVerticalBlock"] > [data-testid="stElementContainer"] .keep-4),
  [data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] > [data-testid="stVerticalBlock"] > [data-testid="stElementContainer"] .keep-2x){ flex-direction: row !important; flex-wrap: wrap !important; gap: .4rem !important; }
  [data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] > [data-testid="stVerticalBlock"] > [data-testid="stElementContainer"] .keep-4) > [data-testid="stColumn"],
  [data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] > [data-testid="stVerticalBlock"] > [data-testid="stElementContainer"] .keep-4) > [data-testid="column"]{ min-width: 0 !important; flex: 1 1 22% !important; width: auto !important; }
  [data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] > [data-testid="stVerticalBlock"] > [data-testid="stElementContainer"] .keep-2x) > [data-testid="stColumn"],
  [data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] > [data-testid="stVerticalBlock"] > [data-testid="stElementContainer"] .keep-2x) > [data-testid="column"]{ min-width: calc(50% - .4rem) !important; flex: 1 1 calc(50% - .4rem) !important; width: auto !important; }
}
[data-testid="stElementContainer"]:has(.keep-4), [data-testid="stElementContainer"]:has(.keep-2x){ display: none; }
</style>
"""


def page_header(en: str, ja: str) -> None:
    """ページの見出し。上に英字の小見出し、その下にグラデーションの題名、下線を付ける。"""
    st.markdown(
        f'<div class="ph"><div class="ph-eyebrow">{en}</div><div class="ph-title">{ja}</div><div class="ph-line"></div></div>',
        unsafe_allow_html=True,
    )


def row_marker(kind: str) -> None:
    """この列の並びを、スマホでも横並びにする目印。kind は "4"(4等分) または "2x"(2列で折り返し)。最初の列の中で呼ぶ。"""
    st.markdown(f'<span class="keep-{kind}"></span>', unsafe_allow_html=True)


def is_mobile() -> bool:
    """スマホ(iPhone・Android の端末)からのアクセスか。iPad などの大きい画面は含めない。"""
    try:
        ua = st.context.headers.get("User-Agent", "")
    except Exception:
        return False
    return ("iPhone" in ua) or ("Android" in ua and "Mobile" in ua)


def apply_style() -> None:
    st.markdown(_CSS, unsafe_allow_html=True)


def chart_settings():
    """サイドバーにチャート表示設定を描画し、(表示する時間足, 並べ方, 表示本数, SMA設定) を返す。"""
    shown_tfs = [tf for tf in TIMEFRAMES if st.checkbox(tf, value=True, key=f"show_{tf}")]
    layout_mode = st.radio("並べ方", ["縦", "横"], horizontal=True)
    bars = {tf: st.number_input(f"{tf}の表示本数", 20, 1000, DEFAULT_BARS[tf], 10) for tf in TIMEFRAMES}

    styles: list[SmaStyle] = []
    with st.expander("移動平均線の設定", expanded=True):
        st.caption("左から: 表示 / 期間(本数) / 色 / 太さ")
        for i, (period, color) in enumerate(DEFAULT_SMA_LINES):
            a, b, c, d = st.columns([0.5, 1.5, 0.8, 1.7], vertical_alignment="center")
            show = a.checkbox(f"SMA{i + 1}を表示", value=True, key=f"sma_show_{i}", label_visibility="collapsed")
            p = b.number_input(f"期間{i + 1}", 2, 500, period, 1, key=f"sma_period_{i}",
                               label_visibility="collapsed")
            col = c.color_picker(f"色{i + 1}", color, key=f"sma_color_{i}", label_visibility="collapsed")
            w = d.slider(f"太さ{i + 1}", 0.5, 5.0, DEFAULT_WIDTH, 0.5, key=f"sma_w_{i}", label_visibility="collapsed")
            styles.append(SmaStyle(int(p), show, col, w))
    return shown_tfs, layout_mode, bars, styles


_USER_RE = re.compile(r"^[\w\-]{1,20}$")  # 英数字・かな・漢字・_・- のみ(パス操作を防ぐ)
LOCAL_USER = "local"


def start_page() -> str:
    """各ページの先頭で呼ぶ。スタイル適用、合言葉の確認、ユーザー名の決定を行い、ユーザー名を返す。

    環境変数 APP_PASSWORD が未設定なら(手元での利用)、確認なしで LOCAL_USER として動く。
    """
    apply_style()
    password = _secret("APP_PASSWORD")
    if not password:
        return LOCAL_USER

    S = st.session_state
    if not S.get("authed"):
        page_header("ACCESS", "ログイン")
        with st.form("login"):
            typed = st.text_input("合言葉", type="password")
            if st.form_submit_button("入る", type="primary"):
                if hmac.compare_digest(typed.encode(), password.encode()):
                    S.authed = True
                    st.rerun()
                st.error("合言葉が違います。")
        st.stop()

    user = S.get("user") or str(st.query_params.get("u", ""))
    if not _USER_RE.match(user):
        page_header("WELCOME", "ユーザー名")
        st.caption("観察銘柄を人ごとに分けて保存するための名前です(登録は不要です)。毎回同じ名前を入力してください。")
        with st.form("who"):
            typed = st.text_input("ユーザー名", max_chars=20, placeholder="例: taro")
            if st.form_submit_button("決定", type="primary"):
                if _USER_RE.match(typed):
                    S.user = typed
                    st.query_params["u"] = typed  # このURLをブックマークすると次回から入力不要
                    st.rerun()
                st.error("英数字・ひらがな・カタカナ・漢字・「_」「-」の20文字以内で入力してください。")
        st.stop()

    S.user = user
    with st.sidebar:
        st.caption(f"ユーザー: {user}")
        if st.button("ユーザーを切り替え", key="switch_user"):
            del S["user"]
            st.query_params.clear()
            st.rerun()
    return user


def user_watchlist(user: str) -> Watchlist:
    """ユーザーの観察銘柄。同一セッション内では同じオブジェクトを使い回す(保存のたびに GitHub を読み直さない)。

    保存先は、GITHUB_TOKEN と GITHUB_DATA_REPO があれば GitHub、無ければローカルのファイル。
    """
    S = st.session_state
    if S.get("_wl_user") != user:
        token, repo = _secret("GITHUB_TOKEN"), _secret("GITHUB_DATA_REPO")
        if token and repo:
            store = GitHubStore(repo, token, f"users/{user}/watchlist.json")
        elif user == LOCAL_USER:
            store = FileStore()
        else:
            store = FileStore(DATA_DIR / "users" / user / "watchlist.json")
        S["_wl"], S["_wl_user"] = Watchlist(store), user
    return S["_wl"]
