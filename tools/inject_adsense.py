#!/usr/bin/env python3
"""자동 콜라주 — Google AdSense 코드·ads.txt 주입/제거 스크립트.

사용법
  python3 tools/inject_adsense.py --pub pub-1234567890123456 --dry-run   # 바뀔 곳만 확인
  python3 tools/inject_adsense.py --pub pub-1234567890123456             # 실제 적용
  python3 tools/inject_adsense.py --restore                              # 주입한 코드·ads.txt 제거

하는 일
  1. 모든 HTML 의 </head> 앞에 AdSense 로더 스크립트 1줄을 넣는다(이미 있으면 건너뜀)
       <script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=ca-pub-.." crossorigin="anonymous"></script>
  2. 루트에 ads.txt 를 만든다(Google 애드센스 표준 형식)
       google.com, pub-XXXXXXXX, DIRECT, f08c47fec0942fa0
  3. --restore 는 위 1·2 를 정확히 되돌린다(백업 파일 불필요).

주의
  - 광고 단위(ins 태그)는 넣지 않는다. 심사용으로는 로더 스크립트 + ads.txt 면 충분하고,
    광고 자리는 site 쪽에서 승인 뒤에 배치한다.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
ADS_FILE = APP / "ads.txt"
ADS_LINE = "google.com, {pub}, DIRECT, f08c47fec0942fa0"

TAG_RE = re.compile(
    r'[ \t]*<script async src="https://pagead2\.googlesyndication\.com/pagead/js/adsbygoogle\.js\?client=ca-pub-\d+" crossorigin="anonymous"></script>\n?'
)

SKIP_DIRS = {".git", "vendor", "icons", "tools", "testers", "node_modules", ".github"}


def html_files() -> list[Path]:
    out = []
    for p in sorted(APP.rglob("*.html")):
        if any(part in SKIP_DIRS for part in p.relative_to(APP).parts):
            continue
        out.append(p)
    return out


def tag(pub: str) -> str:
    return (
        f'<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=ca-{pub}" crossorigin="anonymous"></script>\n'
    )


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pub", help="애드센스 게시자 ID (pub- 로 시작, 예: pub-1234567890123456)")
    ap.add_argument("--restore", action="store_true", help="주입한 스크립트와 ads.txt 제거")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    files = html_files()
    changed, already, missing_head = [], [], []

    if args.restore:
        for p in files:
            s = p.read_text(encoding="utf-8")
            new = TAG_RE.sub("", s)
            if new != s:
                changed.append(p)
                if not args.dry_run:
                    p.write_text(new, encoding="utf-8")
        removed_ads = False
        if ADS_FILE.exists():
            removed_ads = True
            if not args.dry_run:
                ADS_FILE.unlink()
        print(f"restore: html {len(changed)}개 정리, ads.txt {'삭제' if removed_ads else '없음'}"
              f"{' (dry-run)' if args.dry_run else ''}")
        return 0

    if not args.pub:
        print("--pub 가 필요합니다 (예: --pub pub-1234567890123456)", file=sys.stderr)
        return 2
    pub = args.pub.strip().removeprefix("ca-")
    if not re.fullmatch(r"pub-\d{8,20}", pub):
        print(f"게시자 ID 형식이 아닙니다: {args.pub}", file=sys.stderr)
        return 2

    snippet = tag(pub)
    for p in files:
        s = p.read_text(encoding="utf-8")
        if "pagead2.googlesyndication.com/pagead/js/adsbygoogle.js" in s:
            already.append(p)
            continue
        if "</head>" not in s:
            missing_head.append(p)
            continue
        new = s.replace("</head>", snippet + "</head>", 1)
        changed.append(p)
        if not args.dry_run:
            p.write_text(new, encoding="utf-8")

    adstxt = ADS_LINE.format(pub=pub) + "\n"
    ads_state = "갱신" if ADS_FILE.exists() else "생성"
    if not args.dry_run:
        ADS_FILE.write_text(adstxt, encoding="utf-8")

    print(f"pub={pub}")
    print(f"html 주입 {len(changed)}개 / 이미 있음 {len(already)}개 / head 없음 {len(missing_head)}개"
          f"{' (dry-run)' if args.dry_run else ''}")
    print(f"ads.txt {ads_state}: {adstxt.strip()}")
    if missing_head:
        print("head 없음:", ", ".join(str(p.relative_to(APP)) for p in missing_head))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
