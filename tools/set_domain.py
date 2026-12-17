#!/usr/bin/env python3
"""자동 콜라주 — 도메인·경로 이전용 스크립트.

HTML 페이지는 모두 상대경로이고 canonical·hreflang·og:url·JSON-LD는 페이지를 열 때
현재 주소 기준 절대 URL로 다시 맞춰집니다. 그래서 주소를 실제로 바꿔야 하는 파일은
절대 URL이 들어가는 두 개뿐입니다 — sitemap.xml, robots.txt.

사용법
  python3 tools/set_domain.py https://sajinhapchigi.kr /            # Cloudflare Pages 루트
  python3 tools/set_domain.py https://example.com /auto-collage/    # 하위 경로 배포
  python3 tools/set_domain.py https://sajinhapchigi.kr / --dry-run  # 바뀔 내용만 확인
  python3 tools/set_domain.py https://sajinhapchigi.kr / --bake     # canonical·og:url 도 절대 주소로 박아 넣기
  python3 tools/set_domain.py --restore                            # GitHub Pages 주소로 되돌리기

하는 일
  1. sitemap.xml 의 <loc>·xhtml:link href 를 새 base 로 바꾸고, 남은 옛 주소가 없는지 확인
  2. robots.txt 의 Sitemap: 줄을 새 base 로 바꿈
  3. HTML 에 박혀 있을 수 있는 옛 절대 주소(예: sitemap 복사 흔적)를 찾아 함께 바꿈
  4. --bake 를 주면 각 HTML 의 canonical·og:url 을 그 페이지의 절대 주소로 박아 넣음
     (자바스크립트를 실행하지 않는 크롤러용. 페이지는 열릴 때 다시 현재 주소로 맞추므로 안전)
  5. 마지막에 새 base 로 시작하지 않는 URL이 있으면 오류로 알려 줌
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

LEGACY_ORIGIN = "https://kuring-a.github.io"
LEGACY_PREFIX = "/auto-collage/"
LEGACY_BASE = LEGACY_ORIGIN + LEGACY_PREFIX

ROOT = Path(__file__).resolve().parent.parent
SITEMAP = ROOT / "sitemap.xml"
ROBOTS = ROOT / "robots.txt"
HTML_GLOB = ["*.html", "guide/*.html", "en/*.html", "en/guide/*.html", "testers/*.html"]


def norm_base(origin: str, prefix: str) -> str:
    origin = origin.strip().rstrip("/")
    if not re.match(r"^https?://[^/\s]+$", origin):
        sys.exit(f"origin 형식이 올바르지 않습니다: {origin!r} (예: https://sajinhapchigi.kr)")
    prefix = "/" + prefix.strip().strip("/") if prefix.strip().strip("/") else "/"
    if not prefix.endswith("/"):
        prefix += "/"
    return origin + prefix


def read(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def all_html() -> list[Path]:
    out: list[Path] = []
    for pat in HTML_GLOB:
        out.extend(sorted(ROOT.glob(pat)))
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="sitemap.xml·robots.txt 의 절대 주소를 새 도메인으로 바꿉니다.")
    ap.add_argument("origin", nargs="?", help="새 origin (예: https://sajinhapchigi.kr)")
    ap.add_argument("prefix", nargs="?", default="/", help="사이트 경로 (기본 /, 하위 경로면 /auto-collage/)")
    ap.add_argument("--restore", action="store_true", help="GitHub Pages 주소로 되돌립니다")
    ap.add_argument("--dry-run", action="store_true", help="파일을 쓰지 않고 바뀔 내용만 보여 줍니다")
    ap.add_argument("--bake", action="store_true", help="각 HTML 의 canonical·og:url 을 절대 주소로 박아 넣습니다(크롤러용)")
    args = ap.parse_args()

    if args.restore:
        new_base = LEGACY_BASE
    elif args.origin:
        new_base = norm_base(args.origin, args.prefix)
    else:
        ap.print_help()
        return 1

    # 현재 sitemap 에서 옛 base 를 알아낸다(이미 한 번 옮긴 뒤에도 다시 옮길 수 있게)
    sitemap = read(SITEMAP)
    locs = re.findall(r"<loc>([^<]+)</loc>", sitemap)
    if not locs:
        sys.exit("sitemap.xml 에서 <loc> 를 찾지 못했습니다.")
    old_base = locs[0]
    if old_base == new_base:
        print(f"이미 {new_base} 로 맞춰져 있습니다. 바꿀 것이 없습니다.")
        return 0

    changed = {}

    # 1) sitemap: <loc> 와 xhtml:link href 의 base 부분 교체
    new_sitemap = sitemap
    for cand in {old_base, LEGACY_BASE}:
        if cand and cand != new_base:
            new_sitemap = new_sitemap.replace(cand, new_base)
    n_loc = len(re.findall(r"<loc>", new_sitemap))
    n_alt = len(re.findall(r"xhtml:link", new_sitemap))
    changed["sitemap.xml"] = f"{n_loc} URL · hreflang {n_alt}개"

    # 2) robots
    robots = read(ROBOTS)
    new_robots = re.sub(r"(?m)^Sitemap: .*$", "Sitemap: " + new_base + "sitemap.xml", robots)
    changed["robots.txt"] = "Sitemap 1줄"

    # 3) HTML 안에 남은 옛 절대 주소(있으면)
    html_files = []
    for pat in HTML_GLOB:
        for f in sorted(ROOT.glob(pat)):
            s = read(f)
            t = s
            for cand in {old_base, LEGACY_BASE}:
                if cand and cand != new_base:
                    t = t.replace(cand, new_base)
            if t != s:
                html_files.append(f)
                if not args.dry_run:
                    f.write_text(t, encoding="utf-8")
    changed["HTML"] = f"{len(html_files)}개 파일" + (": " + ", ".join(str(f.relative_to(ROOT)) for f in html_files) if html_files else " (옛 절대 주소 없음)")

    baked = 0
    if args.bake:
        for f in all_html():
            s2 = read(f)
            rel = f.relative_to(ROOT).as_posix()
            if args.restore:
                # 되돌릴 때는 페이지 기준 상대값으로 원상복구(디렉터리 index → "./")
                value = "./" if rel.endswith("index.html") else rel.rsplit("/", 1)[-1]
            else:
                page_dir = rel[:-len("index.html")] if rel.endswith("index.html") else rel
                value = new_base + page_dir
            t = re.sub(r'(<link rel="canonical" href=")[^"]*(")', lambda m: m.group(1) + value + m.group(2), s2, count=1)
            t = re.sub(r'(<meta property="og:url" content=")[^"]*(")', lambda m: m.group(1) + value + m.group(2), t, count=1)
            if t != s2:
                baked += 1
                if not args.dry_run:
                    f.write_text(t, encoding="utf-8")
    changed["canonical/og:url"] = (f"{baked}개 페이지를 " + ("상대값으로 되돌림" if args.restore else "절대 주소로 박음")) if args.bake else "그대로(상대경로 + 페이지 로드 시 현재 주소로 자동 보정)"

    print(("DRY-RUN — " if args.dry_run else "") + f"{old_base}  →  {new_base}")
    for k, v in changed.items():
        print(f"  · {k}: {v}")

    if args.dry_run:
        return 0

    SITEMAP.write_text(new_sitemap, encoding="utf-8")
    ROBOTS.write_text(new_robots, encoding="utf-8")

    # 4) 검증: 새 base 로 시작하지 않는 URL 이 남았는지
    bad = [u for u in re.findall(r"(?:<loc>|href=\")(https?://[^\"><]+)", read(SITEMAP)) if not u.startswith(new_base)]
    rob = read(ROBOTS)
    ok_robots = ("Sitemap: " + new_base + "sitemap.xml") in rob
    if bad:
        print("\n주의: 새 base 로 시작하지 않는 URL 이 남아 있습니다:")
        for u in bad[:10]:
            print("  -", u)
        return 2
    if not ok_robots:
        print("\n주의: robots.txt 의 Sitemap 줄이 새 base 와 다릅니다.")
        return 2
    print("\n완료 — sitemap.xml·robots.txt 가 새 주소로 바뀌었습니다. HTML 은 상대경로라 그대로 동작합니다.")
    print("이전 뒤 할 일: Cloudflare Pages 에 이 폴더를 올리고, Search Console·네이버 서치어드바이저에 새 도메인 sitemap 을 다시 제출하세요.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
