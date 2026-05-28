"""추세 추종 분석: 추세 건강도 + Holy Grail 셋업 + 보유자 진단.

진입 모드와 보유 모드 두 가지를 같은 데이터 위에서 평가한다.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

import pandas as pd

from stockprompt.adapters import krx
from stockprompt.services import technical as tech


# ---------- 도메인 ----------

@dataclass
class Position:
    entry_price: float
    entry_date: date
    current_stop: float | None = None


@dataclass
class HolyGrail:
    is_uptrend: bool          # 정배열
    near_20ma: bool           # ±1%
    volume_pattern: bool      # 눌림 감소 + 지지 회복
    support_candle: bool      # 양봉 or 긴 아래꼬리
    investor_buying: bool     # 외/기 5일 순매수 우위
    bonuses: list[str] = field(default_factory=list)

    @property
    def score(self) -> int:
        return sum([self.is_uptrend, self.near_20ma, self.volume_pattern,
                    self.support_candle, self.investor_buying])


@dataclass
class DamageSignals:
    death_cross: bool                 # 5MA < 20MA (전일 >)
    ma20_break_with_volume: bool      # 종가 < 20MA + 거래량 동반
    adx_falling: bool                 # ADX 하락 전환 (≥25 에서 꺾임)
    foreign_inst_5d_sell: bool        # 외/기 5일 연속 순매도
    distribution_day: bool            # 거래량 폭증 음봉
    bear_reversal: bool               # 위꼬리 긴 캔들 + 다음 날 음봉

    @property
    def count(self) -> int:
        return sum(self.__dict__.values())

    def to_list(self) -> list[tuple[str, bool]]:
        labels = {
            "death_cross": "5MA·20MA 데드크로스",
            "ma20_break_with_volume": "20MA 종가 이탈 + 거래량",
            "adx_falling": "ADX 하락 전환",
            "foreign_inst_5d_sell": "외/기 5일 연속 순매도",
            "distribution_day": "거래량 폭증 음봉(분배일)",
            "bear_reversal": "위꼬리 캔들 + 음봉 반전",
        }
        return [(labels[k], v) for k, v in self.__dict__.items()]


@dataclass
class Report:
    ticker: str
    name: str
    as_of: pd.Timestamp

    close: float
    change_pct: float
    volume: float

    # 1단계
    weekly_trend: str
    weekly_adx_dir: str
    daily_trend: str
    daily_ma_arrangement: str
    above_200ma: bool
    daily_adx_dir: str
    daily_adx_value: float | None
    health: str
    health_reasons: list[str]

    # 3단계 지지·저항
    last_swing_low: tuple[pd.Timestamp, float] | None
    last_swing_high: tuple[pd.Timestamp, float] | None
    ma5: float | None
    ma20: float | None
    ma60: float | None
    ma200: float | None
    fib_382: float | None
    fib_500: float | None
    fib_618: float | None
    clusters: list[tuple[float, list[str]]]
    atr14: float | None
    atr2x: float | None

    # 수급
    foreign_5d: float
    inst_5d: float
    foreign_20d: float
    inst_20d: float
    supply_available: bool

    # 2·4단계 진입 모드
    holy_grail: HolyGrail | None
    entry_price: float | None
    init_stop: float | None
    init_stop_pct: float | None
    stop_rationale: str

    # 5단계 보유 모드
    position: Position | None
    pnl_pct: float | None
    recommended_stop: float | None
    recommended_stop_pct: float | None
    stop_rationale_hold: str
    damage: DamageSignals | None

    # 종합
    overall: str
    recommendation: str
    confidence: int    # 1~5

    mode: str          # "entry" or "hold"


# ---------- helpers ----------

def _safe(v):
    return None if v is None or pd.isna(v) else float(v)


def _within(a: float, b: float, pct: float) -> bool:
    if a is None or b is None or b == 0:
        return False
    return abs(a - b) / b * 100 <= pct


def _health_assessment(weekly_trend: str, above_200: bool, daily_adx_dir: str) -> tuple[str, list[str]]:
    """주봉 추세=상승/횡보 + 200MA 위 + 일봉 ADX 상승전환/상승중 → 건강."""
    reasons = []
    weekly_ok = weekly_trend in ("상승", "횡보")
    adx_ok = daily_adx_dir in ("상승전환", "상승중")
    cond = [weekly_ok, above_200, adx_ok]
    passed = sum(cond)
    if not weekly_ok:
        reasons.append(f"주봉 추세 {weekly_trend}")
    if not above_200:
        reasons.append("일봉 200MA 하단")
    if not adx_ok:
        reasons.append(f"일봉 ADX {daily_adx_dir}")
    if passed == 3:
        return "건강", reasons
    if passed == 2:
        return "약화", reasons
    return "손상", reasons


def _holy_grail(daily: pd.DataFrame, flow_5d: pd.DataFrame | None) -> HolyGrail:
    last = daily.iloc[-1]
    prev_5 = daily.iloc[-10:-5]
    last_5 = daily.iloc[-5:]

    is_up = (
        not pd.isna(last["ma5"]) and not pd.isna(last["ma20"]) and not pd.isna(last["ma60"])
        and last["ma5"] > last["ma20"] > last["ma60"]
    )
    near_20 = _within(last["close"], last["ma20"], 1.0) if not pd.isna(last["ma20"]) else False

    vol_pattern = False
    if len(daily) >= 11:
        prev_avg = prev_5["volume"].mean()
        last_avg = last_5["volume"].mean()
        bumped = last["volume"] >= prev_avg
        decayed_then_recovered = last_avg <= prev_avg * 1.1 and bumped
        vol_pattern = bool(decayed_then_recovered)

    # 양봉 또는 긴 아래꼬리
    body_top = max(last["close"], last["open"])
    body_bot = min(last["close"], last["open"])
    upper_wick = last["high"] - body_top
    lower_wick = body_bot - last["low"]
    is_bull = last["close"] >= last["open"]
    long_lower = lower_wick > (last["high"] - last["low"]) * 0.4 if (last["high"] - last["low"]) > 0 else False
    support_candle = bool(is_bull or long_lower)

    investor_buying = False
    if flow_5d is not None and not flow_5d.empty:
        fsum = flow_5d["foreign"].sum()
        isum = flow_5d["institutions"].sum()
        investor_buying = bool(fsum > 0 or isum > 0)

    bonuses = []
    if last.get("adx") and last["adx"] > 20:
        bonuses.append(f"ADX={last['adx']:.1f}")
    return HolyGrail(is_up, near_20, vol_pattern, support_candle, investor_buying, bonuses)


def _damage_signals(daily: pd.DataFrame, flow_5d: pd.DataFrame | None) -> DamageSignals:
    last = daily.iloc[-1]
    prev = daily.iloc[-2]
    avg5_vol = daily["volume"].iloc[-6:-1].mean()

    death = (
        not pd.isna(prev["ma5"]) and not pd.isna(prev["ma20"])
        and not pd.isna(last["ma5"]) and not pd.isna(last["ma20"])
        and prev["ma5"] >= prev["ma20"] and last["ma5"] < last["ma20"]
    )
    ma20_break = (
        not pd.isna(last["ma20"]) and last["close"] < last["ma20"]
        and last["volume"] > avg5_vol
    )

    adx_falling = False
    if "adx" in daily.columns:
        adx_dir = tech.adx_direction(daily["adx"])
        last_adx = daily["adx"].dropna().iloc[-1] if not daily["adx"].dropna().empty else 0
        adx_falling = adx_dir == "하락중" and last_adx >= 25

    foreign_inst_5d_sell = False
    if flow_5d is not None and len(flow_5d) >= 5:
        f_last5 = flow_5d.tail(5)
        foreign_inst_5d_sell = bool((f_last5["foreign"] < 0).all() and (f_last5["institutions"] < 0).all())

    distribution = bool(last["close"] < last["open"] and last["volume"] > avg5_vol * 2)

    bear_reversal = False
    if len(daily) >= 2:
        # 직전봉 위꼬리 길고, 당일 음봉
        body_top_prev = max(prev["close"], prev["open"])
        upper_wick_prev = prev["high"] - body_top_prev
        prev_range = prev["high"] - prev["low"]
        long_upper = upper_wick_prev > prev_range * 0.4 if prev_range > 0 else False
        bear_reversal = bool(long_upper and last["close"] < last["open"])

    return DamageSignals(death, ma20_break, adx_falling, foreign_inst_5d_sell, distribution, bear_reversal)


def _build_clusters(prices: list[tuple[float, str]], tol_pct: float = 1.0) -> list[tuple[float, list[str]]]:
    """가격 후보들을 ±tol_pct% 내에서 클러스터링."""
    if not prices:
        return []
    sorted_p = sorted(prices, key=lambda x: x[0])
    clusters: list[list[tuple[float, str]]] = []
    for p, label in sorted_p:
        if clusters and abs(p - clusters[-1][0][0]) / clusters[-1][0][0] * 100 <= tol_pct:
            clusters[-1].append((p, label))
        else:
            clusters.append([(p, label)])
    out = []
    for group in clusters:
        if len(group) >= 2:
            avg = sum(g[0] for g in group) / len(group)
            labels = [g[1] for g in group]
            out.append((avg, labels))
    return out


def _recommended_stop_for_position(
    daily: pd.DataFrame, position: Position, swing_low: tuple | None
) -> tuple[float, float, str]:
    """진입가 기준 손익단계별 권장 손절가 산정.

    Returns (price, pct_from_current, rationale)
    """
    last = daily.iloc[-1]
    current = float(last["close"])
    pnl = (current - position.entry_price) / position.entry_price * 100

    candidates = []
    if pnl >= 20:
        # 강한 추세: 20MA 종가 기준
        if not pd.isna(last["ma20"]):
            candidates.append((float(last["ma20"]), "20MA"))
    if pnl >= 10:
        if swing_low:
            candidates.append((swing_low[1] * 0.99, "직전 스윙 저점 -1%"))
        if not pd.isna(last["ma20"]):
            candidates.append((float(last["ma20"]), "20MA"))
    if 5 <= pnl < 10:
        candidates.append((position.entry_price, "본전(진입가)"))
    if pnl < 5:
        # 초기단계: 기존 손절 유지하되 없으면 60MA 또는 직전 스윙저점
        if position.current_stop:
            candidates.append((position.current_stop, "기존 손절 유지"))
        else:
            if not pd.isna(last["ma60"]):
                candidates.append((float(last["ma60"]) * 0.99, "60MA 이탈"))
            if swing_low:
                candidates.append((swing_low[1] * 0.99, "직전 스윙 저점 -1%"))

    if not candidates:
        return position.entry_price, (position.entry_price / current - 1) * 100, "본전(폴백)"

    # 가장 보수적인(=현재가에서 가장 가까운) 것 = 최댓값
    best = max(candidates, key=lambda x: x[0])
    price, label = best
    pct = (price / current - 1) * 100
    return float(price), float(pct), label


def _initial_stop_for_entry(
    daily: pd.DataFrame, swing_low: tuple | None
) -> tuple[float, float, str]:
    """진입 시점 초기 손절가: 직전 스윙저점·60MA·2ATR·클러스터 중 가장 합리적인 것."""
    last = daily.iloc[-1]
    current = float(last["close"])
    candidates = []
    if swing_low:
        candidates.append((swing_low[1] * 0.99, "직전 스윙 저점 -1%"))
    if not pd.isna(last["ma60"]):
        candidates.append((float(last["ma60"]) * 0.99, "60MA 이탈"))
    if not pd.isna(last.get("atr14")):
        candidates.append((current - 2 * float(last["atr14"]), "진입가 - 2×ATR"))

    if not candidates:
        return current * 0.93, -7.0, "디폴트 -7%"

    # 추세 추종 정상범위 -5~7% 권장 → 가장 합리적 = 현재가 대비 -5~7% 안에 들면서 가장 보수적(높은 값)
    in_range = [(p, l) for p, l in candidates if 0.93 * current <= p <= 0.95 * current]
    if in_range:
        price, label = max(in_range, key=lambda x: x[0])
    else:
        # -5~7% 밖이면 그냥 가장 보수적인 것 선택
        price, label = max(candidates, key=lambda x: x[0])
    pct = (price / current - 1) * 100
    return float(price), float(pct), label


# ---------- 메인 분석 ----------

def analyze(
    ticker: str,
    daily: pd.DataFrame,
    name: str | None = None,
    position: Position | None = None,
    flow_days: int = 25,
) -> Report:
    """일봉(최소 200+거래일) 받아 종합 분석. flow는 KRX에서 직접 페치."""
    if len(daily) < 60:
        raise ValueError(f"일봉 데이터 부족 ({len(daily)}일) — 최소 60거래일 필요")

    daily = tech.daily_with_indicators(daily)
    weekly = tech.weekly_with_indicators(daily[["open", "high", "low", "close", "volume"]])

    last = daily.iloc[-1]
    as_of = daily.index[-1]

    # 수급 (최근 flow_days 거래일)
    flow = pd.DataFrame()
    supply_available = False
    try:
        start = (as_of - pd.Timedelta(days=int(flow_days * 1.6))).strftime("%Y-%m-%d")
        end = as_of.strftime("%Y-%m-%d")
        flow = krx.get_investor_flow(ticker, start, end)
        supply_available = not flow.empty
    except Exception:
        pass
    flow_5d = flow.tail(5) if not flow.empty else None
    flow_20d = flow.tail(20) if not flow.empty else None

    # 1단계 추세
    weekly_trend = tech.trend_direction(weekly, "ma60")
    weekly_adx_dir = tech.adx_direction(weekly["adx"]) if "adx" in weekly.columns else "데이터부족"
    daily_trend = tech.trend_direction(daily, "ma60")
    daily_arr = tech.ma_arrangement(last)
    above_200ma = (not pd.isna(last.get("ma200"))) and last["close"] > last["ma200"]
    daily_adx_dir = tech.adx_direction(daily["adx"])
    health, health_reasons = _health_assessment(weekly_trend, above_200ma, daily_adx_dir)

    # 3단계 스윙·피보·클러스터·ATR
    sw_low = tech.last_swing_low(daily, window=5)
    sw_high = tech.last_swing_high(daily, window=5)
    fib_382 = fib_500 = fib_618 = None
    if sw_low and sw_high:
        lo, hi = sw_low[1], sw_high[1]
        diff = hi - lo
        if sw_low[0] < sw_high[0]:  # 상승파
            fib_382 = hi - diff * 0.382
            fib_500 = hi - diff * 0.500
            fib_618 = hi - diff * 0.618
        else:  # 하락파
            fib_382 = lo + diff * 0.382
            fib_500 = lo + diff * 0.500
            fib_618 = lo + diff * 0.618

    cluster_candidates = []
    if sw_low:
        cluster_candidates.append((sw_low[1], "직전 스윙 저점"))
    if not pd.isna(last.get("ma60")):
        cluster_candidates.append((float(last["ma60"]), "60MA"))
    if not pd.isna(last.get("ma200")):
        cluster_candidates.append((float(last["ma200"]), "200MA"))
    if fib_382:
        cluster_candidates.append((fib_382, "피보 38.2%"))
    if fib_500:
        cluster_candidates.append((fib_500, "피보 50.0%"))
    if fib_618:
        cluster_candidates.append((fib_618, "피보 61.8%"))
    clusters = _build_clusters(cluster_candidates, tol_pct=1.0)

    atr14 = _safe(last.get("atr14"))
    atr2x = atr14 * 2 if atr14 else None

    # 수급 합산
    foreign_5d = float(flow_5d["foreign"].sum()) if flow_5d is not None else 0
    inst_5d = float(flow_5d["institutions"].sum()) if flow_5d is not None else 0
    foreign_20d = float(flow_20d["foreign"].sum()) if flow_20d is not None else 0
    inst_20d = float(flow_20d["institutions"].sum()) if flow_20d is not None else 0

    # 모드 분기
    mode = "hold" if position else "entry"
    holy = None
    entry_price = init_stop = init_stop_pct = None
    stop_rationale = ""
    pnl_pct = None
    rec_stop = rec_stop_pct = None
    stop_rationale_hold = ""
    damage = None
    overall = ""
    recommendation = ""
    confidence = 0

    if mode == "entry":
        holy = _holy_grail(daily, flow_5d)
        entry_price = float(last["close"])
        init_stop, init_stop_pct, stop_rationale = _initial_stop_for_entry(daily, sw_low)

        # 종합 판단
        if health == "손상":
            recommendation = "관망 (추세 손상)"
            confidence = 1
        elif holy.score >= 4:
            recommendation = "매수 진입"
            confidence = 4
            if not supply_available:
                confidence -= 1
        elif holy.score == 3:
            recommendation = "매수 대기 (트리거 캔들 확인)"
            confidence = 3
        else:
            recommendation = "관망 (셋업 미충족)"
            confidence = 2
        if health == "약화" and confidence > 2:
            confidence -= 1
        if holy.score == 5 and supply_available:
            confidence = 5

    else:
        damage = _damage_signals(daily, flow_5d)
        pnl_pct = (float(last["close"]) - position.entry_price) / position.entry_price * 100
        rec_stop, rec_stop_pct, stop_rationale_hold = _recommended_stop_for_position(daily, position, sw_low)

        if damage.count >= 2 or (
            not pd.isna(last["ma20"]) and last["close"] < last["ma20"]
            and last["volume"] > daily["volume"].iloc[-6:-1].mean()
        ):
            recommendation = "즉시 청산 또는 분할 청산(50% 우선)"
            confidence = 4
        elif damage.count == 1:
            recommendation = "경계 — 손절선 타이트 상향"
            confidence = 3
        else:
            recommendation = "보유 유지 + 손절선 상향만"
            confidence = 3
        if not supply_available:
            confidence = max(1, confidence - 1)

    overall = f"건강도={health}, 추천={recommendation}"

    return Report(
        ticker=ticker, name=name or ticker, as_of=as_of,
        close=float(last["close"]),
        change_pct=float(last.get("change", 0) or 0),
        volume=float(last["volume"]),
        weekly_trend=weekly_trend, weekly_adx_dir=weekly_adx_dir,
        daily_trend=daily_trend, daily_ma_arrangement=daily_arr,
        above_200ma=above_200ma,
        daily_adx_dir=daily_adx_dir, daily_adx_value=_safe(last.get("adx")),
        health=health, health_reasons=health_reasons,
        last_swing_low=sw_low, last_swing_high=sw_high,
        ma5=_safe(last.get("ma5")), ma20=_safe(last.get("ma20")),
        ma60=_safe(last.get("ma60")), ma200=_safe(last.get("ma200")),
        fib_382=fib_382, fib_500=fib_500, fib_618=fib_618,
        clusters=clusters,
        atr14=atr14, atr2x=atr2x,
        foreign_5d=foreign_5d, inst_5d=inst_5d,
        foreign_20d=foreign_20d, inst_20d=inst_20d,
        supply_available=supply_available,
        holy_grail=holy,
        entry_price=entry_price, init_stop=init_stop, init_stop_pct=init_stop_pct,
        stop_rationale=stop_rationale,
        position=position, pnl_pct=pnl_pct,
        recommended_stop=rec_stop, recommended_stop_pct=rec_stop_pct,
        stop_rationale_hold=stop_rationale_hold,
        damage=damage,
        overall=overall, recommendation=recommendation, confidence=confidence,
        mode=mode,
    )


# ---------- 출력 렌더 ----------

def _fmt_won(v) -> str:
    if v is None or pd.isna(v):
        return "-"
    if abs(v) >= 1e12:
        return f"{v/1e12:.2f}조"
    if abs(v) >= 1e8:
        return f"{v/1e8:.1f}억"
    return f"{int(v):,}원"


def _fmt_price(v) -> str:
    return "-" if v is None or pd.isna(v) else f"{int(round(v)):,}원"


def _fmt_pct(v) -> str:
    return "-" if v is None or pd.isna(v) else f"{v:+.2f}%"


def render_kakao(r: Report) -> str:
    """카톡 plain text 6단계 출력. 마크다운 헤더 없음, 이모지·구분선·화살표 사용."""
    L = []
    bar = "━━━━━━━━━━━━━━━━━━━━━━━━"
    mode_label = "[A] 진입 검토" if r.mode == "entry" else "[B] 보유 진단"
    L += [
        f"📊 추세 추종 분석 — {r.name} ({r.ticker})",
        f"📅 {r.as_of.strftime('%Y-%m-%d')} · {mode_label}",
        f"현재가 {_fmt_price(r.close)} ({_fmt_pct(r.change_pct)})",
        bar,
    ]
    # 1단계
    L += [
        "1️⃣ 추세 필터",
        f"  주봉  → {r.weekly_trend} (ADX {r.weekly_adx_dir})",
        f"  일봉  → {r.daily_trend} · MA {r.daily_ma_arrangement} · 200MA {'위' if r.above_200ma else '아래'}",
        f"  ADX  → {r.daily_adx_dir}" + (f" ({r.daily_adx_value:.1f})" if r.daily_adx_value else ""),
        f"  📌 건강도: {r.health}" + (f" ({', '.join(r.health_reasons)})" if r.health_reasons else ""),
        bar,
    ]

    # 2단계 (진입)
    if r.mode == "entry" and r.holy_grail:
        hg = r.holy_grail
        ck = lambda b: "✅" if b else "❌"
        L += [
            f"2️⃣ Holy Grail 셋업 (20MA 눌림목)  → {hg.score}/5",
            f"  {ck(hg.is_uptrend)} 일봉 정배열 (5>20>60)",
            f"  {ck(hg.near_20ma)} 20MA 근접 (±1%)",
            f"  {ck(hg.volume_pattern)} 거래량 패턴 (눌림 감소 → 회복)",
            f"  {ck(hg.support_candle)} 지지 캔들 (양봉/아래꼬리)",
            f"  {ck(hg.investor_buying)} 외/기 5일 순매수 우위",
        ]
        if hg.bonuses:
            L.append(f"  🎯 보너스: {', '.join(hg.bonuses)}")
        L.append(bar)

    # 3단계 지지·저항
    L += ["3️⃣ 지지·저항"]
    if r.last_swing_low:
        L.append(f"  직전 스윙 저점 {_fmt_price(r.last_swing_low[1])} ({r.last_swing_low[0].strftime('%m-%d')})")
    if r.last_swing_high:
        L.append(f"  직전 스윙 고점 {_fmt_price(r.last_swing_high[1])} ({r.last_swing_high[0].strftime('%m-%d')})")
    L += [
        f"  60MA {_fmt_price(r.ma60)} · 200MA {_fmt_price(r.ma200)}",
    ]
    if any([r.fib_382, r.fib_500, r.fib_618]):
        L.append(f"  피보 38.2% {_fmt_price(r.fib_382)} · 50% {_fmt_price(r.fib_500)} · 61.8% {_fmt_price(r.fib_618)}")
    if r.clusters:
        L.append("  🎯 클러스터:")
        for price, labels in r.clusters:
            L.append(f"    → {_fmt_price(price)} ({' + '.join(labels)})")
    if r.atr14:
        L.append(f"  ATR(14) {_fmt_price(r.atr14)} · 2×ATR {_fmt_price(r.atr2x)}")
    L.append(bar)

    # 수급
    if r.supply_available:
        L += [
            "📈 수급 (단위 순매수액)",
            f"  5일  외국인 {_fmt_won(r.foreign_5d)} · 기관 {_fmt_won(r.inst_5d)}",
            f"  20일 외국인 {_fmt_won(r.foreign_20d)} · 기관 {_fmt_won(r.inst_20d)}",
            bar,
        ]
    else:
        L += ["📈 수급 데이터 없음 (확신도 ★ 1개 차감)", bar]

    # 4단계 진입 시나리오
    if r.mode == "entry":
        L += [
            "4️⃣ 진입 시나리오",
            f"  진입가  → {_fmt_price(r.entry_price)} (현재가 기준)",
            f"  초기손절 → {_fmt_price(r.init_stop)} ({_fmt_pct(r.init_stop_pct)}) · {r.stop_rationale}",
            "  트레일링 룰:",
            "    +5~7% → 손절선을 진입가(본전)로",
            "    +10%↑ → 직전 스윙저점 또는 20MA로",
            "    이후 신규 스윙저점 -1%씩 단계 상향",
            "    20MA 종가 이탈 → 전량 청산",
            bar,
        ]

    # 5단계 보유 진단
    if r.mode == "hold" and r.position and r.damage:
        ds = r.damage
        ck = lambda b: "⚠️" if b else "·"
        L += [
            "5️⃣ 보유 진단",
            f"  진입 {_fmt_price(r.position.entry_price)} ({r.position.entry_date}) → 현재 {_fmt_pct(r.pnl_pct)}",
            f"  현재 손절 {_fmt_price(r.position.current_stop) if r.position.current_stop else '미설정'}",
            f"  📌 권장 손절 → {_fmt_price(r.recommended_stop)} ({_fmt_pct(r.recommended_stop_pct)}) · {r.stop_rationale_hold}",
            "",
            f"  추세 훼손 시그널 → {ds.count}/6",
        ]
        for label, hit in ds.to_list():
            L.append(f"    {ck(hit)} {label}")
        L.append(bar)

    # 종합
    stars = "★" * r.confidence + "☆" * (5 - r.confidence)
    L += [
        "6️⃣ 종합",
        f"  추천 → {r.recommendation}",
        f"  확신도 → {stars}",
    ]
    L += [
        bar,
        "⚠️ 본 분석은 기술적 분석이며 매수/매도 추천이 아닙니다.",
    ]
    return "\n".join(L)
