# 동네 AI 모의고사 — AI는 우리 동네 어디를 추천했을까

> 손님이 ChatGPT·네이버 AI 브리핑·구글 AI 개요 등 **AI 6곳에 이번 주 실제로 물은 추천 답변**으로 매주 새 회차를 자동 출제하는 6문제 모의고사. 문제지·OMR 답안지·빨간 펜 채점·성적통지표 형식. 부가 기능으로 우리 가게 **AI 노출 건강검진**과 지역·업종별 주간 정리 페이지 제공

- 서비스 주소: https://chadaeho.github.io/genrank-ai-checkup/ (모의고사) · `/check/` (AI 노출 건강검진) · `/r/` (지역·업종별 주간 정리)
- 데이터 출처: **GenRank.com** (API v2)
- GenRank.com 개발·영상 공모전 2027 개발 트랙 출품작

## 누가, 언제 쓰나

- 동네 주민·가게 사장님이 출퇴근길 1분, "요즘 AI는 우리 동네 어디를 추천하지?"가 궁금할 때 — 첫 화면에서 바로 1번 문제를 풂
- 풀다 보면 "AI마다 추천이 이렇게 다르구나", "AI가 이런 자료를 보고 답하는구나"를 알게 되고, 사장님은 성적표 아래에서 바로 우리 가게 검진으로 이어 감
- 다시 올 이유: 매주 GenRank.com 새 측정으로 **새 회차 자동 출제**(제51회 = 2026. 12. 20. 주), 내 기록·연속 응시 주 수, 다음 회차 캘린더 알림, 친구에게 문제 보내기

## 모의고사 문제 유형 (`scripts/build_quiz.py`)

| 유형 | 문제 예 | 쓰는 데이터 |
|---|---|---|
| 가장 많이 고른 곳 | "수성구 네일샵 추천해 줘"에 가장 많은 AI가 추천한 가게는? | `responses[].entities`(AI별 추천) |
| AI 답변 빈칸 | Claude가 답한 문장 "○○○: 범어동에 있으며…"의 빈칸에 들어갈 가게는? | `responses[].response_text` |
| 단 하나의 AI | 이 가게를 추천한 유일한 AI는? | `responses[].entities` |
| AI의 참고 자료 | 네이버 AI 탭이 이 질문에 답하며 가장 많이 인용한 자료는? | `responses[].citations` |
| 추천한 AI 수 | 이 가게를 추천한 AI는 6곳 중 몇 곳? | `responses[].entities`, `cells_4w` |
| 동네 대결 | 미용실 추천에서 AI 의견이 한 가게로 더 많이 모인 동네는? | 두 지역의 같은 업종 질문 |

- 75개 지역별 문제지 + 전국판, 같은 주·같은 지역이면 언제 만들어도 같은 문제(주차+지역을 씨앗으로 쓰는 난수)
- 정답 해설마다 근거 링크(GenRank.com 가게 `/e/`·질문 `/q/` 페이지), 측정 주차·방법론 버전, 그 동네·업종 주간 정리 페이지로 이동
- 성적통지표: 원점수·등급, 오답 노트, 성적표 이미지 저장, 공유, 다음 회차 알림(.ics), 우리 가게 검진으로 연결
- 응시 기록은 브라우저(localStorage)에만 저장, 서버 없음

## AI 노출 건강검진 (`/check/`, 부가 기능)

### 사용 방법

1. 지역 선택(시·도 또는 시·군·구)
2. 가게 이름 입력(자동완성) — 비워 두면 동네 업종 전체 총평
3. 업종 선택 → **검진 받기**
4. 결과통보서 확인 → 인쇄·PDF 저장 또는 결과 링크 공유

### 결과통보서 구성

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

## 첫 화면 하단 '이번 회차 출제 근거'(전국 소견)

- 모든 지역·업종 질문(이번 주 1,828개)을 합쳐 직접 센 값 — `scripts/build_pages.py`가 매일 첫 HTML에 넣음
- ① AI가 꼽은 가게 가운데 **AI 한 곳에만 나온 가게의 비율**(2026. 12. 20. 주 80.6%), 6곳 모두가 꼽은 가게 비율(0.24%)과 분포
- ② **AI별로 가장 자주 인용한 자료**(예: 네이버 AI 탭 → 네이버 지도·플레이스 95%, ChatGPT → 당근 58%) — 처방전이 '우리 가게를 빠뜨린 AI가 보는 자료'부터 고르는 근거

## 지역·업종별 고정 주소(정적 페이지)

- `/r/` 지역 목록 → `/r/{지역}/` 업종 목록 → `/r/{지역}/{업종}/` 이번 주 AI가 꼽은 가게·인용 자료·소견
- 스크립트 없이 첫 HTML에 내용이 들어 있음(검색엔진 색인용), 페이지마다 제목·설명·공유 그림·`canonical`·구조화 데이터(schema.org Dataset), `sitemap.xml`·`robots.txt`
- 새 측정이 들어오면 워크플로가 자동으로 다시 만듦

### 검진 판정 기준(서비스 자체 기준)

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
scripts/build_quiz.py  ──▶  docs/data/quiz/{지역}.json, all.json (주간 모의고사)  ──▶  docs/quiz.js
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
python scripts/build_quiz.py      # 이번 주 모의고사 출제(API 호출 없음)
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
