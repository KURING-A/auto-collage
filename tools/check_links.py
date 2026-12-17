#!/usr/bin/env python3
"""자동 콜라주 — 내부 링크·자산 경로 검사.

모든 HTML 의 href/src 를 모아 (1) 실제 파일이 있는지, (2) 같은 파일 안의 #앵커가
존재하는지 확인합니다. 모든 경로가 상대경로라 루트 도메인(`/`)에 올리든
하위 경로(`/auto-collage/`)에 올리든 결과가 같습니다 — 이 검사가 그 전제를 지켜 줍니다.

사용법
  python3 tools/check_links.py            # 검사만
  python3 tools/check_links.py -v         # 통과 항목까지 출력

종료 코드: 문제 0건 0, 있으면 1.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parent.parent
HTML_GLOB = ["*.html", "guide/*.html", "en/*.html", "en/guide/*.html", "testers/*.html"]
SKIP_SCHEMES = ("http://", "https://", "mailto:", "tel:", "data:", "javascript:", "blob:")

ATTR = re.compile(r"""(?:href|src)\s*=\s*["']([^"']+)["']""", re.I)
COMMENT = re.compile(r"<!--.*?-->", re.S)
ID = re.compile(r"""\sid\s*=\s*["']([^"']+)["']""", re.I)
NAME = re.compile(r"""<a[^>]+\sname\s*=\s*["']([^"']+)["']""", re.I)


def html_files() -> list[Path]:
    out: list[Path] = []
    for pat in HTML_GLOB:
        out.extend(sorted(ROOT.glob(pat)))
    # 중복 제거(정렬 유지)
    seen, uniq = set(), []
    for f in out:
        if f not in seen:
            seen.add(f)
            uniq.append(f)
    return uniq


def anchors(p: Path) -> set[str]:
    try:
        s = p.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return set()
    return set(ID.findall(s)) | set(NAME.findall(s))


def main() -> int:
    verbose = "-v" in sys.argv or "--verbose" in sys.argv
    files = html_files()
    problems: list[str] = []
    checked = 0
    cache: dict[Path, set[str]] = {}

    for f in files:
        s = COMMENT.sub("", f.read_text(encoding="utf-8", errors="ignore"))
        for raw in ATTR.findall(s):
            url = raw.strip()
            if not url or url.lower().startswith(SKIP_SCHEMES):
                continue
            checked += 1
            parts = urlsplit(url)
            path = unquote(parts.path)
            frag = unquote(parts.fragment)

            if path in ("", "./", "."):
                target = f
            elif path.startswith("/"):
                # 사이트 루트 기준 절대경로('/guide/', '/en/' 등) — 저장소 루트가 곧 사이트 루트다
                target = (ROOT / path.lstrip("/")).resolve()
                if target.is_dir() or path.endswith("/"):
                    target = target / "index.html"
                elif target.suffix == "" and (target.parent / (target.name + ".html")).exists():
                    target = target.parent / (target.name + ".html")
            else:
                target = (f.parent / path).resolve()
                if target.is_dir() or path.endswith("/"):
                    target = target / "index.html"
                elif target.suffix == "" and (target.parent / (target.name + ".html")).exists():
                    target = target.parent / (target.name + ".html")

            if not target.exists():
                problems.append(f"{f.relative_to(ROOT)}: 없는 파일 → {url}")
                continue

            if frag:
                if target not in cache:
                    cache[target] = anchors(target)
                if frag not in cache[target]:
                    problems.append(f"{f.relative_to(ROOT)}: 없는 앵커 → {url}")
                elif verbose:
                    print(f"ok  {f.relative_to(ROOT)} → {url}")

    # sitemap.xml 의 URL 도 같은 파일로 이어지는지(절대 주소 → 로컬 경로)
    sm = ROOT / "sitemap.xml"
    if sm.exists():
        locs = re.findall(r"<loc>([^<]+)</loc>", sm.read_text(encoding="utf-8"))
        if locs:
            base = locs[0]
            for loc in locs:
                if not loc.startswith(base):
                    problems.append(f"sitemap.xml: base({base}) 밖의 URL → {loc}")
                    continue
                rel = loc[len(base):]
                target = ROOT / rel if rel else ROOT
                if str(target).endswith("/") or rel == "" or target.is_dir():
                    target = target / "index.html"
                elif target.suffix == "" and (target.parent / (target.name + ".html")).exists():
                    # Cloudflare Pages 의 확장자 없는 pretty URL(/guide/photo-merge → guide/photo-merge.html)
                    target = target.parent / (target.name + ".html")
                if not Path(target).exists():
                    problems.append(f"sitemap.xml: 없는 페이지 → {loc}")

    print(f"검사한 HTML {len(files)}개 · 링크 {checked}개")
    if problems:
        print(f"문제 {len(problems)}건:")
        for p in problems:
            print("  ✗", p)
        return 1
    print("문제 0건 — 모든 내부 링크·자산·앵커가 실제 파일로 이어집니다(절대경로 '/'는 사이트 루트 기준).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
