# 도장 사진 합치기 (dojang-cut)

태권도·합기도·유도 도장, 학원, 어린이집에서 **수련 사진 수백 장을 4컷·5컷 콜라주로 묶어 학부모 공지에 바로 올릴 수 있게** 만드는 웹 도구입니다.

- 배포 주소: <https://kuring-a.github.io/dojang-cut/>
- 회원가입·설치·결제 없음 (무료)
- **사진은 서버로 전송되지 않습니다.** 모든 합성은 이용자 브라우저(기기) 안에서만 처리됩니다.

## 페이지

| 경로 | 내용 |
|---|---|
| `/index.html` | 사진 합치기 도구 본체 |
| `/guide.html` | 도장·학원·어린이집 활용 가이드 (비율·해상도·ZIP 저장 팁·FAQ) |
| `/privacy.html` | 개인정보처리방침 |
| `/robots.txt`, `/sitemap.xml` | 검색 노출용 |
| `/og-image.png` | 공유 썸네일(Open Graph) |

## 도구 기능

- 여러 장 한 번에 선택(폴더 드래그 포함), 순서 변경·개별 삭제
- 한 판 장 수: 1 · 2 · 4 · 5 · 6 · 9 · 12
- 배치 모양: 다이나믹 / 자유 흩뿌리기 / 지그재그 / 반듯 격자
- 사진 프레임: 둥근 액자 · 폴라로이드 · 아치 창문 · 동그라미 · 우표 · 필름
- 판 크기: 1:1 · 4:5 · 9:16 · 16:9 및 가로×세로 직접 입력(400~3000px)
- 배경 12종, 스티커 강도 3단계, 여백·기울기 조절, 아래 문구(고딕·손글씨·명조)
- 전체 저장: 1장이면 PNG, 여러 장이면 ZIP(150장 단위 자동 분할) · 판 단위 '이 장만' 저장
- 설정 자동 기억(localStorage)

## 광고 자리 넣는 방법

`ad-slot` 클래스를 가진 `section` 이 광고 자리입니다. `index.html`(하단), `guide.html`(본문 중간), `privacy.html`(쿠키 고지 아래)에 하나씩 있습니다.

1. Google AdSense 광고 단위 코드(`<ins class="adsbygoogle" …>` + push 스크립트) 또는 Kakao AdFit 코드(`<ins class="kakao_ad_area" …>` + `ba.min.js`)를 해당 `section` 안의 `.ad-box` 에 붙여넣습니다.
2. 광고를 붙인 뒤에는 그 `section` 의 `class="ad-slot"` 을 `class="ad-slot is-filled"` 로 바꿉니다. 안내 문구와 점선 테두리가 사라집니다.
3. AdSense를 쓸 때는 사이트 `<head>` 에 소유 확인 스크립트를 넣고, `ads.txt` 를 저장소 루트에 추가합니다.

광고는 편집 캔버스·버튼을 가리지 않는 여백(하단/본문 사이)에만 배치되어 있습니다.

## 로컬에서 보기

```bash
python3 -m http.server 8080
# http://localhost:8080/
```

정적 파일만 있으므로 별도 빌드 과정이 없습니다. GitHub Pages는 `main` 브랜치 루트를 그대로 게시합니다(`.nojekyll` 포함).

## 구조

```
index.html      도구 본체 (인라인 CSS/JS, 외부 라이브러리 없음)
guide.html      활용 가이드
privacy.html    개인정보처리방침
robots.txt
sitemap.xml
og-image.png
.nojekyll
```

## 라이선스

개인·상업적 사용 모두 자유롭게 하되, 재배포 시 이 저장소를 참고로 남겨 주세요.
