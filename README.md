# AI 노출 건강검진 — 우리 가게는 AI 눈에 보일까

> 손님이 AI에게 "수성구 카페 추천해 줘"라고 물을 때 우리 가게가 나오는지 진단하고, AI가 어떤 자료를 보고 추천하는지 **건강검진 결과통보서** 형식으로 알려 주는 웹 서비스

- 서비스 주소: https://chadaeho.github.io/genrank-ai-checkup/
- 데이터 출처: **GenRank.com** (API v2)
- GenRank.com 개발·영상 공모전 2027 개발 트랙 출품작

## 왜 만들었나

- 동네 가게를 찾는 경로가 지도 검색에서 AI 답변으로 넓어지는 중
- 사장님은 AI가 우리 가게를 추천하는지, 왜 추천하지 않는지 확인할 방법이 없음
- GenRank.com은 지역별 생활 업종 질문("○○구 카페 추천해 줘")을 6개 AI에 매주 묻고 답변·인용 출처를 기록함
- 이 기록을 사장님 눈높이의 **검진표·처방전**으로 바꾸는 것이 이 서비스의 목표

## 사용 방법

1. 지역 선택(시·도 또는 시·군·구)
2. 가게 이름 입력(자동완성) — 비워 두면 동네 업종 전체 총평
3. 업종 선택 → **검진 받기**
4. 결과통보서 확인 → 인쇄·PDF 저장 또는 결과 링크 공유

## 결과통보서 구성

| 항목 | 내용 | 사용 데이터 |
|---|---|---|
| ① 수검자 정보 | 가게·지역·업종·실제 검진 질문·검사 AI | `question`, `models` |
| ② 이름 확인·종합판정 | 이름이 정확히 맞지 않으면 비슷한 이름 후보부터 확인 → 정상 / 정상(경계) / 요주의 / 재검 필요 / 미검출, 추천한 AI와 그 답변 속 순서를 먼저 안내 | `entities`, `responses[].entities`, `cells_4w` |
| ③ AI별 검사 결과 | AI별 이번 주 답변 속 순서, 최근 4주 추천 횟수, 이번 주 가장 많은 AI가 꼽은 가게와 비교 | `responses`, `cells_4w` |
| ④ AI가 남긴 소견 | 이번 주 답변 원문 중 가게 이름 전체가 그대로 나온 문장만 발췌(여러 가게가 섞인 문장 제외) | `responses[].response_text` |
| ⑤ AI가 참고한 자료 | 같은 질문에 AI들이 인용한 출처(네이버 플레이스·블로그·당근 등) | `responses[].citations` |
| ⑥ 이번 주 AI가 꼽은 가게 | 꼽은 AI 수가 많은 차례의 이웃 가게 목록(번호·순위 표시 없음), 누르면 그 가게 검진 | `responses`, `cells_4w`, `entities` |
| ⑦ 처방전 | 인용 출처와 놓친 AI를 근거로 고른 실행 안내(근거 문구 함께 표시) + 화면에서 바로 이어 하는 도구: 네이버·카카오·구글 지도에서 우리 가게 찾기, 스마트플레이스·구글 비즈니스 프로필·당근 비즈프로필 바로가기, 후기 부탁 문구 복사, '동네+업종+강점' 소개 문구 만들기 | ⑤·③ 결과 |
| ⑧ 재검 안내 | 다음 측정 주차와 재검 날짜, 캘린더 일정 파일(.ics), 결과 주소 복사 | `week_start` |

- 각 항목 옆에 그 데이터가 나온 **GenRank.com 원자료 링크**: 질문 페이지(`/ko-kr/q/{질문}`), 업종·지역 페이지(`/ko-kr/c/{업종}/r/{지역}`), 가게 페이지(`/ko-kr/e/{가게}`, API `entities[].slug`)

## 첫 화면 '이번 주 전국 검진 소견'

- 모든 지역·업종 질문(이번 주 1,828개)을 합쳐 직접 센 값 — `scripts/build_pages.py`가 매일 첫 HTML에 넣음
- ① AI가 꼽은 가게 가운데 **AI 한 곳에만 나온 가게의 비율**(2026. 12. 20. 주 80.6%), 6곳 모두가 꼽은 가게 비율(0.24%)과 분포
- ② **AI별로 가장 자주 인용한 자료**(예: 네이버 AI 탭 → 네이버 지도·플레이스 95%, ChatGPT → 당근 58%) — 처방전이 '우리 가게를 빠뜨린 AI가 보는 자료'부터 고르는 근거

## 지역·업종별 고정 주소(정적 페이지)

- `/r/` 지역 목록 → `/r/{지역}/` 업종 목록 → `/r/{지역}/{업종}/` 이번 주 AI가 꼽은 가게·인용 자료·소견
- 스크립트 없이 첫 HTML에 내용이 들어 있음(검색엔진 색인용), 페이지마다 제목·설명·공유 그림·`canonical`·구조화 데이터(schema.org Dataset), `sitemap.xml`·`robots.txt`
- 새 측정이 들어오면 워크플로가 자동으로 다시 만듦

### 판정 기준(서비스 자체 기준)

- 정상: 이번 주 측정 AI의 절반 이상이 추천
- 정상(경계): 2곳 이상 추천
- 요주의: 1곳 추천
- 재검 필요: 이번 주 추천 없음, 최근 4주 언급 있음
- 미검출: 최근 4주 언급 없음
- GenRank.com 점수를 다시 가중하거나 새 순위를 만들지 않음 — 추천한 AI 수와 최근 4주 추천 횟수를 그대로 셈, 화면에 순위 번호를 매기지 않음

## 구조

```
GitHub Actions (매일)            GitHub Pages (정적)
scripts/fetch.py  ──JSON──▶  docs/data/r/{지역}/{업종}.json  ──▶  docs/app.js (브라우저)
scripts/build_pages.py ──▶  docs/r/**/index.html, docs/index.html 소견, sitemap.xml
   │  Authorization: Bearer (Secret)
   ▼
GenRank.com API v2
  GET /models, /methodology                                  (측정 AI·방법론 표기)
  GET /regions                                               (지역별 측정 업종)
  GET /questions/results?slugs={업종}--{지역},…&region_id=…   (지역별 일괄 조회)
```

- **API 키 보호**: 키는 GitHub Secret `GENRANK_API_KEY`에만 저장, 저장소·브라우저에 노출 없음(API 문서의 서버 전용 호출 원칙 준수)
- **한도 관리**: 하루 예산 = 월 남은 한도 ÷ 이번 달 남은 날수(일 한도·예비분 이내, 오늘 쓴 양은 일 카운터로 셈), 지역 단위 일괄 조회, 측정 시각(`measured_at`) 기준 `updated_since`로 바뀐 질문만 수신(오래된 응답이면 기준 유지), 일·월 남은 한도(`X-Quota-Remaining`, `X-Quota-Month-Remaining`)가 여유분 아래면 멈춘 뒤 다음 실행에서 이어 받음
- **빈 결과·오류 안내**: 측정 자료가 없는 지역·업종, 자료 불러오기 실패(다시 불러오기 버튼), 가게 이름 목록 실패, 주소의 지역 오류를 화면에 안내
- **장애 대응**: 네트워크 오류·5xx 재시도, 지역 하나가 실패해도 다음 지역 진행, 지역마다 색인 저장, Secret이 없으면 수집 단계 건너뜀
- **캐싱**: 화면에 필요한 필드만 남긴 정적 JSON(인용은 도메인·유형만 저장) — 방문자가 늘어도 API 호출 수 불변
- **수집 범위**: 생활 밀착 업종 32종 × 측정 지역(지역 지수가 있는 시·도, 시·군·구) — 지수 전체가 아닌 검진에 필요한 질문만 수집
- 프레임워크·빌드 없는 순수 HTML/CSS/JS, 모바일 대응, 인쇄용 A4 스타일

## 로컬 실행

```bash
export GENRANK_API_KEY=...        # 본인 키
GENRANK_ONLY=daegu-suseong python scripts/fetch.py
python scripts/build_pages.py     # 정적 페이지·소견·sitemap 생성(API 호출 없음)
cd docs && python -m http.server 8000
```

## 사용한 도구와 출처

- 데이터: GenRank.com API v2 — 화면과 결과통보서에 "출처: GenRank.com" 표기
- AI 코딩 도구: Claude(Anthropic) — 기획 정리, 코드 작성(`scripts/fetch.py`, `docs/*`), 문구 작성에 사용
- 글꼴: Pretendard(SIL OFL 1.1, jsDelivr CDN), Noto Serif KR(SIL OFL 1.1, Google Fonts)
- 외부 라이브러리: 없음

## 한계

- GenRank.com이 측정하는 지역·업종 조합만 검진 가능
- 판정·처방은 측정 데이터를 풀어 쓴 일반 안내이며 GenRank.com의 공식 지수·순위나 보증이 아님
- AI 답변은 주마다 달라질 수 있어 매주 재검 권장

## 라이선스

- 코드: MIT
- `docs/data/`의 데이터: GenRank.com 소유, GenRank.com API 이용약관에 따름 (Source: GenRank.com)
