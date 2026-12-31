"""株式スクリーナー(日経225 + JPX日経400)。起動: streamlit run app.py

各ページは pages/ にある。ここではサイドバーに出すページ名と順序だけを決める。
"""
import streamlit as st

pages = [
    st.Page("pages/0_株式スクリーナー.py", title="株式スクリーナー", default=True),
    st.Page("pages/1_デモ取引.py", title="デモ取引", url_path="demo"),
    st.Page("pages/2_観察銘柄.py", title="観察銘柄", url_path="watchlist"),
]
st.navigation(pages).run()
