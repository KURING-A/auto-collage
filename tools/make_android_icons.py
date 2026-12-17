#!/usr/bin/env python3
"""안드로이드 런처 아이콘 만들기 — `npx cap add android` 가 만든 res 폴더에 사이트 아이콘을 심는다.

사용:
    python3 tools/make_android_icons.py android/app/src/main/res

쓰는 원본(저장소 루트 기준):
    icons/icon-512.png            → 일반 런처 아이콘(ic_launcher)
    icons/icon-maskable-512.png   → 적응형 아이콘 앞면(ic_launcher_foreground, 108dp 안전 영역)
    icons/icon-512.png            → 원형 아이콘(ic_launcher_round)

108dp 적응형 아이콘은 앞면 PNG를 108dp 크기로 만들고 가운데 66%만 그림이 차지하게 둔다
(바깥 18dp는 잘려도 되는 여백 — 안드로이드 적응형 아이콘 규격).
"""
import os
import sys

try:
    from PIL import Image
except ImportError:
    sys.exit('Pillow 가 필요합니다: python3 -m pip install pillow')

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ICON = os.path.join(ROOT, 'icons', 'icon-512.png')
MASK = os.path.join(ROOT, 'icons', 'icon-maskable-512.png')

# 밀도별 (일반 아이콘 dp, 적응형 앞면 dp=108)
DENS = [('mdpi', 48, 108), ('hdpi', 72, 162), ('xhdpi', 96, 216),
        ('xxhdpi', 144, 324), ('xxxhdpi', 192, 432)]

RES = sys.argv[1] if len(sys.argv) > 1 else 'android/app/src/main/res'
if not os.path.isdir(RES):
    sys.exit(f'res 폴더가 없습니다: {RES} (먼저 npx cap add android 를 실행하세요)')

base = Image.open(ICON).convert('RGBA')
mask = Image.open(MASK).convert('RGBA') if os.path.exists(MASK) else base

for dens, size, fg in DENS:
    d = os.path.join(RES, 'mipmap-' + dens)
    os.makedirs(d, exist_ok=True)
    base.resize((size, size), Image.LANCZOS).save(os.path.join(d, 'ic_launcher.png'))
    base.resize((size, size), Image.LANCZOS).save(os.path.join(d, 'ic_launcher_round.png'))
    # 적응형 앞면: 108dp 캔버스에 가운데 66%만 그림
    canvas = Image.new('RGBA', (fg, fg), (0, 0, 0, 0))
    inner = int(fg * 0.66)
    pic = mask.resize((inner, inner), Image.LANCZOS)
    off = (fg - inner) // 2
    canvas.paste(pic, (off, off), pic)
    canvas.save(os.path.join(d, 'ic_launcher_foreground.png'))
    print(f'{dens}: {size}px / 적응형 {fg}px')

# 적응형 아이콘 배경색을 브랜드 민트로 — 앞면의 민트 사각형과 이어져 원형·둥근 모양에서도 티가 나지 않는다
bgx = os.path.join(RES, 'values', 'ic_launcher_background.xml')
if os.path.isdir(os.path.dirname(bgx)):
    with open(bgx, 'w', encoding='utf-8') as f:
        f.write('<?xml version="1.0" encoding="utf-8"?>\n'
                '<resources>\n'
                '    <color name="ic_launcher_background">#37C5A4</color>\n'
                '</resources>\n')
    print('적응형 배경색 #37C5A4 →', bgx)

print('완료 —', RES)
