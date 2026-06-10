---
name: data-verify
description: stockprompt가 DART/KRX/네이버 에서 데이터를 제대로 가져오는지·캐시 무결성·환경 설정을 진단한다. ticker를 주면 그 종목의 데이터 완성도까지 검사. 트리거 예: "데이터 검증", "<티커> 데이터 확인", "데이터 헬스체크", "stockprompt 정상 동작?", "DART 연결 확인", "KRX 연결 확인", "네이버 API 연동 확인", "네이버 뉴스 연결 확인".
---

# 데이터 무결성·연결 진단 워크플로

stockprompt의 데이터 수집 파이프라인이 정상 동작하는지 확인한다. 새 친구가 설치 후 첫 검증, 또는 분석 결과가 이상할 때 데이터 자체가 문제인지 확인하는 용도.

## 필수 동작 (한 흐름)

사용자 요청에 따라 다음 중 하나 또는 둘 다 실행:

### A) 시스템 전반 진단 (ticker 없이)

사용자: "데이터 검증", "stockprompt 정상 동작 하는지 봐줘"

```bash
sp diag
```

이 명령은 다음을 자동 점검:
- `.env` 파일 존재 + `DART_API_KEY` 설정 여부
- `KRX_ID/PW` 설정 여부 (선택)
- `NAVER_CLIENT_ID/SECRET` 설정 여부 (선택, 뉴스 분석용)
- SQLite DB 연결 + tickers·financials row count
- Parquet 캐시 디렉토리 + 종목 수
- **DART API 연결** (005930 corp_code 조회로 실연결 검증)
- **KRX OHLCV 비로그인 호출** (005930 최근 10일)
- **NAVER 뉴스 API 연결** ('삼성전자' 1건 검색으로 실연결 검증)

### B) 특정 종목 데이터 완성도

사용자: "삼성전자 데이터 확인", "005930 캐시 검증"

```bash
sp diag <ticker>
```

→ A의 모든 시스템 항목 + 그 종목의:
- 종목 마스터 (이름·시장·corp_code)
- prices (행수, 기간, 며칠 전 데이터인지 — 7일 이상이면 "오래됨")
- financials 연차 수 (사업보고서 11011, 2년 미만이면 밸류에이션 어려움)
- shares_outstanding 행수
- filings 공시 건수와 최신 일자

### 빠른 모드 (네트워크 안 건드림)

사용자: "빠르게만", "오프라인 검증":

```bash
sp diag [<ticker>] --skip-network
```

→ DART/KRX 외부 호출 생략. 캐시·환경 설정만 점검.

## 결과 해석 후 사용자에게 응답

`sp diag` 출력 (Rich 테이블)을 받으면:

1. **출력을 사용자에게 그대로 보여주되**, 핵심 발견을 본인 말로 1-2문장 요약
2. **누락·실패 항목이 있으면** 어떻게 해결하는지 구체적 명령어 제안:
   - `DART_API_KEY 누락` → "https://opendart.fss.or.kr/ 에서 발급 후 .env에 입력"
   - `종목 마스터 없음` → "`sp fetch all <ticker>` 실행하세요"
   - `prices 오래됨` → "`sp fetch prices <ticker>` 으로 최신화"
   - `financials 1개 연차만` → "`sp fetch financials <ticker> --year <과거연도>` 추가"
   - `DART API 연결 실패` → DART_API_KEY 오타 또는 일일 한도 초과 의심
   - `KRX OHLCV 실패` → 인터넷 연결 또는 KRX 점검 시간 (장마감 후 ~30분간 종종)

3. **모두 정상이면** "✓ 모든 항목 정상 — 분석 가능" 한 줄 + sp diag 정확히 무엇을 확인했는지 항목별로 1줄 정리

## 옵션 요약

- `<ticker>` (선택) — 종목 6자리 코드. 생략 시 시스템만.
- `--skip-network` — DART/KRX 외부 호출 생략 (오프라인 빠른 체크)

## 절대 하지 말 것

- ❌ `sp diag` 실행 없이 본인 추측으로 진단
- ❌ 출력 텍스트를 무시하고 일반론으로 답하기
- ❌ 종목 미지정 시 "어떤 종목 진단할까요?" 묻기 — 시스템 진단도 충분히 유용한 응답

## 빠른 호출 예

```
사용자: "데이터 가져오기 잘 되는지 확인해줘"
skill:
  1) sp diag 실행
  2) 출력 결과 사용자에게 표시
  3) "전체 정상" 또는 "DART_API_KEY 누락 → 발급 안내" 요약
```

```
사용자: "삼성전기 데이터 제대로 받았어?"
skill:
  1) sp diag 009150 실행
  2) 출력 결과 표시
  3) "5년 재무 + 가격 최신 — 밸류에이션 가능" 요약
```
