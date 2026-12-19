/* 자동 콜라주 서비스 워커 — 핵심 앱 파일(셸)만 캐시한다.
   · 사진 원본·썸네일·사용자 작업 데이터는 절대 캐시하지 않는다 (앱은 사진을 네트워크로 보내지 않고, blob:/data: 요청도 다루지 않는다).
   · 외부 출처 요청은 가로채지 않는다.
   · 캐시 버전은 VERSION 하나로 관리하고 활성화할 때 이전 ac-shell-* 캐시를 지운다. */
const VERSION = 'ac-shell-v1.5.3';  // 2026-12-19: 저장 속도 — Worker 인코딩(OffscreenCanvas.convertToBlob)·판 파이프라인·고정 300ms 제거·배경 캐시층 · 확대/축소 0.5~3배+시트 −/＋ · 인물 중심 크롭 개선(정수리 여유~어깨) · 칸 바꾸기=자리 맞바꾸기 · v1.2.3
const SHELL = [
  './', './index.html', './native-bridge.js', './about.html', './guide.html', './privacy.html', './terms.html',
  './manifest.json', './og-image.png', './icons/icon-192.png', './icons/icon-512.png',
  './vendor/fonts.css', './vendor/face-api/face-api.min.js',
  './vendor/face-api/weights/tiny_face_detector_model-weights_manifest.json',
  './vendor/face-api/weights/tiny_face_detector_model-shard1'
];
const SHELL_SET = new Set(SHELL.map(u => new URL(u, self.location.href).href));
const VENDOR_FONT_PREFIX = new URL('./vendor/fonts/', self.location.href).href;
const VENDOR_HEIC_PREFIX = new URL('./vendor/heic/', self.location.href).href;

/* 리다이렉트를 거친 응답은 브라우저가 페이지 이동(navigation)에 그대로 쓸 수 없다(ERR_FAILED).
   본문을 다시 읽어 '리다이렉트됨' 표시가 없는 새 응답으로 바꿔 준다. */
async function withoutRedirect(res) {
  if (!res || !res.redirected) return res;
  try {
    const body = await res.blob();
    const status = (res.status === 200 || res.status === 304) ? res.status : 200;
    return new Response(body, {status: status, statusText: res.statusText || 'OK', headers: res.headers});
  } catch (e) {
    return res;
  }
}

/* '/index.html'나 '.../x.html'로 끝나는 주소는 깔끔한 주소('/' , '/x')로 바꾼다.
   Cloudflare Pages는 '*.html' 주소에 308(확장자 없는 주소)을 주므로, 애초에 리다이렉트가 생기지 않게 한다. */
function prettyUrl(u) {
  if (/\/$/.test(u.pathname)) return null;
  if (/\/index\.html$/.test(u.pathname)) return u.origin + u.pathname.slice(0, -'index.html'.length) + u.search;
  if (/\.html$/.test(u.pathname)) return u.origin + u.pathname.slice(0, -'.html'.length) + u.search;
  return null;
}

function cacheFallback() {
  return caches.match(new URL('./index.html', self.location.href).href);
}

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

  /* 1) 사전 캐시한 앱 셸: 캐시 우선, 없으면 네트워크 (리다이렉트 응답은 재구성해서 돌려준다) */
  if (SHELL_SET.has(url.href)) {
    const netFetch = () => (req.mode === 'navigate'
      ? fetch(url.href, {credentials: 'same-origin', redirect: 'follow'})
      : fetch(req));
    event.respondWith(
      caches.match(req, {ignoreSearch: true})
        .then(hit => hit || netFetch().then(resp => {
          if (resp && resp.ok) { const copy = resp.clone(); caches.open(VERSION).then(c => c.put(req, copy)); }
          return resp;
        }))
        .then(withoutRedirect)
    );
    return;
  }
  /* 2) 자체 호스팅 글꼴·HEIC 변환기(vendor/heic/heic2any.min.js)만 런타임 캐시.
     HEIC 변환기는 아이폰 사진을 넣을 때만 내려받으므로, 한 번 받은 뒤에는 오프라인에서도 다시 쓰게 둔다. */
  if (url.href.indexOf(VENDOR_FONT_PREFIX) === 0 || url.href.indexOf(VENDOR_HEIC_PREFIX) === 0) {
    event.respondWith(
      caches.match(req).then(hit => hit || fetch(req).then(resp => {
        if (resp && resp.ok) { const copy = resp.clone(); caches.open(VERSION).then(c => c.put(req, copy)); }
        return resp;
      }))
    );
    return;
  }
  /* 3) 페이지 이동(navigation): 네트워크 우선, 오프라인이면 캐시한 index로 폴백.
     '*.html' 이동은 확장자 없는 주소로 정규화해 308을 피하고, 그래도 리다이렉트가 오면 응답을 재구성한다. */
  if (req.mode === 'navigate') {
    event.respondWith((async () => {
      let res;
      try {
        if (req.method === 'GET') {
          const pretty = prettyUrl(url) || req.url;
          res = await fetch(pretty, {credentials: 'same-origin', redirect: 'follow'});
        } else {
          res = await fetch(req);
        }
      } catch (e) {
        return (await cacheFallback()) || Response.error();
      }
      return withoutRedirect(res);
    })());
    return;
  }
  /* 그 밖의 요청은 캐시하지 않는다 (네트워크 그대로) */
});
