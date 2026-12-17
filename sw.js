/* 자동 콜라주 서비스 워커 — 핵심 앱 파일(셸)만 캐시한다.
   · 사진 원본·썸네일·사용자 작업 데이터는 절대 캐시하지 않는다 (앱은 사진을 네트워크로 보내지 않고, blob:/data: 요청도 다루지 않는다).
   · 외부 출처 요청은 가로채지 않는다.
   · 캐시 버전은 VERSION 하나로 관리하고 활성화할 때 이전 ac-shell-* 캐시를 지운다. */
const VERSION = 'ac-shell-v1.4.2';  // 2026-12-17: AdSense 로더 스크립트·ads.txt 반영
const SHELL = [
  './', './index.html', './native-bridge.js', './about.html', './guide.html', './privacy.html', './terms.html',
  './manifest.json', './og-image.png', './icons/icon-192.png', './icons/icon-512.png',
  './vendor/fonts.css', './vendor/face-api/face-api.min.js',
  './vendor/face-api/weights/tiny_face_detector_model-weights_manifest.json',
  './vendor/face-api/weights/tiny_face_detector_model-shard1'
];
const SHELL_SET = new Set(SHELL.map(u => new URL(u, self.location.href).href));
const VENDOR_FONT_PREFIX = new URL('./vendor/fonts/', self.location.href).href;

self.addEventListener('install', event => {
  event.waitUntil(
    caches.open(VERSION)
      .then(cache => cache.addAll(SHELL.map(u => new Request(new URL(u, self.location.href).href, {cache: 'reload'}))))
      .then(() => self.skipWaiting())
  );
});

self.addEventListener('activate', event => {
  event.waitUntil(
    caches.keys()
      .then(keys => Promise.all(keys.filter(k => k.indexOf('ac-shell-') === 0 && k !== VERSION).map(k => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', event => {
  const req = event.request;
  if (req.method !== 'GET') return;
  let url;
  try { url = new URL(req.url); } catch (e) { return; }
  /* 외부 출처·blob·data 요청은 건드리지 않는다 (사진 데이터는 절대 캐시 대상이 아니다) */
  if (url.origin !== self.location.origin) return;
  if (url.protocol !== 'http:' && url.protocol !== 'https:') return;

  /* 1) 사전 캐시한 앱 셸: 캐시 우선, 없으면 네트워크 */
  if (SHELL_SET.has(url.href)) {
    event.respondWith(
      caches.match(req, {ignoreSearch: true}).then(hit => hit || fetch(req).then(resp => {
        if (resp && resp.ok) { const copy = resp.clone(); caches.open(VERSION).then(c => c.put(req, copy)); }
        return resp;
      }))
    );
    return;
  }
  /* 2) 자체 호스팅 글꼴(vendor/fonts/*.woff2)만 런타임 캐시 */
  if (url.href.indexOf(VENDOR_FONT_PREFIX) === 0) {
    event.respondWith(
      caches.match(req).then(hit => hit || fetch(req).then(resp => {
        if (resp && resp.ok) { const copy = resp.clone(); caches.open(VERSION).then(c => c.put(req, copy)); }
        return resp;
      }))
    );
    return;
  }
  /* 3) 페이지 이동(navigation): 네트워크 우선, 오프라인이면 캐시한 index로 폴백 */
  if (req.mode === 'navigate') {
    event.respondWith(
      fetch(req).catch(() => caches.match(new URL('./index.html', self.location.href).href))
    );
    return;
  }
  /* 그 밖의 요청은 캐시하지 않는다 (네트워크 그대로) */
});
