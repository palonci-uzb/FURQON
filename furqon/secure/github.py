"""Zaxirani GitHub'dagi MAXFIY (private) repoga saqlash va qaytarib olish. Ochiq repoga hech qachon yozmaydi."""
from __future__ import annotations

import base64
import os

import requests

API = "https://api.github.com"


class GithubError(RuntimeError):
    pass


class GithubStore:
    def __init__(self, token: str, repo: str, path: str = "backups/furqon_latest.db.gz",
                 session: requests.Session | None = None, base: str = API):
        self.token, self.repo, self.path, self.base = token, repo, path, base.rstrip("/")
        self._s = session or requests.Session()

    @classmethod
    def from_env(cls, env=None, session=None) -> "GithubStore | None":
        env = os.environ if env is None else env
        tok, repo = (env.get("GITHUB_BACKUP_TOKEN") or "").strip(), (env.get("GITHUB_BACKUP_REPO") or "").strip()
        if not tok or repo.count("/") != 1:
            return None
        return cls(tok, repo, session=session)

    def _h(self, accept="application/vnd.github+json") -> dict:
        return {"Authorization": f"Bearer {self.token}", "Accept": accept, "X-GitHub-Api-Version": "2022-11-28"}

    def _req(self, method, url, **kw):
        try:
            return self._s.request(method, url, headers=kw.pop("headers", self._h()), timeout=40, **kw)
        except requests.RequestException as e:
            raise GithubError(f"tarmoq xatosi ({type(e).__name__})") from None

    def ensure_private(self) -> None:
        r = self._req("GET", f"{self.base}/repos/{self.repo}")
        if r.status_code != 200:
            raise GithubError(f"repo ochilmadi (HTTP {r.status_code}): token/nom to'g'rimi?")
        if not r.json().get("private"):
            raise GithubError("repo OCHIQ (public). Zaxira shaxsiy ma'lumot, faqat maxfiy repoga yoziladi.")

    def put(self, data: bytes, message: str) -> None:
        self.ensure_private()
        url = f"{self.base}/repos/{self.repo}/contents/{self.path}"
        r = self._req("GET", url)
        sha = r.json().get("sha") if r.status_code == 200 else None
        if r.status_code not in (200, 404):
            raise GithubError(f"fayl holati olinmadi (HTTP {r.status_code})")
        body = {"message": message, "content": base64.b64encode(data).decode()}
        if sha:
            body["sha"] = sha
        r = self._req("PUT", url, json=body)
        if r.status_code not in (200, 201):
            raise GithubError(f"yozilmadi (HTTP {r.status_code})")

    def get(self) -> bytes | None:
        """Eng so'nggi zaxira baytlari, yo'q bo'lsa None."""
        url = f"{self.base}/repos/{self.repo}/contents/{self.path}"
        r = self._req("GET", url, headers=self._h("application/vnd.github.raw"))
        if r.status_code == 404:
            return None
        if r.status_code != 200:
            raise GithubError(f"o'qilmadi (HTTP {r.status_code})")
        return r.content
