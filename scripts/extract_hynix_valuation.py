"""SK하이닉스(000660) 밸류에이션 분석용 데이터 추출 스크립트."""
import sys, json
sys.stdout.reconfigure(encoding="utf-8")

import pandas as pd
from datetime import date
from stockprompt.domain import financials as fin
from stockprompt.services import analysis
from stockprompt.services.valuation import dcf as dcf_mod, multiples as mult_mod
from stockprompt.storage import cache
from stockprompt.storage.db import connection

TICKER = "000660"
YEARS = list(range(2021, 2026))

print("=" * 60)
print("SK하이닉스(000660) 밸류에이션 데이터 추출")
print("=" * 60)

# 1) 기본 정보
with connection() as conn:
    meta = conn.execute("SELECT name, market, corp_code FROM tickers WHERE ticker = ?", (TICKER,)).fetchone()
    if meta:
        print(f"\n[기본정보] 종목명: {meta['name']}, 시장: {meta['market']}, DART코드: {meta['corp_code']}")

# 2) 주가 정보
prices_df = cache.load("prices", TICKER)
if prices_df is not None and not prices_df.empty:
    latest = prices_df.tail(1)
    print(f"\n[최근 주가]")
    print(f"  날짜: {latest.index[0].strftime('%Y-%m-%d')}")
    print(f"  종가: {int(latest['close'].iloc[0]):,}원")
    print(f"  거래량: {int(latest['volume'].iloc[0]):,}")
    print(f"  캐시 기간: {prices_df.index.min().strftime('%Y-%m-%d')} ~ {prices_df.index.max().strftime('%Y-%m-%d')}")
    print(f"  총 데이터: {len(prices_df)}건")

    # 52주 최고/최저
    one_year_ago = prices_df.index.max() - pd.Timedelta(days=365)
    recent_1y = prices_df.loc[one_year_ago:]
    if not recent_1y.empty:
        print(f"  52주 최고: {int(recent_1y['high'].max()):,}원")
        print(f"  52주 최저: {int(recent_1y['low'].min()):,}원")

# 3) 연도별 재무제표 핵심 지표
print(f"\n[연도별 핵심 재무 데이터 (연결기준)]")
print(f"{'연도':>6} {'매출액':>15} {'영업이익':>15} {'순이익':>15} {'자산총계':>15} {'부채총계':>15} {'자본총계':>15}")
print("-" * 100)
for y in YEARS:
    f = fin.load(TICKER, y, "FY", "CFS")
    rev = f.revenue
    op = f.operating_income
    ni = f.net_income
    ta = f.total_assets
    tl = f.total_liabilities
    eq = f.equity
    def fmt(v):
        if v is None:
            return "N/A"
        return f"{v/1e8:>12,.0f}억"
    print(f"{y:>6} {fmt(rev)} {fmt(op)} {fmt(ni)} {fmt(ta)} {fmt(tl)} {fmt(eq)}")

# 4) 현금흐름
print(f"\n[현금흐름표]")
print(f"{'연도':>6} {'CFO':>15} {'CFI':>15} {'CFF':>15} {'FCF(CFO+CFI)':>15} {'현금':>15}")
print("-" * 85)
for y in YEARS:
    f = fin.load(TICKER, y, "FY", "CFS")
    cfo = f.cfo
    cfi = f.cfi
    cff = f.cff
    cash = f.cash
    fcf = (cfo or 0) + (cfi or 0) if cfo is not None else None
    def fmt(v):
        if v is None:
            return "N/A"
        return f"{v/1e8:>12,.0f}억"
    print(f"{y:>6} {fmt(cfo)} {fmt(cfi)} {fmt(cff)} {fmt(fcf)} {fmt(cash)}")

# 5) 재무비율
print(f"\n[재무비율]")
try:
    ratios_df = analysis.ratios_series(TICKER, YEARS, fs_div="CFS")
    print(ratios_df.to_string())
except Exception as e:
    print(f"  재무비율 계산 에러: {e}")

# 6) 성장률
print(f"\n[성장률 분석]")
try:
    growth_df = analysis.growth(TICKER, YEARS, fs_div="CFS")
    print(growth_df.to_string())
except Exception as e:
    print(f"  성장률 계산 에러: {e}")

# 7) 발행주식수
print(f"\n[발행주식수]")
shares_common = fin.latest_shares(TICKER, "보통주")
shares_total = fin.latest_shares(TICKER, "합계")
print(f"  보통주: {int(shares_common):,}주" if shares_common else "  보통주: N/A")
print(f"  합계: {int(shares_total):,}주" if shares_total else "  합계: N/A")

# 8) Multiples Snapshot
print(f"\n[멀티플 스냅샷]")
try:
    snap = mult_mod.snapshot(TICKER)
    for k, v in snap.to_dict().items():
        if v is not None and isinstance(v, float):
            if "per" in k or "pbr" in k or "psr" in k or "ev_ebit" in k:
                print(f"  {k}: {v:.2f}x")
            elif "price" in k or "market_cap" in k or "revenue" in k or "net" in k or "operating" in k or "equity" in k or "shares" in k:
                print(f"  {k}: {v:,.0f}")
            else:
                print(f"  {k}: {v}")
        else:
            print(f"  {k}: {v}")
except Exception as e:
    print(f"  멀티플 계산 에러: {e}")

# 9) 히스토리컬 밴드
print(f"\n[히스토리컬 멀티플 밴드]")
try:
    band = mult_mod.historical_band(TICKER, YEARS)
    print(band.to_string())
except Exception as e:
    print(f"  밴드 계산 에러: {e}")

# 10) DCF 밸류에이션
print(f"\n[DCF 밸류에이션]")
try:
    dcf_result = dcf_mod.value(TICKER, YEARS)
    s = dcf_result.summary()
    print(f"  적정주가: {s['fair_price']:,.0f}원")
    print(f"  현재주가: {s['current_price']:,.0f}원" if s['current_price'] else "  현재주가: N/A")
    print(f"  상승여력: {s['upside']:.1%}" if s['upside'] else "  상승여력: N/A")
    print(f"  기업가치: {s['enterprise_value']/1e8:,.0f}억원")
    print(f"  자기자본가치: {s['equity_value']/1e8:,.0f}억원")
    print(f"  WACC: {s['wacc']:.1%}")
    print(f"  터미널 성장률: {s['g_terminal']:.1%}")
    print(f"  예측 성장률: {s['g_projection']:.1%}" if s.get('g_projection') else "  예측 성장률: N/A")
    print(f"  터미널가치 비중: {s['terminal_pv_share']:.1%}" if s['terminal_pv_share'] else "  터미널가치 비중: N/A")
    print(f"\n  Base FCF: {dcf_result.base_fcf/1e8:,.0f}억원")
    print(f"  예측 FCF: {[f'{v/1e8:,.0f}억' for v in dcf_result.projected_fcf]}")
    print(f"  할인 FCF: {[f'{v/1e8:,.0f}억' for v in dcf_result.discounted_fcf]}")
except Exception as e:
    print(f"  DCF 계산 에러: {e}")

# 11) DCF 민감도 분석
print(f"\n[DCF 민감도 분석 (적정주가)]")
try:
    sens = dcf_mod.sensitivity(TICKER, YEARS)
    print(sens.to_string())
except Exception as e:
    print(f"  민감도 분석 에러: {e}")

# 12) 주가 추이 요약
if prices_df is not None and not prices_df.empty:
    print(f"\n[주가 추이 요약]")
    for y in YEARS:
        yp = prices_df.loc[f"{y}-01-01":f"{y}-12-31"]
        if yp.empty:
            continue
        print(f"  {y}년: 시작 {int(yp['close'].iloc[0]):,}원 → 종료 {int(yp['close'].iloc[-1]):,}원 "
              f"| 최고 {int(yp['high'].max()):,}원 | 최저 {int(yp['low'].min()):,}원 "
              f"| YTD {(yp['close'].iloc[-1] / yp['close'].iloc[0] - 1):.1%}")

import pandas as pd
print("\n\n=== 데이터 추출 완료 ===")
