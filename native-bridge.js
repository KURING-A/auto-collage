/*! 자동 콜라주 — 앱(안드로이드 WebView) 저장·공유 브리지
 *  ─────────────────────────────────────────────────────────────
 *  · 브라우저에서는 아무 것도 바뀌지 않는다. CollageNative.isNative() 가 false 면
 *    앱(index.html)은 기존 a.download / navigator.share / showDirectoryPicker 경로를 그대로 탄다.
 *  · 앱(Capacitor) 안에서는 다운로드 매니저도 Web Share API 도 없어서 a.download·navigator.share 가
 *    조용히 실패한다. 그래서 이 파일이
 *      - 갤러리 직접 저장: @CapacitorPlugin SaveToGallery(안드로이드 네이티브, MediaStore) 로
 *        Pictures/자동 콜라주 앨범에 바로 insert (공유 시트 없음) — 주 저장 경로.
 *      - 공유: @capacitor/filesystem 으로 캐시에 쓴 뒤 @capacitor/share 로 안드로이드 공유 시트
 *        (더보기 → 공유하기 같은 보조 경로).
 *  · 플러그인 JS 래퍼를 쓰지 않고 window.Capacitor 의 브리지(nativePromise/nativeCallback)를
 *    직접 부른다 — 이 앱은 번들러 없이 정적 파일로 배포되기 때문이다.
 *  · 파일 이름은 공유용(캐시)과 보관용(문서)을 나눈다.
 *    안드로이드 Share 플러그인은 파일 URL 의 확장자로 MIME 을 정하는데(MimeTypeMap),
 *    한글 파일명은 확장자를 못 읽어 * / * 가 되고 그러면 공유 시트에서 갤러리·사진 앱이 빠진다.
 *    → 공유하는 파일은 ASCII 이름(collage_001.jpg)을 쓴다.
 *  · 공유는 캐시(CACHE)에서만 기본 허용된다(Capacitor FileProvider 기본 경로).
 *    문서(DOCUMENTS)는 보관용 사본을 남기는 best-effort 이고, 실패해도 저장은 성공으로 본다.
 *  ───────────────────────────────────────────────────────────── */
(function (win) {
  'use strict';

  var VERSION = '1.2.8';
  var CACHE_FOLDER = 'auto-collage';       /* 캐시 안 하위 폴더 — 공유용 */
  var DOC_FOLDER = '자동 콜라주';           /* 문서 안 하위 폴더 — 보관용 사본 */
  var GALLERY_ALBUM = '자동 콜라주';        /* 안드로이드 갤러리 앨범 — Pictures/자동 콜라주 */
  var WRITE_TIMEOUT = 90000;                /* 큰 판(수 MB)도 base64 로 넘어간다 */
  var GALLERY_TIMEOUT = 120000;             /* MediaStore insert + 파일 쓰기 */
  var SHARE_TIMEOUT = 240000;               /* 사용자가 공유 화면에서 고를 때까지 기다린다 */
  var TRACE_MAX = 40;

  var trace = [];

  function cap() { return win.Capacitor || null; }

  function platform() {
    var c = cap();
    try { if (c && typeof c.getPlatform === 'function') return String(c.getPlatform() || 'web'); } catch (e) {}
    return 'web';
  }

  /* 앱(안드로이드·iOS)에서 도는가 — 브라우저면 항상 false */
  function isNative() {
    var c = cap();
    if (!c) return false;
    try { if (typeof c.isNativePlatform === 'function') return !!c.isNativePlatform(); } catch (e) {}
    var p = platform();
    return p === 'android' || p === 'ios';
  }

  function notes(pluginId, method, payload) {
    var brief = null;
    if (payload) {
      brief = {};
      for (var k in payload) {
        if (!Object.prototype.hasOwnProperty.call(payload, k)) continue;
        /* base64 이미지 원본은 남기지 않는다(메모리) — 길이만 */
        brief[k] = (k === 'data') ? 'len:' + String(payload[k] || '').length : payload[k];
      }
    }
    trace.push({ plugin: pluginId, method: method, at: Date.now(), payload: brief });
    if (trace.length > TRACE_MAX) trace.shift();
  }

  function capError(message, code) {
    var e = new Error(message || 'capacitor-error');
    e.code = code || 'CAP-ERROR';
    return e;
  }

  /* 플러그인 한 메서드 호출 — JS 래퍼가 등록돼 있으면 그걸, 없으면 브리지를 직접 쓴다. */
  function call(pluginId, method, options) {
    var c = cap();
    if (!c) return Promise.reject(capError('capacitor-missing', 'NOT-NATIVE'));
    notes(pluginId, method, options);
    var plugins = c.Plugins;
    var plug = plugins ? plugins[pluginId] : null;
    if (plug && typeof plug[method] === 'function') {
      try { return Promise.resolve(plug[method](options)); } catch (e) { return Promise.reject(e); }
    }
    if (typeof c.nativePromise === 'function') {
      try { return Promise.resolve(c.nativePromise(pluginId, method, options)); } catch (e) { return Promise.reject(e); }
    }
    if (typeof c.nativeCallback === 'function') {
      return new Promise(function (res, rej) {
        try { c.nativeCallback(pluginId, method, options, res, rej); } catch (e) { rej(e); }
      });
    }
    return Promise.reject(capError('bridge-missing:' + pluginId + '.' + method, 'NO-BRIDGE'));
  }

  function withTimeout(promise, ms, label) {
    return new Promise(function (res, rej) {
      var done = false;
      var t = setTimeout(function () {
        if (done) return;
        done = true;
        rej(capError(label + ' 시간 초과', 'TIMEOUT'));
      }, ms);
      Promise.resolve(promise).then(function (v) {
        if (done) return; done = true; clearTimeout(t); res(v);
      }, function (e) {
        if (done) return; done = true; clearTimeout(t); rej(e);
      });
    });
  }

  /* Blob → base64 (data URL 접두사 제거). Filesystem 은 base64 문자열만 받는다. */
  function toBase64(blob) {
    return new Promise(function (res, rej) {
      try {
        var r = new FileReader();
        r.onload = function () {
          var s = String(r.result || '');
          var i = s.indexOf(',');
          if (i < 0) { rej(capError('base64-encode-failed', 'ENCODE')); return; }
          res(s.slice(i + 1));
        };
        r.onerror = function () { rej(capError('base64-encode-failed', 'ENCODE')); };
        r.readAsDataURL(blob);
      } catch (e) { rej(e); }
    });
  }

  function writeBase64(b64, path, directory) {
    return withTimeout(call('Filesystem', 'writeFile', {
      path: path,
      data: b64,
      directory: directory,
      recursive: true
    }), WRITE_TIMEOUT, 'Filesystem.writeFile(' + directory + ')').then(function (r) {
      if (!r || !r.uri) throw capError('write-no-uri:' + directory, 'WRITE');
      return { uri: r.uri, directory: directory };
    });
  }

  /* 결과 이미지 한 장을 캐시에 쓴다 → 공유 시트에 바로 쓸 수 있는 file:// URI */
  function writeImage(blob, name) {
    if (!isNative()) return Promise.reject(capError('not-native', 'NOT-NATIVE'));
    if (!blob) return Promise.reject(capError('empty-blob', 'BLOCK'));
    var safe = String(name || 'collage.jpg').replace(/[\\/:*?"<>|]/g, '_');
    return toBase64(blob).then(function (b64) {
      return writeBase64(b64, CACHE_FOLDER + '/' + safe, 'CACHE');
    }).then(function (r) { r.name = safe; return r; });
  }

  /* 보관용 사본 — 문서 폴더에 남긴다. 안 되는 기기(안드로이드 11+ 권한 정책 등)에서는 조용히 넘어간다. */
  function persistImage(blob, name) {
    if (!isNative()) return Promise.resolve(null);
    var safe = String(name || 'collage.jpg').replace(/[\\/:*?"<>|]/g, '_');
    return toBase64(blob).then(function (b64) {
      return writeBase64(b64, DOC_FOLDER + '/' + safe, 'DOCUMENTS');
    }).catch(function () { return null; });
  }

  /* 공유 시트 — file:// URI 목록을 그대로 넘긴다(2장 이상이면 ACTION_SEND_MULTIPLE). */
  function shareFiles(files, opts) {
    if (!isNative()) return Promise.reject(capError('not-native', 'NOT-NATIVE'));
    var list = (files || []).filter(function (u) { return typeof u === 'string' && u.indexOf('file:') === 0; });
    if (!list.length) return Promise.reject(capError('no-files', 'NO-FILES'));
    var o = opts || {};
    var payload = {
      title: o.title || '자동 콜라주',
      dialogTitle: o.dialogTitle || '자동 콜라주 보내기',
      files: list
    };
    if (o.text) payload.text = o.text;
    return withTimeout(call('Share', 'share', payload), SHARE_TIMEOUT, 'Share.share');
  }

  /* 공유 취소(Share 플러그인이 'Share canceled' 로 거절)인지 */
  function isShareCancel(err) {
    var m = (err && (err.message || err.error || '')) + '';
    return /cancel/i.test(m);
  }

  /* ── 갤러리 직접 저장 (SaveToGallery 플러그인) ─────────────────────────
   *  안드로이드 앱에는 MediaStore.Images 에 바로 insert 하는 커스텀 플러그인(SaveToGallery)이
   *  들어 있다. 공유 시트·카톡을 거치지 않고 Pictures/자동 콜라주 앨범에 저장한다.
   *  플러그인이 없는 옛 빌드에서는 hasGallery() 가 false(또는 호출이 실패) → 호출한 쪽이 공유로 물러난다. */
  function hasGallery() {
    if (!isNative() || platform() !== 'android') return false;
    var c = cap();
    var sawAvail = false, avail = false, sawPlugins = false, hasPlug = false, sawHeaders = false, hasHead = false;
    try {
      if (c && typeof c.isPluginAvailable === 'function') {
        sawAvail = true;
        avail = !!c.isPluginAvailable('SaveToGallery');
        if (avail) return true;
      }
    } catch (e) {}
    try {
      if (c && c.Plugins) { sawPlugins = true; hasPlug = !!c.Plugins.SaveToGallery; if (hasPlug) return true; }
    } catch (e) {}
    try {
      if (c && c.PluginHeaders && c.PluginHeaders.length) {
        sawHeaders = true;
        for (var i = 0; i < c.PluginHeaders.length; i++) {
          if (c.PluginHeaders[i] && c.PluginHeaders[i].name === 'SaveToGallery') { hasHead = true; break; }
        }
        if (hasHead) return true;
      }
    } catch (e) {}
    /* 어느 한 가지라도 '플러그인 목록을 실제로 봤는데 없다'고 말할 수 있으면 없다고 판정한다.
       (Capacitor 8 안드로이드 브리지는 isPluginAvailable 이 window.Capacitor.Plugins 에 키가 있는지로 판단하고,
        커스텀 등록 플러그인도 주입 JS(JSExport.getPluginJS)의 Plugins·PluginHeaders 에 들어간다.)
       판별 자체를 못 했으면(목록이 아직 없음) 시도해 보고, 실패하면 호출한 쪽이 공유로 물러난다. */
    if (sawHeaders || sawPlugins || sawAvail) return false;
    return true;
  }

  /* 갤러리 저장 경로 진단값 — 사용자에게 '이 앱 버전에는 기능이 없다'를 안내하는 판단 근거(2026-12-24). */
  function galleryDiag() {
    var c = cap();
    var names = [];
    try {
      if (c && c.PluginHeaders && c.PluginHeaders.length) {
        for (var i = 0; i < c.PluginHeaders.length; i++) if (c.PluginHeaders[i]) names.push(c.PluginHeaders[i].name);
      }
    } catch (e) {}
    var plugNames = [];
    try { if (c && c.Plugins) plugNames = Object.keys(c.Plugins); } catch (e) {}
    return {
      native: isNative(), platform: platform(),
      hasGallery: hasGallery(),
      isPluginAvailable: (function () { try { return c && typeof c.isPluginAvailable === 'function' ? !!c.isPluginAvailable('SaveToGallery') : null; } catch (e) { return null; } })(),
      inPlugins: plugNames.indexOf('SaveToGallery') >= 0,
      inHeaders: names.indexOf('SaveToGallery') >= 0,
      headers: names, plugins: plugNames
    };
  }

  function mimeOf(name) {
    var s = String(name || '').toLowerCase();
    if (/\.png$/.test(s)) return 'image/png';
    if (/\.webp$/.test(s)) return 'image/webp';
    return 'image/jpeg';
  }

  /* 결과 이미지 한 장을 갤러리(Pictures/자동 콜라주)에 바로 저장한다.
   *  name 은 갤러리·파일 관리자에 보이는 파일 이름(한글 가능). */
  function saveToGallery(blob, name) {
    if (!isNative()) return Promise.reject(capError('not-native', 'NOT-NATIVE'));
    if (!blob) return Promise.reject(capError('empty-blob', 'BLOCK'));
    if (!hasGallery()) return Promise.reject(capError('갤러리 저장 플러그인(SaveToGallery)이 없는 앱 버전입니다 — Play 스토어에서 업데이트해 주세요', 'NO-PLUGIN'));
    var safe = String(name || 'collage.jpg').replace(/[\\/:*?"<>|]/g, '_');
    var mime = blob.type || mimeOf(safe);
    return toBase64(blob).then(function (b64) {
      return withTimeout(call('SaveToGallery', 'saveImage', {
        data: b64,
        name: safe,
        mime: mime,
        album: GALLERY_ALBUM
      }), GALLERY_TIMEOUT, 'SaveToGallery.saveImage');
    }).then(function (r) {
      var o = r || {};
      return {
        uri: o.uri || '',
        name: o.name || safe,
        album: o.album || ('Pictures/' + GALLERY_ALBUM)
      };
    });
  }

  /* ── 앱 버전·Google Play 인앱 업데이트 (AppUpdate 플러그인) ────────────────
   *  안드로이드 앱(v1.2.8+)에는 Google Play In-App Updates 로 새 버전을 확인하는
   *  AppUpdate 플러그인이 들어 있고, 앱 시작·onResume 때 네이티브가 먼저 IMMEDIATE 업데이트
   *  화면을 띄운다. 옛 빌드에는 플러그인이 없으므로 hasAppUpdate() 로 걸러 쓴다. */
  function hasAppUpdate() {
    if (!isNative() || platform() !== 'android') return false;
    var c = cap();
    try { if (c && typeof c.isPluginAvailable === 'function' && c.isPluginAvailable('AppUpdate')) return true; } catch (e) {}
    try { if (c && c.Plugins && c.Plugins.AppUpdate) return true; } catch (e) {}
    try {
      if (c && c.PluginHeaders && c.PluginHeaders.length) {
        for (var i = 0; i < c.PluginHeaders.length; i++) {
          if (c.PluginHeaders[i] && c.PluginHeaders[i].name === 'AppUpdate') return true;
        }
      }
    } catch (e) {}
    return false;
  }

  var appVersionCache = null;
  /* 현재 앱 버전 → { versionName, versionCode, packageName } | null
   *  AppUpdate.getVersion(앱 1.2.8+) → 없으면 @capacitor/app 의 App.getInfo 로도 시도한다. */
  function getAppVersion(force) {
    if (!isNative()) return Promise.resolve(null);
    if (appVersionCache && !force) return Promise.resolve(appVersionCache);
    var fromUpdate = hasAppUpdate()
      ? call('AppUpdate', 'getVersion', {}).then(function (r) {
          if (r && r.versionName) return { versionName: String(r.versionName), versionCode: r.versionCode || 0, packageName: r.packageName || '' };
          return null;
        }).catch(function () { return null; })
      : Promise.resolve(null);
    return fromUpdate.then(function (v) {
      if (v) { appVersionCache = v; return v; }
      return call('App', 'getInfo', {}).then(function (r) {
        if (r && r.version) {
          var info = { versionName: String(r.version), versionCode: 0, packageName: String(r.id || '') };
          appVersionCache = info;
          return info;
        }
        return null;
      }).catch(function () { return null; });
    });
  }

  function checkAppUpdate() {
    if (!hasAppUpdate()) return Promise.resolve(null);
    return withTimeout(call('AppUpdate', 'checkForUpdate', {}), 15000, 'AppUpdate.checkForUpdate')
      .catch(function () { return null; });
  }

  /* IMMEDIATE 업데이트 플로우 시작 → { started: true|false, reason, ... } */
  function startAppUpdate() {
    if (!hasAppUpdate()) return Promise.resolve({ started: false, reason: 'NO_PLUGIN' });
    return withTimeout(call('AppUpdate', 'startUpdate', {}), 15000, 'AppUpdate.startUpdate')
      .catch(function (e) { return { started: false, reason: 'ERROR', message: (e && e.message) || String(e) }; });
  }

  win.CollageNative = {
    version: VERSION,
    galleryAlbum: 'Pictures/' + GALLERY_ALBUM,
    appId: 'io.github.kuring_a.collage',
    playUrl: 'https://play.google.com/store/apps/details?id=io.github.kuring_a.collage',
    isNative: isNative,
    platform: platform,
    hasGallery: hasGallery,
    galleryDiag: galleryDiag,
    saveToGallery: saveToGallery,
    writeImage: writeImage,
    persistImage: persistImage,
    shareFiles: shareFiles,
    isShareCancel: isShareCancel,
    hasAppUpdate: hasAppUpdate,
    getAppVersion: getAppVersion,
    checkAppUpdate: checkAppUpdate,
    startAppUpdate: startAppUpdate,
    trace: function () { return trace.slice(); }
  };
})(window);
