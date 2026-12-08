"""Client for Open eClass (tested on eclass.uniwa.gr, v4.4.2).

Uses the mobile-app endpoints (/modules/mobile/*) to log in and list courses,
then reuses the session cookie to read the normal HTML pages.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import unquote, urljoin

import httpx
from bs4 import BeautifulSoup


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def _html_to_text(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    for br in soup.find_all("br"):
        br.replace_with("\n")
    lines = [_clean(p.get_text(" ")) for p in soup.find_all(["p", "li", "div"]) if not p.find(["p", "li", "div"])]
    text = "\n".join(l for l in lines if l)
    return text or _clean(soup.get_text(" "))


class EclassError(Exception):
    pass


class EclassClient:
    def __init__(self, base_url: str, username: str, password: str):
        self.base = base_url.rstrip("/")
        self.username = username
        self.password = password
        self.token: str | None = None
        self.http = httpx.Client(follow_redirects=True, timeout=60)

    # ---------- session ----------
    def login(self) -> None:
        r = self.http.post(
            f"{self.base}/modules/mobile/mlogin.php",
            data={"uname": self.username, "pass": self.password},
        )
        token = r.text.strip()
        if r.status_code != 200 or not token or token == "FAILED":
            raise EclassError("eClass login failed: check ECLASS_USERNAME / ECLASS_PASSWORD")
        self.token = token
        self.http.cookies.set("PHPSESSID", token)

    def _ensure(self) -> None:
        if not self.token:
            self.login()

    def _post_mobile(self, endpoint: str, **data) -> ET.Element:
        self._ensure()
        for attempt in range(2):
            r = self.http.post(f"{self.base}/modules/mobile/{endpoint}", data={"token": self.token, **data})
            if r.content.strip() != b"FAILED":
                return ET.fromstring(r.content)
            self.login()
        raise EclassError(f"{endpoint} failed")

    def _request(self, method: str, path: str, **kw) -> httpx.Response:
        self._ensure()
        url = urljoin(self.base + "/", path.lstrip("/"))
        for attempt in range(2):
            r = self.http.request(method, url, **kw)
            if "login_form.php" not in str(r.url):
                r.raise_for_status()
                return r
            self.login()
        raise EclassError(f"Not authorized for {path}")

    def _soup(self, path: str) -> BeautifulSoup:
        return BeautifulSoup(self._request("GET", path).text, "html.parser")

    # ---------- courses ----------
    def list_courses(self) -> list[dict]:
        root = self._post_mobile("mcourses.php")
        out = []
        for group in root.iter("coursegroup"):
            for c in group.iter("course"):
                out.append({
                    "code": c.get("code"),
                    "title": c.get("title"),
                    "teacher": c.get("teacher"),
                    "group": group.get("name"),
                    "description": _clean(c.get("description", ""))[:500],
                })
        return out

    def course_tools(self, course: str) -> list[dict]:
        root = self._post_mobile("mtools.php", course=course)
        tools = []
        for t in root.iter("tool"):
            redirect = unquote(t.get("redirect", ""))
            m = re.search(r"/modules/([^/]+)/", redirect)
            tools.append({
                "name": t.get("name"),
                "module": m.group(1) if m else None,
                "url": redirect.replace("&view=mobile", ""),
                "active": t.get("active") == "1",
            })
        return tools

    # ---------- announcements ----------
    def announcements(self, course: str, limit: int = 20) -> list[dict]:
        r = self._request(
            "POST", f"/modules/announcements/?course={course}",
            data={"draw": 1, "start": 0, "length": limit},
            headers={"X-Requested-With": "XMLHttpRequest"},
        )
        data = r.json()
        out = []
        for row in data.get("aaData", []):
            cell = BeautifulSoup(row[0], "html.parser")
            a = cell.select_one(".table_td_header a")
            body = cell.select_one(".table_td_body")
            href = a.get("href", "") if a else ""
            m = re.search(r"an_id=(\d+)", href)
            out.append({
                "id": m.group(1) if m else None,
                "title": _clean(a.get_text()) if a else None,
                "date": _clean(BeautifulSoup(row[1], "html.parser").get_text()) if len(row) > 1 else None,
                "body": _html_to_text(body.decode_contents()) if body else "",
            })
        return out

    # ---------- documents ----------
    def documents(self, course: str, folder: str = "/") -> list[dict]:
        soup = self._soup(f"/modules/document/index.php?course={course}&openDir={folder}")
        out = []
        for tr in soup.select("#document_table tr.visible, #document_table tr.invisible"):
            tds = tr.find_all("td")
            link = tr.select_one("td.fileURL-th a[href]")
            cb = tr.select_one("input[type=checkbox]")
            if not link or len(tds) < 4:
                continue
            href = link["href"]
            is_dir = bool(cb and cb.get("isdir")) or "openDir=" in href
            item = {
                "name": _clean(tds[1].get_text(" ")),
                "type": "folder" if is_dir else "file",
                "size": _clean(tds[2].get_text()) or None,
                "date": _clean(tds[3].get_text()),
            }
            if is_dir:
                m = re.search(r"openDir=([^&]+)", href)
                item["folder"] = unquote(m.group(1)) if m else None
            else:
                item["url"] = urljoin(self.base, href)
            out.append(item)
        return out

    def download(self, url: str, dest_dir: Path) -> Path:
        if not url.startswith(self.base):
            raise EclassError("Only eClass URLs can be downloaded")
        r = self._request("GET", url[len(self.base):])
        name = None
        cd = r.headers.get("content-disposition", "")
        m = re.search(r"filename\*?=(?:UTF-8'')?\"?([^\";]+)", cd)
        if m:
            name = unquote(m.group(1))
        name = name or unquote(url.rstrip("/").split("/")[-1].split("?")[0]) or "download"
        name = re.sub(r'[<>:"/\\|?*]', "_", name)
        dest_dir.mkdir(parents=True, exist_ok=True)
        path = dest_dir / name
        path.write_bytes(r.content)
        return path

    # ---------- assignments ----------
    def assignments(self, course: str) -> list[dict]:
        soup = self._soup(f"/modules/work/index.php?course={course}")
        table = soup.select_one("table[id^=assignment_table]")
        if not table:
            return []
        out = []
        for tr in table.find_all("tr"):
            tds = tr.find_all("td")
            if len(tds) < 4:
                continue
            a = tds[0].find("a")
            href = a.get("href", "") if a else ""
            m = re.search(r"[?&]id=(\d+)", href)
            icon = tds[2].find("i")
            out.append({
                "id": m.group(1) if m else None,
                "title": _clean(a.get_text()) if a else _clean(tds[0].get_text()),
                "type": _clean(tds[0].find("small").get_text()) if tds[0].find("small") else None,
                "deadline": _clean(tds[1].get_text()),
                "submitted": _clean(icon.get("title") or icon.get("aria-label") or "") if icon else _clean(tds[2].get_text()),
                "grade": _clean(tds[3].get_text()) or None,
            })
        return out

    def assignment_details(self, course: str, assignment_id: str) -> dict:
        soup = self._soup(f"/modules/work/index.php?course={course}&id={assignment_id}")
        main = soup.find(id="main-content") or soup.body
        for junk in main.select("script, style, form, .modal"):
            junk.decompose()
        files = [
            {"name": _clean(a.get_text()), "url": urljoin(self.base, a["href"])}
            for a in main.select("a[href*='get='], a[href*='download'], a[href*='file.php']")
        ]
        text = "\n".join(l for l in (_clean(x) for x in main.get_text("\n").split("\n")) if l)
        return {"id": assignment_id, "text": text[:8000], "files": files}
