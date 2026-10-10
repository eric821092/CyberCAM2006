#!/usr/bin/env python3
"""Create a local Traditional-Chinese mirror of the 01Studio CanMV K230 docs.

Only URLs listed below the official /docs/canmv_k230 sitemap prefix are fetched.
The generated HTML keeps source attribution and makes page/image links work offline.
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import sys
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path
from typing import Iterable
from urllib.parse import urljoin, urlparse

import requests
from opencc import OpenCC
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry


BASE = "https://wiki.01studio.cc"
PREFIX = f"{BASE}/docs/canmv_k230"
SITEMAP = f"{BASE}/sitemap.xml"
SITEMAP_NS = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/130 Safari/537.36"
VOID_ELEMENTS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}


def page_path(url: str) -> Path:
    path = urlparse(url).path.removeprefix("/docs/canmv_k230").strip("/")
    return Path("index.html") if not path else Path(path) / "index.html"


def is_k230_page(url: str) -> bool:
    clean = url.rstrip("/")
    return clean == PREFIX or clean.startswith(PREFIX + "/")


def urls_from_sitemap(session: requests.Session) -> list[str]:
    response = session.get(SITEMAP, timeout=45)
    response.raise_for_status()
    root = ET.fromstring(response.content)
    urls = [node.text.strip() for node in root.findall("sm:url/sm:loc", SITEMAP_NS) if node.text]
    return sorted({url.rstrip("/") for url in urls if is_k230_page(url)})


def asset_path(url: str) -> Path:
    parsed = urlparse(url)
    suffix = Path(parsed.path).suffix.lower()
    if not suffix or len(suffix) > 8:
        suffix = ".bin"
    digest = hashlib.sha256(url.encode("utf-8")).hexdigest()[:16]
    return Path("assets") / f"{digest}{suffix}"


def relative_link(current: Path, target: Path) -> str:
    return Path(__import__("os").path.relpath(target, current.parent)).as_posix()


@dataclass
class ArticleExtractor(HTMLParser):
    """Extract Docusaurus's rendered markdown while preserving usable HTML."""

    converter: OpenCC
    page_url: str
    local_path: Path
    asset_urls: set[str]

    def __post_init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self._capture_depth: int | None = None
        self._code_depth = 0
        self.parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attrs_dict = dict(attrs)
        classes = attrs_dict.get("class", "") or ""
        if self._capture_depth is None:
            if tag == "div" and "theme-doc-markdown" in classes and "markdown" in classes:
                self._capture_depth = 1
            return

        # HTML void elements never have an end tag. Counting them here would
        # prevent extraction from stopping at the markdown container's closing div.
        if tag not in VOID_ELEMENTS:
            self._capture_depth += 1
        if tag in {"script", "style"}:
            return
        if tag in {"pre", "code"}:
            self._code_depth += 1

        rewritten: list[tuple[str, str | None]] = []
        for key, value in attrs:
            if value is None:
                rewritten.append((key, value))
                continue
            if key in {"href", "src"}:
                value = self._rewrite_url(key, value)
            if key == "class":
                value = " ".join(c for c in value.split() if not c.startswith(("anchor", "hash-link")))
            if key.startswith("on"):
                continue
            rewritten.append((key, value))
        attr_text = "".join(
            f" {key}" if value is None else f' {key}="{html.escape(value, quote=True)}"'
            for key, value in rewritten
        )
        self.parts.append(f"<{tag}{attr_text}>")

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        if self._capture_depth is not None and tag not in VOID_ELEMENTS:
            self.handle_endtag(tag)

    def handle_endtag(self, tag: str) -> None:
        if self._capture_depth is None or tag in VOID_ELEMENTS:
            return
        if tag in {"pre", "code"} and self._code_depth:
            self._code_depth -= 1
        self._capture_depth -= 1
        if self._capture_depth == 0:
            self._capture_depth = None
            return
        if tag not in {"script", "style"}:
            self.parts.append(f"</{tag}>")

    def handle_data(self, data: str) -> None:
        if self._capture_depth is not None:
            self.parts.append(data if self._code_depth else self.converter.convert(data))

    def handle_entityref(self, name: str) -> None:
        if self._capture_depth is not None:
            self.parts.append(f"&{name};")

    def handle_charref(self, name: str) -> None:
        if self._capture_depth is not None:
            self.parts.append(f"&#{name};")

    def _rewrite_url(self, attribute: str, value: str) -> str:
        if value.startswith(("#", "mailto:", "tel:", "data:")):
            return value
        absolute = urljoin(self.page_url, value)
        if attribute == "href" and is_k230_page(absolute):
            return relative_link(self.local_path, page_path(absolute))
        if attribute == "src":
            parsed = urlparse(absolute)
            if parsed.scheme in {"http", "https"}:
                self.asset_urls.add(absolute)
                return relative_link(self.local_path, asset_path(absolute))
        return absolute if value.startswith("/") else value


def download_assets(session: requests.Session, output: Path, asset_urls: Iterable[str]) -> tuple[int, list[str]]:
    downloaded = 0
    errors: list[str] = []
    for url in sorted(asset_urls):
        dest = output / asset_path(url)
        if dest.exists() and dest.stat().st_size:
            continue
        try:
            response = session.get(url, timeout=60)
            response.raise_for_status()
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(response.content)
            downloaded += 1
        except requests.RequestException as exc:
            errors.append(f"{url}\t{exc}")
        time.sleep(0.08)
    return downloaded, errors


def document_shell(article: str, source_url: str) -> str:
    return f"""<!doctype html>
<html lang=\"zh-Hant\">
<head>
  <meta charset=\"utf-8\">
  <meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">
  <title>CanMV K230 離線文件</title>
  <style>
    body {{ font-family: system-ui, -apple-system, \"Microsoft JhengHei\", sans-serif; line-height: 1.7; max-width: 1050px; margin: 0 auto; padding: 2rem; color: #1f2937; }}
    header {{ border-bottom: 1px solid #d1d5db; margin-bottom: 2rem; padding-bottom: 1rem; }}
    pre {{ overflow-x: auto; background: #111827; color: #e5e7eb; padding: 1rem; border-radius: .4rem; }}
    code {{ font-family: Consolas, monospace; }} main img {{ display: block; max-width: 100%; height: auto; object-fit: contain; margin: .75rem 0; }}
    main svg {{ display: inline-block; width: 1em; height: 1em; vertical-align: -.125em; }}
    table {{ border-collapse: collapse; display: block; overflow-x: auto; }} th, td {{ border: 1px solid #d1d5db; padding: .45rem .65rem; }}
    a {{ color: #0369a1; }} .source {{ font-size: .9rem; color: #4b5563; }}
  </style>
</head>
<body>
  <header><strong>CanMV K230 離線繁體中文文件</strong><div class=\"source\">原始來源：<a href=\"{html.escape(source_url, quote=True)}\">{html.escape(source_url)}</a></div></header>
  <main>{article}</main>
</body>
</html>
"""


def directory_shell(navigation: str, source_url: str) -> str:
    """Render the root page as a fixed navigation panel plus an offline reader."""
    return f"""<!doctype html>
<html lang=\"zh-Hant\">
<head>
  <meta charset=\"utf-8\">
  <meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">
  <title>CanMV K230 離線繁體中文文件</title>
  <style>
    * {{ box-sizing: border-box; }}
    html, body {{ height: 100%; margin: 0; }}
    body {{ font-family: system-ui, -apple-system, \"Microsoft JhengHei\", sans-serif; color: #1f2937; }}
    #navigation {{ position: fixed; inset: 0 auto 0 0; width: 15%; overflow-y: auto; overflow-x: hidden; padding: .8rem; border-right: 1px solid #d1d5db; background: #f8fafc; line-height: 1.45; }}
    #navigation h1 {{ font-size: 1.05rem; margin: 0 0 .8rem; }}
    #navigation h3 {{ font-size: .9rem; margin: 1rem 0 .25rem; }}
    #navigation ul {{ padding-left: 1rem; margin: .2rem 0; }}
    #navigation li {{ margin: .22rem 0; font-size: .82rem; }}
    #navigation a {{ color: #075985; text-decoration: none; }}
    #navigation a:hover, #navigation a:focus {{ text-decoration: underline; }}
    #navigation img {{ display: none; }}
    #reader {{ position: fixed; inset: 0 0 0 15%; width: 85%; height: 100vh; border: 0; background: white; }}
    @media (max-width: 800px) {{ #navigation {{ width: 32%; }} #reader {{ inset-left: 32%; width: 68%; }} }}
  </style>
</head>
<body>
  <aside id=\"navigation\" aria-label=\"CanMV K230 文件目錄\">{navigation}</aside>
  <iframe id=\"reader\" name=\"content-frame\" title=\"CanMV K230 文件內容\" src=\"intro/canmv_k230/index.html\"></iframe>
  <script>
    for (const link of document.querySelectorAll('#navigation a[href]')) {{
      const href = link.getAttribute('href');
      if (href && href.includes('index.html')) {{
        link.target = 'content-frame';
      }} else if (href && !href.startsWith('#')) {{
        link.target = '_blank';
        link.rel = 'noopener noreferrer';
      }}
    }}
  </script>
</body>
</html>
"""


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default="doc", help="local documentation directory")
    args = parser.parse_args()
    output = Path(args.output).resolve()
    output.mkdir(parents=True, exist_ok=True)

    session = requests.Session()
    session.headers["User-Agent"] = USER_AGENT
    retry = Retry(total=4, connect=4, read=4, backoff_factor=1.0, status_forcelist=(429, 500, 502, 503, 504))
    session.mount("https://", HTTPAdapter(max_retries=retry))
    converter = OpenCC("s2twp")
    urls = urls_from_sitemap(session)
    all_assets: set[str] = set()
    page_errors: list[str] = []
    pages: list[dict[str, str]] = []

    for index, url in enumerate(urls, 1):
        print(f"[{index}/{len(urls)}] {url}", flush=True)
        try:
            response = session.get(url, timeout=60)
            response.raise_for_status()
            local = page_path(url)
            extractor = ArticleExtractor(converter, url, local, set())
            extractor.feed(response.content.decode("utf-8", errors="replace"))
            if not extractor.parts:
                raise RuntimeError("找不到文章主體 .theme-doc-markdown")
            destination = output / local
            destination.parent.mkdir(parents=True, exist_ok=True)
            article = "".join(extractor.parts)
            page_html = directory_shell(article, url) if local == Path("index.html") else document_shell(article, url)
            destination.write_text(page_html, encoding="utf-8")
            all_assets.update(extractor.asset_urls)
            pages.append({"source": url, "file": local.as_posix()})
        except (requests.RequestException, OSError, RuntimeError) as exc:
            page_errors.append(f"{url}\t{exc}")
        time.sleep(0.08)

    asset_count, asset_errors = download_assets(session, output, all_assets)
    manifest = {
        "source_root": PREFIX,
        "generated_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "pages_expected": len(urls),
        "pages_written": len(pages),
        "assets_referenced": len(all_assets),
        "assets_downloaded_this_run": asset_count,
        "pages": pages,
    }
    (output / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (output / "errors.tsv").write_text("\n".join(page_errors + asset_errors) + ("\n" if page_errors or asset_errors else ""), encoding="utf-8")
    print(json.dumps({"pages": len(pages), "page_errors": len(page_errors), "assets": len(all_assets), "asset_errors": len(asset_errors)}, ensure_ascii=False))
    return 1 if page_errors else 0


if __name__ == "__main__":
    sys.exit(main())
