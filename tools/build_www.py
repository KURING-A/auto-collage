#!/usr/bin/env python3
"""자동 콜라주 — Capacitor 앱이 담을 www/ 를 만든다.

저장소 루트가 그대로 GitHub Pages 가 서비스하는 정적 사이트다. 앱(.aab)에는 그중
배포에 필요한 파일만 골라 www/ 로 복사한다. 빌드 산출물(www/, android/)은 저장소에 두지 않는다(.gitignore).

사용법
  python3 tools/build_www.py            # www/ 새로 만들기
  npm run build:android                 # www/ 만들고 android 프로젝트에 sync
"""
import os
import re
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WWW = os.path.join(ROOT, 'www')

# 루트에서 그대로 복사할 파일 — 여기 없는 파일은 앱에 들어가지 않는다
FILES = [
    'index.html',          # 앱 화면
    'native-bridge.js',    # 저장·공유 브리지 (없으면 앱 저장이 동작하지 않는다)
    'about.html', 'guide.html', 'privacy.html', 'terms.html',
    'manifest.json', 'sw.js', 'version.json', 'robots.txt', 'sitemap.xml', 'og-image.png', '.nojekyll',
    'aec315a39b67b089b8c8998520063fd5.txt',
]
DIRS = ['icons', 'vendor', 'en', 'guide', 'testers']

# 앱이 실제로 부르는 것 — 빠지면 빌드를 실패시킨다
REQUIRED = [
    'index.html', 'native-bridge.js', 'sw.js', 'manifest.json', 'version.json',
    'icons/icon-512.png', 'vendor/face-api/face-api.min.js', 'vendor/fonts.css',
]


ADSENSE_RE = re.compile(r'\n?\s*<script[^>]*pagead2\.googlesyndication\.com[^>]*>\s*</script>', re.I)
# 웹 전용 GA4 방문 통계 태그(주석 + gtag.js 로더 + 설정 스크립트) — 앱 사본에서는 걷어 낸다.
GA4_RE = re.compile(
    r'\n?[ \t]*<!--\s*GA4:[^\n]*-->\s*'
    r'<script[^>]*googletagmanager\.com/gtag/js[^>]*>\s*</script>\s*'
    r'<script>\s*.*?gtag\(\s*[\'"]config[\'"]\s*,\s*[\'"]G-[A-Z0-9]+[\'"]\s*\);\s*</script>',
    re.S | re.I,
)


def strip_web_only(path):
    """복사해 온 앱용 HTML(모든 페이지)에서 애드센스 로더·GA4 태그만 걷어 낸다."""
    try:
        with open(path, encoding='utf-8') as f:
            html = f.read()
    except OSError:
        return
    new, n = ADSENSE_RE.subn('', html)
    new, n2 = GA4_RE.subn('', new)
    if n or n2:
        with open(path, 'w', encoding='utf-8') as f:
            f.write(new)
        print('앱용 사본에서 웹 전용 스크립트 제거: %s (AdSense %d, GA4 %d)' % (os.path.relpath(path, ROOT), n, n2))


def main():
    if os.path.isdir(WWW):
        shutil.rmtree(WWW)
    os.makedirs(WWW)

    missing = []
    for name in FILES:
        src = os.path.join(ROOT, name)
        if os.path.isfile(src):
            shutil.copy2(src, os.path.join(WWW, name))
        else:
            missing.append(name)
    for name in DIRS:
        src = os.path.join(ROOT, name)
        if os.path.isdir(src):
            shutil.copytree(src, os.path.join(WWW, name))
        else:
            missing.append(name + '/')

    # 앱(.aab) 안에는 AdSense 로더·GA4 태그를 넣지 않는다.
    #  · AdSense 광고는 웹 페이지에 붙이는 것이고, WebView 앱에 그대로 싣는 것은 애드센스 정책에 어긋난다.
    #  · 앱에는 광고가 없다고 Play 스토어에 신고하므로(광고 포함 = 아니오) 실제로도 없어야 한다.
    #  · GA4 웹 방문 통계 태그도 웹(사진합치기콜라주.kr) 전용이다. 앱은 Play 데이터 보안에서 수집·공유 없음으로 신고했고, 앱의 외부 통신을 늘리지 않기 위해 앱 사본에서는 걷어 낸다.
    #  · 웹(GitHub Pages·사진합치기콜라주.kr)에 나가는 HTML 은 그대로 둔다 — 여기서 복사본만 손본다.
    for base, _dirs, files in os.walk(WWW):
        for name in files:
            if name.endswith('.html'):
                strip_web_only(os.path.join(base, name))

    bad = [p for p in REQUIRED if not os.path.isfile(os.path.join(WWW, p))]
    # version.json 은 최신 버전 안내(앱·웹 공통)의 원본 — JSON 이 깨졌으면 빌드를 실패시킨다
    vj = os.path.join(WWW, 'version.json')
    if os.path.isfile(vj) and 'version.json' not in bad:
        import json
        try:
            data = json.load(open(vj, encoding='utf-8'))
            for key in ('webVersion', 'nativeVersion', 'minNativeVersion', 'playUrl'):
                if not data.get(key):
                    print('version.json 필수 항목 누락: ' + key, file=sys.stderr)
                    bad.append('version.json:' + key)
        except Exception as e:
            print('version.json 을 읽지 못했습니다: %s' % e, file=sys.stderr)
            bad.append('version.json')
    total = 0
    for base, _dirs, files in os.walk(WWW):
        total += sum(os.path.getsize(os.path.join(base, f)) for f in files)

    print('www/ 구성 파일 %d개 · %.1f MB' % (
        sum(len(f) for _, _, f in os.walk(WWW)), total / 1048576))
    if missing:
        print('건너뜀(없음): ' + ', '.join(missing))
    if bad:
        print('필수 파일 누락: ' + ', '.join(bad), file=sys.stderr)
        return 1
    print('필수 파일 확인 OK: ' + ', '.join(REQUIRED))
    return 0


if __name__ == '__main__':
    sys.exit(main())
