#!/usr/bin/env python3
"""자동 콜라주 — Capacitor 가 만든 android/ 프로젝트에 커스텀 플러그인을 결합한다.

`npx cap add android` 로 새로 만든 안드로이드 프로젝트에는 커스텀 플러그인이 없다.
빌드 직전에 이 스크립트가 다음을 한다(2026-12-18, 2026-12-24 인앱 업데이트 추가):

  1) native/save-to-gallery/SaveToGalleryPlugin.java → android/app/src/main/java/<패키지>/SaveToGalleryPlugin.java
     (MediaStore.Images 에 insert 해서 Pictures/자동 콜라주 앨범에 바로 저장)
  2) native/app-update/AppUpdatePlugin.java → android/app/src/main/java/<패키지>/AppUpdatePlugin.java
     (Google Play In-App Updates — 앱 시작·onResume 때 새 버전이 있으면 IMMEDIATE 업데이트 화면)
  3) MainActivity.java — BridgeActivity.onCreate 에서 registerPlugin(SaveToGalleryPlugin.class) 와
     registerPlugin(AppUpdatePlugin.class) 를 super.onCreate 보다 먼저 부른다
  4) app/build.gradle — Google Play 인앱 업데이트 라이브러리 의존성
     implementation "com.google.android.play:app-update:2.1.0" 을 dependencies 블록에 넣는다
  5) AndroidManifest.xml — Android 9 이하용 WRITE_EXTERNAL_STORAGE (maxSdkVersion=28) 권한 추가

사용법
  python3 tools/patch_android.py            # android/ 에 결합 + 검증
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ANDROID = os.path.join(ROOT, 'android')
PLUGIN_SRC = os.path.join(ROOT, 'native', 'save-to-gallery', 'SaveToGalleryPlugin.java')
APP_UPDATE_SRC = os.path.join(ROOT, 'native', 'app-update', 'AppUpdatePlugin.java')
APP_UPDATE_DEP = 'com.google.android.play:app-update:2.1.0'
APP_UPDATE_GRADLE_LINE = '    // Google Play 인앱 업데이트(IMMEDIATE) — 앱 시작·onResume 때 새 버전이 있으면 Play 업데이트 화면을 띄운다\n    implementation "%s"\n' % APP_UPDATE_DEP

MAIN_ACTIVITY_TMPL = """package {pkg};

import android.os.Bundle;

import com.getcapacitor.BridgeActivity;

public class MainActivity extends BridgeActivity {{
    @Override
    public void onCreate(Bundle savedInstanceState) {{
        /* 갤러리 직접 저장 플러그인(MediaStore → Pictures/자동 콜라주) */
        registerPlugin(SaveToGalleryPlugin.class);
        /* Google Play 인앱 업데이트(IMMEDIATE) — 새 버전이 있으면 Play 업데이트 화면을 띄운다 */
        registerPlugin(AppUpdatePlugin.class);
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


def read_text(path):
    with open(path, encoding='utf-8') as f:
        return f.read()


def write_text(path, text):
    with open(path, 'w', encoding='utf-8') as f:
        f.write(text)


def find_app_gradle():
    for name in ('build.gradle', 'build.gradle.kts'):
        p = os.path.join(ANDROID, 'app', name)
        if os.path.isfile(p):
            return p
    return None


def ensure_gradle_dep(gradle_path):
    """dependencies 블록에 Play 인앱 업데이트 라이브러리를 넣는다(이미 있으면 그대로)."""
    cur = read_text(gradle_path)
    if APP_UPDATE_DEP in cur:
        return cur, False
    m = re.search(r'dependencies\s*\{', cur)
    if not m:
        return None, False
    if gradle_path.endswith('.kts'):
        line = '    // Google Play 인앱 업데이트(IMMEDIATE) — 앱 시작·onResume 때 새 버전이 있으면 Play 업데이트 화면을 띄운다\n    implementation("%s")\n' % APP_UPDATE_DEP
    else:
        line = APP_UPDATE_GRADLE_LINE
    new = cur[:m.end()] + '\n' + line.rstrip('\n') + cur[m.end():]
    write_text(gradle_path, new)
    return new, True


def escape_java_path(p):
    return p.replace('\\', '/')


def main():
    if not os.path.isdir(ANDROID):
        print('android/ 프로젝트가 없습니다 — npx cap add android 를 먼저 실행하세요', file=sys.stderr)
        return 1
    if not os.path.isfile(PLUGIN_SRC):
        print('플러그인 원본이 없습니다: ' + PLUGIN_SRC, file=sys.stderr)
        return 1
    if not os.path.isfile(APP_UPDATE_SRC):
        print('플러그인 원본이 없습니다: ' + APP_UPDATE_SRC, file=sys.stderr)
        return 1

    app_main = os.path.join(ANDROID, 'app', 'src', 'main')
    main_java = find_main_activity(app_main)
    if not main_java:
        print('MainActivity.java 를 찾지 못했습니다: ' + app_main, file=sys.stderr)
        return 1

    cur_mj = read_text(main_java)
    m = re.search(r'package\s+([\w.]+)\s*;', cur_mj)
    pkg = m.group(1) if m else 'io.github.kuring_a.collage'
    java_dir = os.path.dirname(main_java)

    # 1) 플러그인 자바 파일 — 패키지를 MainActivity 와 맞춘다
    gallery_src = read_text(PLUGIN_SRC)
    gallery_src = re.sub(r'^package\s+[\w.]+\s*;', 'package %s;' % pkg, gallery_src, count=1, flags=re.M)
    gallery_dst = os.path.join(java_dir, 'SaveToGalleryPlugin.java')
    write_text(gallery_dst, gallery_src)

    update_src = read_text(APP_UPDATE_SRC)
    update_src = re.sub(r'^package\s+[\w.]+\s*;', 'package %s;' % pkg, update_src, count=1, flags=re.M)
    update_dst = os.path.join(java_dir, 'AppUpdatePlugin.java')
    write_text(update_dst, update_src)

    # 2) MainActivity — registerPlugin 두 개를 super.onCreate 앞에 넣는다
    if ('registerPlugin(SaveToGalleryPlugin.class)' not in cur_mj
            or 'registerPlugin(AppUpdatePlugin.class)' not in cur_mj):
        write_text(main_java, MAIN_ACTIVITY_TMPL.format(pkg=pkg))

    # 3) 매니페스트 권한
    manifest = os.path.join(app_main, 'AndroidManifest.xml')
    if not os.path.isfile(manifest):
        print('AndroidManifest.xml 이 없습니다: ' + manifest, file=sys.stderr)
        return 1
    mf = read_text(manifest)
    if 'WRITE_EXTERNAL_STORAGE' not in mf:
        if '<application' not in mf:
            print('AndroidManifest.xml 에 <application> 이 없습니다', file=sys.stderr)
            return 1
        mf = mf.replace('<application', PERMISSION + '    <application', 1)
        write_text(manifest, mf)

    # 4) app/build.gradle — Google Play 인앱 업데이트 의존성
    gradle = find_app_gradle()
    if not gradle:
        print('android/app/build.gradle 을 찾지 못했습니다', file=sys.stderr)
        return 1
    gnew, added = ensure_gradle_dep(gradle)
    if gnew is None:
        print('build.gradle 에 dependencies 블록이 없습니다: ' + gradle, file=sys.stderr)
        return 1

    # 5) 검증
    mj = read_text(main_java)
    mf2 = read_text(manifest)
    pj = read_text(gallery_dst)
    uj = read_text(update_dst)
    gd = read_text(gradle)
    errors = []
    for marker in ('registerPlugin(SaveToGalleryPlugin.class)', 'registerPlugin(AppUpdatePlugin.class)'):
        if marker not in mj:
            errors.append('MainActivity 에 %s 가 없다' % marker)
        elif mj.index(marker) > mj.index('super.onCreate'):
            errors.append('%s 가 super.onCreate 보다 뒤에 있다' % marker)
    if 'name = "SaveToGallery"' not in pj:
        errors.append('플러그인 이름이 SaveToGallery 가 아니다')
    if 'package %s;' % pkg not in pj:
        errors.append('SaveToGalleryPlugin 패키지가 %s 가 아니다' % pkg)
    if 'name = "AppUpdate"' not in uj:
        errors.append('플러그인 이름이 AppUpdate 가 아니다')
    if 'package %s;' % pkg not in uj:
        errors.append('AppUpdatePlugin 패키지가 %s 가 아니다' % pkg)
    if 'AppUpdateType.IMMEDIATE' not in uj:
        errors.append('AppUpdatePlugin 에 IMMEDIATE 업데이트가 없다')
    if APP_UPDATE_DEP not in gd:
        errors.append('app/build.gradle 에 %s 의존성이 없다' % APP_UPDATE_DEP)
    if 'WRITE_EXTERNAL_STORAGE' not in mf2 or 'maxSdkVersion="28"' not in mf2:
        errors.append('WRITE_EXTERNAL_STORAGE(maxSdkVersion 28) 권한이 없다')
    if errors:
        for e in errors:
            print('FAIL ' + e, file=sys.stderr)
        return 1

    print('커스텀 플러그인 결합 OK (SaveToGallery · AppUpdate)')
    print('  패키지: ' + pkg)
    print('  플러그인: ' + escape_java_path(os.path.relpath(gallery_dst, ROOT)) + ', '
          + escape_java_path(os.path.relpath(update_dst, ROOT)))
    print('  MainActivity: ' + escape_java_path(os.path.relpath(main_java, ROOT))
          + ' (registerPlugin SaveToGallery·AppUpdate → super.onCreate)')
    print('  gradle: ' + escape_java_path(os.path.relpath(gradle, ROOT)) + ' → ' + APP_UPDATE_DEP
          + (' (추가함)' if added else ' (이미 있음)'))
    print('  매니페스트: WRITE_EXTERNAL_STORAGE maxSdkVersion=28')
    return 0


if __name__ == '__main__':
    sys.exit(main())
