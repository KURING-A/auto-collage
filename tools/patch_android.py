#!/usr/bin/env python3
"""자동 콜라주 — Capacitor 가 만든 android/ 프로젝트에 갤러리 저장 플러그인을 결합한다.

`npx cap add android` 로 새로 만든 안드로이드 프로젝트에는 커스텀 플러그인이 없다.
빌드 직전에 이 스크립트가 다음을 한다(2026-12-18):

  1) native/save-to-gallery/SaveToGalleryPlugin.java → android/app/src/main/java/<패키지>/SaveToGalleryPlugin.java
     (MediaStore.Images 에 insert 해서 Pictures/자동 콜라주 앨범에 바로 저장)
  2) MainActivity.java — BridgeActivity.onCreate 에서 registerPlugin(SaveToGalleryPlugin.class) 를
     super.onCreate 보다 먼저 부른다
  3) AndroidManifest.xml — Android 9 이하용 WRITE_EXTERNAL_STORAGE (maxSdkVersion=28) 권한 추가

사용법
  python3 tools/patch_android.py            # android/ 에 결합 + 검증
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ANDROID = os.path.join(ROOT, 'android')
PLUGIN_SRC = os.path.join(ROOT, 'native', 'save-to-gallery', 'SaveToGalleryPlugin.java')

MAIN_ACTIVITY_TMPL = """package {pkg};

import android.os.Bundle;

import com.getcapacitor.BridgeActivity;

public class MainActivity extends BridgeActivity {{
    @Override
    public void onCreate(Bundle savedInstanceState) {{
        /* 갤러리 직접 저장 플러그인(MediaStore → Pictures/자동 콜라주) */
        registerPlugin(SaveToGalleryPlugin.class);
        super.onCreate(savedInstanceState);
    }}
}}
"""

PERMISSION = (
    '    <!-- 갤러리 직접 저장 — Android 9(API 28) 이하에서만 저장소 쓰기 권한이 필요하다 -->\n'
    '    <uses-permission android:name="android.permission.WRITE_EXTERNAL_STORAGE" android:maxSdkVersion="28" />\n'
)


def find_main_activity(app_main):
    for base, _dirs, files in os.walk(app_main):
        if 'MainActivity.java' in files:
            return os.path.join(base, 'MainActivity.java')
    return None


def main():
    if not os.path.isdir(ANDROID):
        print('android/ 프로젝트가 없습니다 — npx cap add android 를 먼저 실행하세요', file=sys.stderr)
        return 1
    if not os.path.isfile(PLUGIN_SRC):
        print('플러그인 원본이 없습니다: ' + PLUGIN_SRC, file=sys.stderr)
        return 1

    app_main = os.path.join(ANDROID, 'app', 'src', 'main')
    main_java = find_main_activity(app_main)
    if not main_java:
        print('MainActivity.java 를 찾지 못했습니다: ' + app_main, file=sys.stderr)
        return 1

    with open(main_java, encoding='utf-8') as f:
        cur = f.read()
    m = re.search(r'package\s+([\w.]+)\s*;', cur)
    pkg = m.group(1) if m else 'io.github.kuring_a.collage'

    # 1) 플러그인 자바 파일 — 패키지를 MainActivity 와 맞춘다
    with open(PLUGIN_SRC, encoding='utf-8') as f:
        plugin = f.read()
    plugin = re.sub(r'^package\s+[\w.]+\s*;', 'package %s;' % pkg, plugin, count=1, flags=re.M)
    plugin_dst = os.path.join(os.path.dirname(main_java), 'SaveToGalleryPlugin.java')
    with open(plugin_dst, 'w', encoding='utf-8') as f:
        f.write(plugin)

    # 2) MainActivity — registerPlugin 을 super.onCreate 앞에 넣는다
    if 'registerPlugin(SaveToGalleryPlugin.class)' not in cur:
        with open(main_java, 'w', encoding='utf-8') as f:
            f.write(MAIN_ACTIVITY_TMPL.format(pkg=pkg))

    # 3) 매니페스트 권한
    manifest = os.path.join(app_main, 'AndroidManifest.xml')
    if not os.path.isfile(manifest):
        print('AndroidManifest.xml 이 없습니다: ' + manifest, file=sys.stderr)
        return 1
    with open(manifest, encoding='utf-8') as f:
        mf = f.read()
    if 'WRITE_EXTERNAL_STORAGE' not in mf:
        if '<application' not in mf:
            print('AndroidManifest.xml 에 <application> 이 없습니다', file=sys.stderr)
            return 1
        mf = mf.replace('<application', PERMISSION + '    <application', 1)
        with open(manifest, 'w', encoding='utf-8') as f:
            f.write(mf)

    # 4) 검증
    with open(main_java, encoding='utf-8') as f:
        mj = f.read()
    with open(manifest, encoding='utf-8') as f:
        mf2 = f.read()
    with open(plugin_dst, encoding='utf-8') as f:
        pj = f.read()
    errors = []
    if 'registerPlugin(SaveToGalleryPlugin.class)' not in mj:
        errors.append('MainActivity 에 registerPlugin 이 없다')
    if mj.index('registerPlugin(SaveToGalleryPlugin.class)') > mj.index('super.onCreate'):
        errors.append('registerPlugin 이 super.onCreate 보다 뒤에 있다')
    if ('name = "SaveToGallery"') not in pj:
        errors.append('플러그인 이름이 SaveToGallery 가 아니다')
    if 'package %s;' % pkg not in pj:
        errors.append('플러그인 패키지가 %s 가 아니다' % pkg)
    if 'WRITE_EXTERNAL_STORAGE' not in mf2 or 'maxSdkVersion="28"' not in mf2:
        errors.append('WRITE_EXTERNAL_STORAGE(maxSdkVersion 28) 권한이 없다')
    if errors:
        for e in errors:
            print('FAIL ' + e, file=sys.stderr)
        return 1

    print('갤러리 저장 플러그인 결합 OK')
    print('  패키지: ' + pkg)
    print('  플러그인: ' + os.path.relpath(plugin_dst, ROOT))
    print('  MainActivity: ' + os.path.relpath(main_java, ROOT) + ' (registerPlugin → super.onCreate)')
    print('  매니페스트: WRITE_EXTERNAL_STORAGE maxSdkVersion=28')
    return 0


if __name__ == '__main__':
    sys.exit(main())
