"""변동성 비교 리포트 — 여러 종목의 일자별 변동성 지수를 표준화해 비교.

지표 (모두 % 단위로 표준화 → 가격대 다른 종목끼리 비교 가능):
  - TR%       일중 진폭(True Range) ÷ 전일종가. 갭 포함 그날 변동폭
  - ATR%      14일 평균 TR ÷ 종가. 노이즈 제거한 표준 변동성 (비교/손절폭 기준)
  - Parkinson 고저 기반 일중 변동성 = sqrt(ln(고/저)^2 / (4 ln2))
  - HV20      20일 일수익률 표준편차 × sqrt(252). 연율화 역사적변동성
  - ATR z     해당 종목 전체기간 ATR% 평균 대비 z-score(시그마)

산출물: CSV + 한국 컬러스킴(상승=빨강/하락=파랑) HTML(ATR%·HV20 추이 SVG 차트 포함).

사용:
  .venv/bin/python scripts/volatility_compare.py 005930 000660
  .venv/bin/python scripts/volatility_compare.py 005930,000660 --days 44 --out reports/vol
"""

from __future__ import annotations

import argparse
import datetime as dt

import numpy as np
import pandas as pd

from stockprompt.adapters import krx as krx_mod
from stockprompt.config import settings
from stockprompt.services import ingest

COLORS = ["#d62728", "#1f77b4", "#2ca02c", "#9467bd", "#ff7f0e", "#17becf"]
UP, DOWN = "#d62728", "#1f77b4"  # 한국 컬러: 상승=빨강, 하락=파랑


def _ensure_prices(ticker: str, days: int) -> pd.DataFrame:
    """parquet 캐시를 읽되, 없거나 마지막 날짜가 오래됐으면 자동 페치."""
    path = settings.prices_cache_dir / f"{ticker}.parquet"
    if not path.exists():
        ingest.ingest_prices(ticker, start=None, end=None, years_back=1)
    df = pd.read_parquet(path).sort_values("date").reset_index(drop=True)
    # lookback(ATR14·HV20) 여유분 포함해 days+30행 확보 안 되면 페치 한 번 더
    if len(df) < days + 30:
        ingest.ingest_prices(ticker, start=None, end=None, years_back=2)
        df = pd.read_parquet(path).sort_values("date").reset_index(drop=True)
    return df


def metrics(ticker: str, days: int) -> tuple[pd.DataFrame, str]:
    name = krx_mod.ticker_name(ticker) or ticker
    df = _ensure_prices(ticker, days)
    prev = df["close"].shift(1)
    tr = np.maximum(
        df["high"] - df["low"],
        np.maximum((df["high"] - prev).abs(), (df["low"] - prev).abs()),
    )
    df["종목"] = name
    df["일수익률"] = df["close"].pct_change() * 100
    df["TR%"] = tr / prev * 100
    df["ATR%"] = tr.rolling(14).mean() / df["close"] * 100
    df["Parkinson"] = np.sqrt((np.log(df["high"] / df["low"]) ** 2) / (4 * np.log(2))) * 100
    df["HV20"] = df["close"].pct_change().rolling(20).std() * np.sqrt(252) * 100
    mu, sd = df["ATR%"].mean(), df["ATR%"].std()
    df["ATR_z"] = (df["ATR%"] - mu) / sd
    cols = ["date", "종목", "close", "일수익률", "TR%", "ATR%", "Parkinson", "HV20", "ATR_z"]
    return df.tail(days)[cols].reset_index(drop=True), name


def _svg_chart(dates: list[str], series: list[tuple[str, str, list[float]]],
               title: str, ylabel: str, fmt: str) -> str:
    W, H = 900, 300
    ml, mr, mt, mb = 52, 130, 30, 46
    pw, ph = W - ml - mr, H - mt - mb
    allv = [v for _, _, vals in series for v in vals]
    ymin, ymax = min(allv), max(allv)
    pad = (ymax - ymin) * 0.1 or 1
    ymin -= pad
    ymax += pad
    n = max(len(dates) - 1, 1)

    def X(i: int) -> float:
        return ml + pw * i / n

    def Y(v: float) -> float:
        return mt + ph * (1 - (v - ymin) / (ymax - ymin))

    p = [f'<svg viewBox="0 0 {W} {H}" width="100%" style="max-width:920px">']
    p.append(f'<text x="{ml}" y="18" font-size="14" font-weight="700" fill="#2c3e50">{title}</text>')
    for g in range(5):
        v = ymin + (ymax - ymin) * g / 4
        y = Y(v)
        p.append(f'<line x1="{ml}" y1="{y:.1f}" x2="{ml + pw}" y2="{y:.1f}" stroke="#eee"/>')
        p.append(f'<text x="{ml - 8}" y="{y + 4:.1f}" font-size="10" fill="#999" '
                 f'text-anchor="end">{fmt.format(v)}</text>')
    p.append(f'<text x="14" y="{mt + ph / 2}" font-size="11" fill="#666" '
             f'transform="rotate(-90 14 {mt + ph / 2})" text-anchor="middle">{ylabel}</text>')
    step = max(len(dates) // 7, 1)
    for i in range(0, len(dates), step):
        p.append(f'<text x="{X(i):.1f}" y="{mt + ph + 16}" font-size="9" fill="#999" '
                 f'text-anchor="middle">{dates[i][5:]}</text>')
    ly = mt + 8
    for name, color, vals in series:
        pts = " ".join(f"{X(i):.1f},{Y(v):.1f}" for i, v in enumerate(vals))
        p.append(f'<polyline points="{pts}" fill="none" stroke="{color}" stroke-width="2"/>')
        p.append(f'<rect x="{ml + pw + 14}" y="{ly}" width="14" height="3" fill="{color}"/>')
        p.append(f'<text x="{ml + pw + 32}" y="{ly + 5}" font-size="11" fill="#333">{name}</text>')
        ly += 20
    p.append("</svg>")
    return "".join(p)


def _color(v: float) -> str:
    return UP if v > 0 else (DOWN if v < 0 else "#333")


def _rows(sub: pd.DataFrame) -> str:
    h = ""
    for _, r in sub.iterrows():
        ret, z = r["일수익률"], r["ATR_z"]
        zc = UP if z >= 2 else ("#e377c2" if z >= 1 else "#333")
        h += (
            f"<tr><td>{r['날짜']}</td><td class=num>{int(r['종가']):,}</td>"
            f"<td class=num style='color:{_color(ret)};font-weight:600'>{ret:+.2f}</td>"
            f"<td class=num>{r['TR%']:.2f}</td><td class=num style='font-weight:600'>{r['ATR%']:.2f}</td>"
            f"<td class=num>{r['Parkinson']:.2f}</td><td class=num>{r['HV20']:.1f}</td>"
            f"<td class=num style='color:{zc}'>{z:+.2f}</td></tr>"
        )
    return h


def build_html(frames: list[pd.DataFrame], names: list[str], days: int, as_of: str) -> str:
    dates = list(frames[0]["날짜"])
    c1 = _svg_chart(
        dates,
        [(nm, COLORS[i % len(COLORS)], list(f["ATR%"])) for i, (f, nm) in enumerate(zip(frames, names))],
        "ATR% 추이 (표준화 변동성, 14일)", "ATR %", "{:.1f}",
    )
    c2 = _svg_chart(
        dates,
        [(nm, COLORS[i % len(COLORS)], list(f["HV20"])) for i, (f, nm) in enumerate(zip(frames, names))],
        "HV20 추이 (연율화 역사적변동성)", "HV %", "{:.0f}",
    )
    th = ("<tr><th>날짜</th><th class=num>종가</th><th class=num>일수익률%</th>"
          "<th class=num>TR%</th><th class=num>ATR%</th><th class=num>Parkinson</th>"
          "<th class=num>HV20</th><th class=num>ATR z</th></tr>")
    tables = ""
    for f, nm in zip(frames, names):
        tables += f"<h2>{nm}</h2>\n<table>{th}{_rows(f)}</table>\n"
    return f"""<!doctype html><html lang=ko><meta charset=utf-8>
<title>변동성 비교 ({as_of})</title>
<style>
body{{font-family:-apple-system,'Apple SD Gothic Neo',sans-serif;background:#f5f6f8;color:#222;margin:0;padding:28px}}
h1{{font-size:20px;margin:0 0 4px}} .sub{{color:#666;font-size:13px;margin-bottom:20px}}
h2{{font-size:16px;margin:26px 0 8px}}
table{{border-collapse:collapse;width:100%;background:#fff;box-shadow:0 1px 3px rgba(0,0,0,.08);font-size:13px}}
th,td{{padding:7px 10px;border-bottom:1px solid #eee;text-align:left;white-space:nowrap}}
th{{background:#2c3e50;color:#fff;font-weight:600;font-size:12px}}
.num{{text-align:right;font-variant-numeric:tabular-nums}}
tr:hover td{{background:#fafbfc}}
.card{{background:#fff;border:1px solid #e3e6ea;border-radius:8px;padding:16px 20px;margin-bottom:16px;box-shadow:0 1px 3px rgba(0,0,0,.06)}}
.legend{{font-size:12.5px;color:#444;line-height:1.7;border-left:4px solid #2c3e50;padding-left:14px}}
.legend b{{display:block;margin-bottom:6px;color:#2c3e50}}
.legend code{{background:#eef1f4;padding:1px 6px;border-radius:3px;font-weight:600}}
</style>
<h1>변동성 비교 — {' · '.join(names)}</h1>
<div class=sub>최근 {days}거래일 · 기준일 {as_of} · 상승=<span style='color:{UP}'>빨강</span> / 하락=<span style='color:{DOWN}'>파랑</span></div>

<div class=card>{c1}<br>{c2}</div>

<div class="card legend">
<b>📋 컬럼 설명</b>
• <code>날짜</code> 거래일 (KRX 영업일 기준)<br>
• <code>종가</code> 해당일 종가 (원)<br>
• <code>일수익률%</code> 전일 종가 대비 등락률 — 상승=<span style='color:{UP}'>빨강</span>, 하락=<span style='color:{DOWN}'>파랑</span><br>
• <code>TR%</code> 일중 진폭(True Range) = max(고-저, |고-전일종가|, |저-전일종가|) ÷ 전일종가 — 갭 포함 그날 하루 변동폭<br>
• <code>ATR%</code> 14일 평균 TR ÷ 종가 — 노이즈 제거한 표준 변동성, 종목 간 비교·손절폭 산정의 기준 (위 차트)<br>
• <code>Parkinson</code> 고저 기반 일중 변동성 = √(ln(고/저)²/(4·ln2)) — 갭 무시, 장중 흔들림만 측정<br>
• <code>HV20</code> 20일 일수익률 표준편차 × √252 — 연율화 역사적변동성 (아래 차트)<br>
• <code>ATR z</code> 해당 종목 <b style='display:inline'>전체기간</b> ATR% 평균 대비 z-score(시그마) — <span style='color:{UP}'>+2 이상=빨강</span>이면 그 종목 기준 비정상적 고변동 국면<br>
</div>

{tables}</html>"""


def main() -> None:
    ap = argparse.ArgumentParser(description="여러 종목 일자별 변동성 비교 리포트")
    ap.add_argument("tickers", nargs="+", help="티커 (공백 또는 콤마 구분): 005930 000660")
    ap.add_argument("--days", type=int, default=44, help="거래일 수 (기본 44 ≈ 2개월)")
    ap.add_argument("--out", default="reports/volatility_compare", help="출력 경로 prefix")
    args = ap.parse_args()

    tickers: list[str] = []
    for t in args.tickers:
        tickers.extend(x.strip() for x in t.split(",") if x.strip())

    frames, names = [], []
    for t in tickers:
        f, nm = metrics(t, args.days)
        f = f.rename(columns={"date": "날짜", "close": "종가"})
        f["날짜"] = f["날짜"].astype(str)
        for c in ["일수익률", "TR%", "ATR%", "Parkinson", "HV20", "ATR_z"]:
            f[c] = f[c].round(2)
        frames.append(f)
        names.append(nm)

    as_of = frames[0]["날짜"].iloc[-1]
    combined = pd.concat(frames, ignore_index=True)
    combined.to_csv(f"{args.out}.csv", index=False, encoding="utf-8-sig")
    html = build_html(frames, names, args.days, as_of)
    with open(f"{args.out}.html", "w", encoding="utf-8") as fh:
        fh.write(html)

    print(f"✓ CSV : {args.out}.csv ({len(combined)} rows)")
    print(f"✓ HTML: {args.out}.html")
    for f, nm in zip(frames, names):
        a0, a1 = f["ATR%"].iloc[0], f["ATR%"].iloc[-1]
        arrow = "↑" if a1 > a0 else ("↓" if a1 < a0 else "→")
        print(f"  {nm}: ATR% {a0:.2f} {arrow} {a1:.2f} (z={f['ATR_z'].iloc[-1]:+.2f})")


if __name__ == "__main__":
    main()
