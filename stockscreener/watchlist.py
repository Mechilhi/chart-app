"""観察銘柄の保存。フォルダごとに銘柄コードを JSON で保持する。"""
from __future__ import annotations

import base64
import json
from datetime import date
from pathlib import Path
from urllib.parse import quote

import requests

from .universe import DATA_DIR

WATCHLIST_JSON = DATA_DIR / "watchlist.json"
DEFAULT_FOLDER = "未分類"


class FileStore:
    """ローカルの JSON ファイルに保存する。"""

    def __init__(self, path: Path = WATCHLIST_JSON):
        self.path = path

    def read(self) -> dict | None:
        if not self.path.exists():
            return None
        return json.loads(self.path.read_text(encoding="utf-8"))

    def write(self, data: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(self.path)


class GitHubStore:
    """GitHub の非公開リポジトリ内の JSON ファイルに保存する(Contents API)。"""

    API = "https://api.github.com"

    def __init__(self, repo: str, token: str, path: str):
        self.repo, self.path = repo, path
        self.headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        self.sha: str | None = None

    def _url(self) -> str:
        return f"{self.API}/repos/{self.repo}/contents/{quote(self.path)}"

    def read(self) -> dict | None:
        res = requests.get(self._url(), headers=self.headers, timeout=20)
        if res.status_code == 404:
            self.sha = None
            return None
        res.raise_for_status()
        body = res.json()
        self.sha = body["sha"]
        return json.loads(base64.b64decode(body["content"]).decode("utf-8"))

    def write(self, data: dict) -> None:
        payload = {
            "message": f"update {self.path}",
            "content": base64.b64encode(json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8")).decode(),
        }
        if self.sha:
            payload["sha"] = self.sha
        res = requests.put(self._url(), headers=self.headers, json=payload, timeout=20)
        if res.status_code in (409, 422):  # 別端末が先に更新した。最新の sha を取り直して1回だけ再試行
            self.read()
            if self.sha:
                payload["sha"] = self.sha
            res = requests.put(self._url(), headers=self.headers, json=payload, timeout=20)
        res.raise_for_status()
        self.sha = res.json()["content"]["sha"]


class Watchlist:
    def __init__(self, store: FileStore | GitHubStore | None = None):
        self.store = store or FileStore()
        self.folders: dict[str, list[dict]] = {}
        self.reload()

    def reload(self) -> None:
        """保存先から最新の内容を読み直す。更新の直前に呼び、他の端末の変更を上書きしないようにする。"""
        data = self.store.read() or {}
        self.folders = data.get("folders") or {}
        self.folders.setdefault(DEFAULT_FOLDER, [])

    def save(self) -> None:
        self.store.write({"folders": self.folders})

    def codes(self, folder: str) -> list[str]:
        return [i["code"] for i in self.folders.get(folder, [])]

    def create_folder(self, name: str) -> bool:
        self.reload()
        name = name.strip()
        if not name or name in self.folders:
            return False
        self.folders[name] = []
        self.save()
        return True

    def delete_folder(self, name: str) -> bool:
        """DEFAULT_FOLDER は削除できない。中の銘柄は未分類へ移す。"""
        self.reload()
        if name == DEFAULT_FOLDER or name not in self.folders:
            return False
        existing = set(self.codes(DEFAULT_FOLDER))
        for item in self.folders.pop(name):
            if item["code"] not in existing:
                self.folders[DEFAULT_FOLDER].append(item)
        self.save()
        return True

    def add(self, folder: str, items: list[tuple[str, str]], note: str = "") -> int:
        """(code, name) を追加し、新規に追加した件数を返す。"""
        self.reload()
        self.folders.setdefault(folder, [])
        have = set(self.codes(folder))
        n = 0
        for code, name in items:
            if code in have:
                continue
            self.folders[folder].append(
                {"code": code, "name": name, "added": date.today().isoformat(), "note": note}
            )
            have.add(code)
            n += 1
        self.save()
        return n

    def remove(self, folder: str, code: str) -> None:
        self.reload()
        self.folders[folder] = [i for i in self.folders.get(folder, []) if i["code"] != code]
        self.save()

    def move(self, src: str, dst: str, code: str) -> None:
        self.reload()
        item = next((i for i in self.folders[src] if i["code"] == code), None)
        if item is None or src == dst:
            return
        self.remove(src, code)
        if code not in self.codes(dst):
            self.folders[dst].append(item)
        self.save()
