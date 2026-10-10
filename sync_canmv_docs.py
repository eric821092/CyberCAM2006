#!/usr/bin/env python3
"""Build an offline Traditional-Chinese mirror of Kendryte's CanMV K230 docs."""

from __future__ import annotations

import hashlib
import html
import json
import os
import time
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlparse, urldefrag

import requests
from opencc import OpenCC
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry


ROOT = "https://www.kendryte.com/k230_canmv/zh/main/"
START = urljoin(ROOT, "quick_start.html")
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/130 Safari/537.36"


def is_page(url: str) -> bool:
    clean, _ = urldefrag(url)
    return clean.startswith(ROOT) and clean.endswith(".html") and "/_sources/" not in clean


def local_page(url: str) -> Path:
    clean, _ = urldefrag(url)
    relative = Path(urlparse(clean).path.removeprefix(urlparse(ROOT).path))
    # The offline reader owns /index.html. Preserve the upstream landing page
    # under an unambiguous name instead of overwriting it at the end of a sync.
    return Path("overview.html") if relative == Path("index.html") else relative


def local_asset(url: str) -> Path:
    suffix = Path(urlparse(url).path).suffix.lower()
    if not suffix or len(suffix) > 8:
        suffix = ".bin"
    return Path("assets") / f"{hashlib.sha256(url.encode()).hexdigest()[:16]}{suffix}"


def rel(current: Path, target: Path) -> str:
    return Path(os.path.relpath(target, current.parent)).as_posix()


class PageLinks(HTMLParser):
    def __init__(self, page_url: str) -> None:
        super().__init__()
        self.page_url = page_url
        self.links: set[str] = set()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag != "a":
            return
        href = dict(attrs).get("href")
        if href:
            absolute, _ = urldefrag(urljoin(self.page_url, href))
            if is_page(absolute):
                self.links.add(absolute)


@dataclass
class ArticleExtractor(HTMLParser):
    converter: OpenCC
    page_url: str
    page_file: Path
    assets: set[str]

    def __post_init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self.depth: int | None = None
        self.code_depth = 0
        self.parts: list[str] = []
        self.title = ""
        self._in_h1 = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        classes = values.get("class", "") or ""
        if self.depth is None:
            if tag == "article" and "bd-article" in classes:
                self.depth = 1
            return
        if tag not in VOID:
            self.depth += 1
        if tag in {"pre", "code"}:
            self.code_depth += 1
        if tag == "h1":
            self._in_h1 = True
        output: list[tuple[str, str | None]] = []
        for key, value in attrs:
            if key.startswith("on"):
                continue
            if value is not None and key in {"href", "src"}:
                value = self.rewrite(key, value)
            output.append((key, value))
        encoded = "".join(f" {key}" if value is None else f' {key}="{html.escape(value, quote=True)}"' for key, value in output)
        self.parts.append(f"<{tag}{encoded}>")

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        if self.depth is not None and tag not in VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag: str) -> None:
        if self.depth is None or tag in VOID:
            return
        if tag == "h1":
            self._in_h1 = False
        if tag in {"pre", "code"} and self.code_depth:
            self.code_depth -= 1
        self.depth -= 1
        if self.depth == 0:
            self.depth = None
            return
        self.parts.append(f"</{tag}>")

    def handle_data(self, data: str) -> None:
        if self.depth is None:
            return
        text = data if self.code_depth else self.converter.convert(data)
        self.parts.append(text)
        if self._in_h1:
            self.title += self.converter.convert(data)

    def handle_entityref(self, name: str) -> None:
        if self.depth is not None:
            self.parts.append(f"&{name};")

    def handle_charref(self, name: str) -> None:
        if self.depth is not None:
            self.parts.append(f"&#{name};")

    def rewrite(self, attr: str, value: str) -> str:
        if value.startswith(("#", "data:", "mailto:", "tel:")):
            return value
        absolute = urljoin(self.page_url, value)
        clean, fragment = urldefrag(absolute)
        suffix = f"#{fragment}" if fragment else ""
        if attr == "href" and is_page(clean):
            return rel(self.page_file, local_page(clean)) + suffix
        if attr == "src" and urlparse(absolute).scheme in {"http", "https"}:
            self.assets.add(absolute)
            return rel(self.page_file, local_asset(absolute))
        return absolute if value.startswith("/") else value


def page_shell(article: str, source: str) -> str:
    return f"""<!doctype html><html lang=\"zh-Hant\"><head><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width, initial-scale=1\"><title>CanMV K230 離線文件</title><style>
body {{ font-family:system-ui,-apple-system,\"Microsoft JhengHei\",sans-serif; line-height:1.7; max-width:1100px; margin:0 auto; padding:2rem; color:#1f2937; }} header {{ border-bottom:1px solid #d1d5db; margin-bottom:2rem; padding-bottom:1rem; }} .source {{ color:#4b5563; font-size:.9rem; }} img {{ display:block; max-width:100%; height:auto; object-fit:contain; margin:.75rem 0; }} svg {{ display:inline-block; width:1em; height:1em; vertical-align:-.125em; }} pre {{ overflow:auto; background:#111827; color:#e5e7eb; padding:1rem; border-radius:.4rem; }} table {{ display:block; overflow:auto; border-collapse:collapse; }} th,td {{ border:1px solid #d1d5db; padding:.4rem .6rem; }} a {{ color:#075985; }}
</style></head><body><header><strong>CanMV K230 離線繁體中文文件</strong><div class=\"source\">原始來源：<a href=\"{html.escape(source, quote=True)}\">{html.escape(source)}</a></div></header><main>{article}</main></body></html>\n"""


def index_shell(items: list[tuple[str, str]]) -> str:
    nav = "\n".join(f'<li><a href="{html.escape(path, quote=True)}">{html.escape(title)}</a></li>' for path, title in items)
    return f"""<!doctype html><html lang=\"zh-Hant\"><head><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width, initial-scale=1\"><title>CanMV K230 離線文件</title><style>
* {{ box-sizing:border-box; }} html,body {{ margin:0; height:100%; font-family:system-ui,-apple-system,\"Microsoft JhengHei\",sans-serif; }} #nav {{ position:fixed; inset:0 auto 0 0; width:15%; overflow:auto; padding:.8rem; background:#f8fafc; border-right:1px solid #d1d5db; }} #nav h1 {{ margin:0 0 .75rem; font-size:1.05rem; }} #nav ul {{ margin:0; padding-left:1rem; }} #nav li {{ font-size:.82rem; line-height:1.4; margin:.3rem 0; }} #nav a {{ color:#075985; text-decoration:none; }} #nav a:hover {{ text-decoration:underline; }} #reader {{ position:fixed; inset:0 0 0 15%; width:85%; height:100vh; border:0; }} @media(max-width:800px) {{ #nav {{ width:32%; }} #reader {{ inset-left:32%; width:68%; }} }}
</style></head><body><aside id=\"nav\"><h1>CanMV K230</h1><ul>{nav}</ul></aside><iframe id=\"reader\" name=\"content-frame\" title=\"CanMV K230 文件內容\" src=\"quick_start.html\"></iframe><script>for(const a of document.querySelectorAll('#nav a'))a.target='content-frame';</script></body></html>\n"""


def main() -> int:
    out = Path("canMV").resolve(); out.mkdir(exist_ok=True)
    session = requests.Session(); session.headers["User-Agent"] = UA
    session.mount("https://", HTTPAdapter(max_retries=Retry(total=4, connect=4, read=4, backoff_factor=1, status_forcelist=(429, 500, 502, 503, 504))))
    converter = OpenCC("s2twp")
    queue = [START]; seen: set[str] = set(); records: list[dict[str, str]] = []; assets: set[str] = set(); errors: list[str] = []
    while queue:
        url = queue.pop(0)
        if url in seen: continue
        seen.add(url); print(f"[{len(seen)}] {url}", flush=True)
        try:
            response = session.get(url, timeout=60); response.raise_for_status()
            source = response.content.decode("utf-8", errors="replace")
            links = PageLinks(url); links.feed(source)
            queue.extend(sorted(links.links - seen - set(queue)))
            target = local_page(url)
            article = ArticleExtractor(converter, url, target, set()); article.feed(source)
            if not article.parts: raise RuntimeError("找不到 article.bd-article")
            destination = out / target; destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_text(page_shell("".join(article.parts), url), encoding="utf-8")
            assets.update(article.assets)
            records.append({"source": url, "file": target.as_posix(), "title": article.title.strip() or target.stem})
        except Exception as exc: errors.append(f"{url}\t{exc}")
        time.sleep(.06)
    asset_errors: list[str] = []
    for num, url in enumerate(sorted(assets), 1):
        target = out / local_asset(url)
        if target.exists() and target.stat().st_size: continue
        try:
            response = session.get(url, timeout=60); response.raise_for_status(); target.parent.mkdir(parents=True, exist_ok=True); target.write_bytes(response.content)
        except Exception as exc: asset_errors.append(f"{url}\t{exc}")
        time.sleep(.06)
    ordered = [(record["file"], record["title"]) for record in records]
    (out / "index.html").write_text(index_shell(ordered), encoding="utf-8")
    (out / "manifest.json").write_text(json.dumps({"source_root": ROOT, "pages": records, "assets": len(assets), "generated_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out / "errors.tsv").write_text("\n".join(errors + asset_errors) + ("\n" if errors or asset_errors else ""), encoding="utf-8")
    print(json.dumps({"pages": len(records), "assets": len(assets), "errors": len(errors) + len(asset_errors)}, ensure_ascii=False))
    return 1 if errors else 0


if __name__ == "__main__": main()
