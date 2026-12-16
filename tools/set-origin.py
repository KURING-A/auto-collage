#!/usr/bin/env python3
"""자동 콜라주 — 도메인·경로 이전용 도우미.
HTML 페이지는 상대경로로 바뀌어 있고, canonical·hreflang·OG·JSON-LD는 실행 시 현재 주소 기준으로 절대 URL이 된다.
sitemap.xml·robots.txt 처럼 절대 주소가 꼭 필요한 파일만 이 스크립트로 새 origin 에 맞춰 다시 쓴다.

사용법:
  python3 tools/set-origin.py https://example.com /auto-collage/
  python3 tools/set-origin.py https://example.com /          # 루트 도메인
"""
import re, sys, os
if len(sys.argv) < 2:
    print(__doc__); sys.exit(1)
origin = sys.argv[1].rstrip('/')
prefix = (sys.argv[2] if len(sys.argv) > 2 else '/').strip()
if not prefix.startswith('/'): prefix = '/' + prefix
if not prefix.endswith('/'): prefix += '/'
base = origin + prefix
root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

p = os.path.join(root, 'sitemap.xml')
s = open(p, encoding='utf-8').read()
s = re.sub(r'https://kuring-a\.github\.io/auto-collage/', base, s)
s = re.sub(r'<loc>https?://[^<]+</loc>', lambda m: m.group(0), s)
open(p, 'w', encoding='utf-8').write(s)

p = os.path.join(root, 'robots.txt')
s = open(p, encoding='utf-8').read()
s = re.sub(r'Sitemap: .*', 'Sitemap: ' + base + 'sitemap.xml', s)
open(p, 'w', encoding='utf-8').write(s)
print('updated sitemap.xml / robots.txt ->', base)
