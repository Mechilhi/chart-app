"""対象銘柄(日経225 + JPX日経400)の取得とキャッシュ。"""
from __future__ import annotations

import io
import os
import re
import unicodedata
from pathlib import Path

import pandas as pd
import requests
from pypdf import PdfReader

DATA_DIR = Path(os.environ.get("DATA_DIR") or Path(__file__).resolve().parent.parent / "data")
UNIVERSE_CSV = DATA_DIR / "universe.csv"
BUNDLED_CSV = Path(__file__).resolve().parent / "universe_default.csv"

N225_URL = "https://indexes.nikkei.co.jp/nkave/archives/file/nikkei_stock_average_weight_jp.csv"
JPX400_URL = "https://www.jpx.co.jp/markets/indices/line-up/files/mei2_1_jpx400.pdf"

_JPX400_ROW = re.compile(r"(\d{3}[0-9A-Z])\s+[PSG]\s+(.+?)(?=\s+\d{3}[0-9A-Z]\s+[PSG]\s+|$)")


def _norm(text: str) -> str:
    return unicodedata.normalize("NFKC", text).strip()


def _fetch(url: str) -> bytes:
    res = requests.get(url, timeout=30, headers={"User-Agent": "Mozilla/5.0"})
    res.raise_for_status()
    return res.content


def fetch_n225() -> pd.DataFrame:
    df = pd.read_csv(io.BytesIO(_fetch(N225_URL)), encoding="cp932", dtype=str)
    df = df.dropna(subset=["コード", "社名"])
    return pd.DataFrame({"code": df["コード"].map(_norm), "name": df["社名"].map(_norm)})


def fetch_jpx400() -> pd.DataFrame:
    reader = PdfReader(io.BytesIO(_fetch(JPX400_URL)))
    rows: list[tuple[str, str]] = []
    for page in reader.pages:
        for line in (page.extract_text() or "").splitlines():
            for code, name in _JPX400_ROW.findall(line):
                rows.append((code, _norm(name)))
    return pd.DataFrame(rows, columns=["code", "name"]).drop_duplicates("code")


def build_universe() -> pd.DataFrame:
    n225, jpx = fetch_n225(), fetch_jpx400()
    if len(n225) < 200 or len(jpx) < 350:
        raise RuntimeError(f"構成銘柄の取得結果が不完全です (日経225={len(n225)}, JPX400={len(jpx)})")
    merged = pd.merge(n225, jpx, on="code", how="outer", suffixes=("_n", "_j"), indicator=False)
    merged["name"] = merged["name_n"].fillna(merged["name_j"])
    merged["n225"] = merged["name_n"].notna()
    merged["jpx400"] = merged["name_j"].notna()
    out = merged[["code", "name", "n225", "jpx400"]].sort_values("code").reset_index(drop=True)
    out["ticker"] = out["code"] + ".T"
    return out


def load_universe(refresh: bool = False) -> pd.DataFrame:
    """構成銘柄を返す。取得に失敗した場合は、同梱の一覧(universe_default.csv)を使う。"""
    if UNIVERSE_CSV.exists() and not refresh:
        return pd.read_csv(UNIVERSE_CSV, dtype={"code": str})
    try:
        df = build_universe()
    except Exception:
        if refresh:
            raise
        return pd.read_csv(BUNDLED_CSV, dtype={"code": str})
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    df.to_csv(UNIVERSE_CSV, index=False)
    return df
