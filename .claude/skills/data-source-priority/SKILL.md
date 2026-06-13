---
name: data-source-priority
description: 주가·공시·뉴스 데이터 조회 시 사용할 API 우선순위 규칙. 트리거 예: "데이터 어디서 가져와?", "시세 조회 방법", "API 순서", "데이터 소스".
---

# 데이터 소스 우선순위

주가·ETF·공시·뉴스 데이터를 조회할 때 **반드시** 아래 순서를 따른다.

## 우선순위

| 순위 | 소스 | 용도 | 환경변수 |
|------|------|------|---------|
| 1순위 | **KRX — pykrx** | 시세·OHLCV·ETF 종가·거래량 | `KRX_ID`, `KRX_PW` |
| 2순위 | **DART API** | 공시·재무제표·사업보고서 | `DART_API_KEY` |
| 3순위 | **네이버 검색 API** | 뉴스·종목 검색·시황 텍스트 | `NAVER_CLIENT_ID`, `NAVER_CLIENT_SECRET` |
| 4순위 | **외부 웹 검색** | 위 3개에서 원하는 값을 얻지 못한 경우만 | WebSearch / WebFetch |

## pykrx 사용 규칙

```python
import os
from dotenv import load_dotenv
load_dotenv()  # .env 파일에서 KRX_ID, KRX_PW 자동 로드
from pykrx import stock
```

- 티커 형식: **앞자리 0 포함** (예: `0195R0`, `0193L0`, `005930`)
- 인코딩 오류 우회: 컬럼명 대신 **인덱스(iloc)** 또는 CSV 숫자 출력 방식 사용
- 컬럼 순서: `[0]=시가, [1]=고가, [2]=저가, [3]=종가, [4]=거래량, [5]=등락률`

## DART API 사용 규칙

```python
import os
DART_KEY = os.getenv('DART_API_KEY')
# requests로 opendart.fss.or.kr 직접 호출
```

## 네이버 검색 API 사용 규칙

```python
import os, requests
headers = {
    'X-Naver-Client-Id': os.getenv('NAVER_CLIENT_ID'),
    'X-Naver-Client-Secret': os.getenv('NAVER_CLIENT_SECRET'),
}
# https://openapi.naver.com/v1/search/news.json 등
```

## 주의

- 4순위(외부 웹)는 1~3순위 모두 실패했을 때만 사용한다.
- 웹 크롤링으로 얻은 데이터는 실거래 데이터와 다를 수 있으므로 반드시 출처를 명시한다.
