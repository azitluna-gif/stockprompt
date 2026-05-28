"""기술적 지표: MA, ADX/DMI(Wilder), ATR, 주봉 리샘플, 스윙 탐지.

talib 의존성 없이 pandas로만 구현.
"""

from __future__ import annotations

import numpy as np
import pandas as pd


# ---------- helpers ----------

def wilder_smooth(series: pd.Series, n: int) -> pd.Series:
    """Wilder's smoothing == EMA with alpha = 1/n. RSI/ADX/ATR 표준 평활."""
    return series.ewm(alpha=1 / n, adjust=False, min_periods=n).mean()


# ---------- MAs ----------

def add_mas(df: pd.DataFrame, windows: list[int]) -> pd.DataFrame:
    out = df.copy()
    for w in windows:
        out[f"ma{w}"] = out["close"].rolling(w).mean()
    return out


def daily_with_indicators(ohlcv: pd.DataFrame) -> pd.DataFrame:
    """일봉 DF에 MA(5/20/60/200), TR, ATR(14), +DI/-DI/ADX(14) 추가."""
    df = add_mas(ohlcv, [5, 20, 60, 200])
    df = add_adx(df, 14)
    df = add_atr(df, 14)
    return df


def weekly_with_indicators(ohlcv_daily: pd.DataFrame) -> pd.DataFrame:
    """일봉 → 주봉 리샘플(금요일 기준) + 주봉 MA(5/20/60) + 주봉 ADX(14)."""
    w = ohlcv_daily.resample("W-FRI").agg(
        {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}
    ).dropna()
    w = add_mas(w, [5, 20, 60])
    w = add_adx(w, 14)
    return w


# ---------- ATR ----------

def add_atr(df: pd.DataFrame, n: int = 14) -> pd.DataFrame:
    out = df.copy()
    h, l, c = out["high"], out["low"], out["close"]
    prev_close = c.shift(1)
    tr = pd.concat(
        [(h - l).abs(), (h - prev_close).abs(), (l - prev_close).abs()], axis=1
    ).max(axis=1)
    out["tr"] = tr
    out[f"atr{n}"] = wilder_smooth(tr, n)
    return out


# ---------- ADX/DMI ----------

def add_adx(df: pd.DataFrame, n: int = 14) -> pd.DataFrame:
    """+DI, -DI, ADX(14) 컬럼 추가. Wilder's smoothing."""
    out = df.copy()
    h, l, c = out["high"], out["low"], out["close"]
    prev_h, prev_l, prev_c = h.shift(1), l.shift(1), c.shift(1)

    up_move = h - prev_h
    down_move = prev_l - l
    plus_dm = np.where((up_move > down_move) & (up_move > 0), up_move, 0.0)
    minus_dm = np.where((down_move > up_move) & (down_move > 0), down_move, 0.0)

    tr = pd.concat(
        [(h - l).abs(), (h - prev_c).abs(), (l - prev_c).abs()], axis=1
    ).max(axis=1)
    atr = wilder_smooth(tr, n)

    plus_di = 100 * wilder_smooth(pd.Series(plus_dm, index=out.index), n) / atr
    minus_di = 100 * wilder_smooth(pd.Series(minus_dm, index=out.index), n) / atr
    dx = 100 * (plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, np.nan)
    adx = wilder_smooth(dx, n)

    out["plus_di"] = plus_di
    out["minus_di"] = minus_di
    out["adx"] = adx
    return out


# ---------- 스윙 ----------

def find_swings(
    df: pd.DataFrame,
    window: int = 5,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Fractal pivot: 양쪽 N봉 대비 고/저 최대인 지점.

    Returns (swing_highs_df, swing_lows_df) with columns [date, price].
    """
    h = df["high"].values
    l = df["low"].values
    idx = df.index
    hi_dates, hi_prices = [], []
    lo_dates, lo_prices = [], []
    for i in range(window, len(df) - window):
        left_max = h[i - window : i].max()
        right_max = h[i + 1 : i + window + 1].max()
        if h[i] > left_max and h[i] > right_max:
            hi_dates.append(idx[i])
            hi_prices.append(h[i])
        left_min = l[i - window : i].min()
        right_min = l[i + 1 : i + window + 1].min()
        if l[i] < left_min and l[i] < right_min:
            lo_dates.append(idx[i])
            lo_prices.append(l[i])
    hi_df = pd.DataFrame({"date": hi_dates, "price": hi_prices})
    lo_df = pd.DataFrame({"date": lo_dates, "price": lo_prices})
    return hi_df, lo_df


def last_swing_low(df: pd.DataFrame, window: int = 5) -> tuple[pd.Timestamp, float] | None:
    _, lows = find_swings(df, window=window)
    if lows.empty:
        return None
    last = lows.iloc[-1]
    return last["date"], float(last["price"])


def last_swing_high(df: pd.DataFrame, window: int = 5) -> tuple[pd.Timestamp, float] | None:
    highs, _ = find_swings(df, window=window)
    if highs.empty:
        return None
    last = highs.iloc[-1]
    return last["date"], float(last["price"])


# ---------- 추세 방향 분류 ----------

def adx_direction(adx: pd.Series, lookback: int = 5) -> str:
    """최근 ADX 시리즈 방향: 상승전환/상승중/하락중/평탄."""
    s = adx.dropna()
    if len(s) < lookback + 1:
        return "데이터부족"
    recent = s.iloc[-lookback:]
    prev = s.iloc[-(lookback + 1) : -1]
    slope_now = recent.iloc[-1] - recent.iloc[0]
    slope_prev = prev.iloc[-1] - prev.iloc[0]
    if slope_now > 0 and slope_prev <= 0:
        return "상승전환"
    if slope_now > 0:
        return "상승중"
    if slope_now < 0:
        return "하락중"
    return "평탄"


def ma_arrangement(row: pd.Series) -> str:
    """단일 시점에서 5/20/60 MA 배열 분류."""
    ma5, ma20, ma60 = row.get("ma5"), row.get("ma20"), row.get("ma60")
    if any(pd.isna(x) for x in (ma5, ma20, ma60)):
        return "데이터부족"
    if ma5 > ma20 > ma60:
        return "정배열"
    if ma5 < ma20 < ma60:
        return "역배열"
    return "혼조"


def trend_direction(df: pd.DataFrame, ma_long: str = "ma60") -> str:
    """주봉/일봉 추세: 종가 vs 장기MA + 장기MA 기울기."""
    if df.empty or ma_long not in df.columns:
        return "데이터부족"
    s = df[ma_long].dropna()
    if len(s) < 6:
        return "데이터부족"
    last = df.iloc[-1]
    close = last["close"]
    longma = s.iloc[-1]
    slope = s.iloc[-1] - s.iloc[-5]  # 5 bar 기울기
    if close > longma and slope > 0:
        return "상승"
    if close < longma and slope < 0:
        return "하락"
    return "횡보"
