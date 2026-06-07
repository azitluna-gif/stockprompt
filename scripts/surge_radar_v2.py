from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass
from pathlib import Path


CHECK_NEEDED = "CHECK_NEEDED"
DATA_PENDING = "DATA_PENDING"
SCHEMA_VERSION = "v2.1"

PRICE_STATES = [
    "MARKET_PROXY_PRICE",
    "OVERHEATED",
    "OVERHEATED_PULLBACK_WAIT",
    "PULLBACK_WAIT",
    "WATCH",
    "BREAKDOWN_RISK",
]

INFO_STATES = [
    "DISCLOSURE_NONE",
    "DISCLOSURE_EVENT_FOUND",
    "DISCLOSURE_MATERIAL_CHECK",
    "DISCLOSURE_THEME_NOISE",
    "VALUATION_CHECK",
    "SUPPLY_CHECK",
]

ROLE_STATES = [
    "MARKET_PROXY",
    "THEME_LEADER",
    "THEME_FOLLOWER",
    "IDIOSYNCRATIC",
    "LIQUIDITY_RISK",
]

SCORE_COMPONENTS = [
    ("거래량/20일평균", 20, "거래량 기준 원자료 필요"),
    ("거래대금/시총", 15, "거래대금과 시총 동시 확인 필요"),
    ("5일/20일/60일 추세 정합성", 20, "기간별 추세 원자료 필요"),
    ("종가 위치와 윗꼬리 위험", 15, "OHLC 원자료 필요"),
    ("KOSPI 대비 초과수익률", 10, "지수 대비 계산 원자료 필요"),
    ("공시/재료 확인", 10, "DART/KIND 원문 확인 필요"),
    ("밸류/실적 설명력", 10, "PER/PBR/ROE/EPS/BPS 및 실적 원자료 필요"),
]

ROLE_OVERRIDES = {
    "011790": ("THEME_LEADER", "v2.1 role 기준: 반도체/AI 인프라 축으로 고정"),
    "010120": ("THEME_LEADER", "v2.1 role 기준: 전력기기 축으로 고정"),
    "042700": ("THEME_LEADER", "v2.1 role 기준: 반도체 장비 축으로 고정"),
    "298040": ("THEME_LEADER", "v2.1 role 기준: 전력기기 축으로 고정"),
    "001440": ("THEME_LEADER", "v2.1 role 기준: 전력/전선 축으로 고정"),
    "108490": ("THEME_LEADER", "v2.1 role 기준: 로봇/자동화 축으로 고정"),
    "277810": ("THEME_LEADER", "v2.1 role 기준: 로봇/자동화 축으로 고정"),
    "454910": ("THEME_LEADER", "v2.1 role 기준: 로봇/자동화 축으로 고정"),
    "007660": ("THEME_FOLLOWER", "v2.1 role 기준: AI/PCB 해석 축으로 고정"),
}


@dataclass
class SourceRow:
    code: str
    name: str
    change: str
    trading_value: str
    market_cap: str
    raw_status: str
    raw_reason: str
    source_kind: str
    detail: str = ""


@dataclass
class V2Row:
    code: str
    name: str
    change: str
    trading_value: str
    market_cap: str
    price_state: str
    info_state: str
    role_state: str
    radar_score: str
    review_priority: str
    data_completeness: str
    role_state_note: str
    evidence: str
    next_check: str


def split_md_row(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def is_separator_row(cells: list[str]) -> bool:
    return all(re.fullmatch(r":?-{3,}:?", cell.strip()) for cell in cells if cell.strip())


def parse_tables(text: str) -> list[SourceRow]:
    lines = text.splitlines()
    rows: list[SourceRow] = []
    for idx, line in enumerate(lines):
        if not line.startswith("|"):
            continue
        header = split_md_row(line)
        if "종목코드" not in header:
            continue
        if idx + 1 >= len(lines):
            continue
        separator = split_md_row(lines[idx + 1])
        if not is_separator_row(separator):
            continue
        table_rows: list[list[str]] = []
        for raw_line in lines[idx + 2 :]:
            if not raw_line.startswith("|"):
                break
            cells = split_md_row(raw_line)
            if cells and not is_separator_row(cells):
                table_rows.append(cells)
        rows.extend(parse_known_table(header, table_rows))
    return rows


def parse_known_table(header: list[str], table_rows: list[list[str]]) -> list[SourceRow]:
    parsed: list[SourceRow] = []
    header_map = {name: idx for idx, name in enumerate(header)}

    if "1차 라벨" in header_map:
        for cells in table_rows:
            if len(cells) < len(header):
                continue
            code = cells[header_map["종목코드"]]
            if not re.fullmatch(r"\d{6}", code):
                continue
            parsed.append(
                SourceRow(
                    code=code,
                    name=cells[header_map["종목명"]],
                    change=cells[header_map["등락률"]],
                    trading_value=cells[header_map["거래대금"]],
                    market_cap=cells[header_map["시총"]],
                    raw_status=cells[header_map["1차 라벨"]],
                    raw_reason=cells[header_map["이유"]],
                    source_kind="daily_surge_analysis",
                )
            )
        return parsed

    if "상태" in header_map and "전일대비" in header_map:
        for cells in table_rows:
            if len(cells) < len(header):
                continue
            code = cells[header_map["종목코드"]]
            if not re.fullmatch(r"\d{6}", code):
                continue
            trend_detail = (
                f"종가 {cells[header_map['종가']]}, "
                f"5일 {cells[header_map['5일']]}, "
                f"20일 {cells[header_map['20일']]}, "
                f"60일 {cells[header_map['60일']]}, "
                f"거래량/20일평균 {cells[header_map['거래량/20일평균']]}"
            )
            parsed.append(
                SourceRow(
                    code=code,
                    name=cells[header_map["종목명"]],
                    change=cells[header_map["전일대비"]],
                    trading_value=CHECK_NEEDED,
                    market_cap=CHECK_NEEDED,
                    raw_status=cells[header_map["상태"]],
                    raw_reason=trend_detail,
                    source_kind="surge_prompt_search",
                    detail=trend_detail,
                )
            )
    return parsed


def amount_to_won(value: str) -> float | None:
    cleaned = value.replace(",", "").strip()
    match = re.fullmatch(r"([0-9]+(?:\.[0-9]+)?)(조|억)", cleaned)
    if not match:
        return None
    number = float(match.group(1))
    unit = match.group(2)
    if unit == "조":
        return number * 1_000_000_000_000
    if unit == "억":
        return number * 100_000_000
    return None


def has_negative_change(text: str) -> bool:
    return "-" in text


def first_percent(text: str) -> float | None:
    match = re.search(r"([+-]?\d+(?:\.\d+)?)%", text)
    if not match:
        return None
    return float(match.group(1))


def trend_percent(row: SourceRow, label: str) -> float | None:
    match = re.search(rf"{re.escape(label)}\s+([+-]?\d+(?:\.\d+)?)%", row.raw_reason)
    if not match:
        return None
    return float(match.group(1))


def has_trend_pack(row: SourceRow) -> bool:
    return all(trend_percent(row, label) is not None for label in ["5일", "20일", "60일"])


def has_volume_ratio(row: SourceRow) -> bool:
    return "거래량/20일평균" in row.raw_reason


def has_trading_value_and_market_cap(row: SourceRow) -> bool:
    return row.trading_value != CHECK_NEEDED and row.market_cap != CHECK_NEEDED


def classify_price_state(row: SourceRow) -> str:
    status = row.raw_status.upper()
    change_pct = first_percent(row.change)
    five_day = trend_percent(row, "5일")
    twenty_day = trend_percent(row, "20일")
    if "MARKET_PROXY" in status:
        return "MARKET_PROXY_PRICE"
    if change_pct is not None and change_pct >= 20 and ("PULLBACK_WAIT" in status or DATA_PENDING in status):
        return "OVERHEATED_PULLBACK_WAIT"
    if change_pct is not None and change_pct <= -8 and five_day is not None and twenty_day is not None and five_day < 0 and twenty_day < 0:
        return "BREAKDOWN_RISK"
    if "OVERHEATED_AVOID" in status:
        return "OVERHEATED"
    if "OVERHEATED_CHECK" in status:
        return "PULLBACK_WAIT" if has_negative_change(row.change) else "OVERHEATED"
    if "PULLBACK_WAIT" in status:
        return "PULLBACK_WAIT"
    if "WATCH_ONLY" in status or "WATCH" in status:
        return "WATCH"
    if "BREAKDOWN" in status:
        return "BREAKDOWN_RISK"
    return "WATCH"


def classify_info_state(row: SourceRow) -> str:
    reason = row.raw_reason
    if any(token in reason for token in ["밸류", "실적", "PER", "PBR", "ROE", "EPS", "BPS"]):
        return "VALUATION_CHECK"
    if any(token in reason for token in ["수급", "유동성"]):
        return "SUPPLY_CHECK"
    if any(token in reason for token in ["수주", "공급계약", "신규시설투자", "증설", "대규모 투자"]):
        return "DISCLOSURE_EVENT_FOUND"
    if any(token in reason for token in ["DART", "공시", "재료", "확인 필요", "검증 필요", "검증 필수"]):
        return "DISCLOSURE_MATERIAL_CHECK"
    if any(token in reason for token in ["테마", "축", "추정", "가능", "연동"]):
        return "DISCLOSURE_THEME_NOISE"
    return "DISCLOSURE_NONE"


def classify_role_state(row: SourceRow, price_state: str) -> tuple[str, str]:
    if price_state == "MARKET_PROXY_PRICE":
        return "MARKET_PROXY", "시장 대표 흐름 확인용"

    if row.code in ROLE_OVERRIDES:
        return ROLE_OVERRIDES[row.code]

    market_cap_won = amount_to_won(row.market_cap)
    if market_cap_won is not None and market_cap_won < 300_000_000_000:
        return "LIQUIDITY_RISK", "시총 3000억 미만 기준 유동성 점검"
    if any(token in row.raw_reason for token in ["소형", "유동성"]):
        return "LIQUIDITY_RISK", "원본 사유에 소형/유동성 점검 포함"

    reason = row.raw_reason
    if any(token in reason for token in ["우선주", "연동", "추정", "가능"]):
        return "THEME_FOLLOWER", "원본 사유의 연동/추정 표현 기준"
    if any(token in reason for token in ["테마", "축", "반도체", "전력", "로봇", "AI", "방산"]):
        return "THEME_LEADER", "원본 사유의 테마/섹터 축 표현 기준"
    return "IDIOSYNCRATIC", "원본 표에 명확한 테마 기준 없음"


def build_evidence(row: SourceRow, price_state: str) -> str:
    parts = []
    if row.raw_reason:
        parts.append(row.raw_reason)
    if row.detail and row.detail not in parts:
        parts.append(row.detail)
    if "OVERHEATED_CHECK" in row.raw_status.upper():
        mapped = "음봉/조정 흐름이 포함되어 PULLBACK_WAIT로 분리" if price_state == "PULLBACK_WAIT" else "당일 과열 확인 우선"
        parts.append(f"기존 OVERHEATED_CHECK: {mapped}")
    if price_state == "OVERHEATED_PULLBACK_WAIT":
        parts.append("v2.1: +20% 이상 급변과 PULLBACK_WAIT 성격이 동시에 있어 별도 분리")
    if price_state == "BREAKDOWN_RISK":
        parts.append("v2.1: 당일 하락과 5일/20일 약화가 겹쳐 BREAKDOWN_RISK로 분리")
    return "; ".join(parts) if parts else CHECK_NEEDED


def build_next_check(row: SourceRow, price_state: str, info_state: str, role_state: str) -> str:
    checks: list[str] = []
    if price_state in {"OVERHEATED", "OVERHEATED_PULLBACK_WAIT"}:
        checks.extend(["종가 위치/OHLC", "다음 거래일 거래대금 지속성"])
        if price_state == "OVERHEATED_PULLBACK_WAIT":
            checks.append("눌림 구간과 과열 잔존 여부 동시 확인")
    elif price_state == "BREAKDOWN_RISK":
        checks.extend(["5일/20일 추세 훼손", "하락 거래대금", "60일 추세 유지 여부"])
    elif price_state == "PULLBACK_WAIT":
        checks.extend(["눌림 확인", "20일/60일 추세 재점검"])
    elif price_state == "MARKET_PROXY_PRICE":
        checks.extend(["지수 대비 역할", "외국인/기관 수급"])
    else:
        checks.append("거래대금 지속성")

    if DATA_PENDING in row.raw_status.upper():
        checks.extend(["DATA_PENDING 해소", "DART/KIND 원문", "밸류/실적", "수급"])
    if info_state in {"DISCLOSURE_NONE", "DISCLOSURE_MATERIAL_CHECK", "DISCLOSURE_THEME_NOISE"}:
        checks.extend(["공시/재료 원문", "KOSPI 대비 초과수익률"])
    elif info_state == "DISCLOSURE_EVENT_FOUND":
        checks.extend(["공시 원문 효과 범위", "가격 반영 수준"])
    elif info_state == "VALUATION_CHECK":
        checks.extend(["PER/PBR/ROE/EPS/BPS", "실적 설명력"])
    elif info_state == "SUPPLY_CHECK":
        checks.extend(["외국인/기관 수급", "유동성"])

    if role_state == "LIQUIDITY_RISK":
        checks.append("호가/체결 유동성")
    return ", ".join(dict.fromkeys(checks))


def data_completeness(row: SourceRow, info_state: str) -> str:
    checks = [
        has_volume_ratio(row),
        has_trading_value_and_market_cap(row),
        has_trend_pack(row),
        False,  # OHLC close-position and upper-wick source is not present in current reports.
        False,  # KOSPI excess-return source is not present in current reports.
        info_state == "DISCLOSURE_EVENT_FOUND",
        info_state == "VALUATION_CHECK" and "CHECK_NEEDED" not in row.raw_reason,
    ]
    return f"{sum(1 for item in checks if item)}/7"


def review_priority(price_state: str, info_state: str, role_state: str, row: SourceRow) -> str:
    if price_state in {"OVERHEATED", "OVERHEATED_PULLBACK_WAIT", "BREAKDOWN_RISK"}:
        return "HIGH"
    if DATA_PENDING in row.raw_status.upper() or role_state == "LIQUIDITY_RISK":
        return "HIGH"
    if price_state == "PULLBACK_WAIT":
        return "MEDIUM"
    if info_state in {"DISCLOSURE_MATERIAL_CHECK", "VALUATION_CHECK", "SUPPLY_CHECK"}:
        return "MEDIUM"
    return "LOW"


def convert_row(row: SourceRow) -> V2Row:
    price_state = classify_price_state(row)
    info_state = classify_info_state(row)
    role_state, role_state_note = classify_role_state(row, price_state)
    return V2Row(
        code=row.code,
        name=row.name,
        change=row.change,
        trading_value=row.trading_value,
        market_cap=row.market_cap,
        price_state=price_state,
        info_state=info_state,
        role_state=role_state,
        radar_score=CHECK_NEEDED,
        review_priority=review_priority(price_state, info_state, role_state, row),
        data_completeness=data_completeness(row, info_state),
        role_state_note=role_state_note,
        evidence=build_evidence(row, price_state),
        next_check=build_next_check(row, price_state, info_state, role_state),
    )


def extract_report_context(source: Path, text: str) -> dict[str, str]:
    context = {
        "source_file": source.as_posix(),
        "source_title": source.stem,
        "requested_date": CHECK_NEEDED,
        "target_date": CHECK_NEEDED,
        "run_date": CHECK_NEEDED,
        "source_command": CHECK_NEEDED,
    }
    table_values: dict[str, str] = {}
    for line in text.splitlines():
        if not line.startswith("|"):
            continue
        cells = split_md_row(line)
        if len(cells) == 2 and cells[0] not in {"항목", "---"}:
            table_values[cells[0]] = cells[1]
    context.update(
        {
            "requested_date": table_values.get("requested_date", CHECK_NEEDED),
            "target_date": table_values.get("target_date", CHECK_NEEDED),
            "run_date": table_values.get("run_date", CHECK_NEEDED),
            "source_command": table_values.get("StockPrompt command", CHECK_NEEDED),
        }
    )
    return context


def md_table(headers: list[str], rows: list[list[str]]) -> list[str]:
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join(["---"] * len(headers)) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(row) + " |")
    return lines


def render_report(source: Path, source_text: str, rows: list[V2Row]) -> str:
    context = extract_report_context(source, source_text)
    data_rows = [
        [
            row.code,
            row.name,
            row.change,
            row.trading_value,
            row.market_cap,
            row.price_state,
            row.info_state,
            row.role_state,
            row.radar_score,
            row.review_priority,
            row.data_completeness,
            row.role_state_note,
            row.evidence,
            row.next_check,
        ]
        for row in rows
    ]
    score_rows = [[name, str(weight), CHECK_NEEDED, reason] for name, weight, reason in SCORE_COMPONENTS]
    price_rows = [
        ["MARKET_PROXY_PRICE", "지수/대형주 성격의 가격 흐름"],
        ["OVERHEATED", "당일 가격 급변과 윗꼬리/OHLC 점검 우선"],
        ["OVERHEATED_PULLBACK_WAIT", "+20% 이상 급변과 눌림 재검증이 동시에 필요한 상태"],
        ["PULLBACK_WAIT", "급변 이후 눌림과 추세 유지 여부 확인"],
        ["WATCH", "가격만으로는 추가 분리 전 단계"],
        ["BREAKDOWN_RISK", "당일 하락과 5일/20일 약화가 겹친 추세 훼손 가능성 점검"],
    ]
    info_rows = [
        ["DISCLOSURE_NONE", "공시/재료 원문 단서가 아직 없는 상태"],
        ["DISCLOSURE_EVENT_FOUND", "수주/공급계약/투자 등 원문 이벤트가 확인된 상태"],
        ["DISCLOSURE_MATERIAL_CHECK", "DART/KIND 또는 재료 원문 확인 필요"],
        ["DISCLOSURE_THEME_NOISE", "테마성 해석 가능성이 있어 원문 확인 전 제한"],
        ["VALUATION_CHECK", "밸류/실적 설명력 확인 필요"],
        ["SUPPLY_CHECK", "외국인/기관 수급 또는 유동성 확인 필요"],
    ]
    role_rows = [
        ["MARKET_PROXY", "시장 대표 흐름 확인용"],
        ["THEME_LEADER", "테마/섹터 해석상 선도 축"],
        ["THEME_FOLLOWER", "테마/섹터 해석상 후행 또는 연동 축"],
        ["IDIOSYNCRATIC", "개별 종목 이슈 성격"],
        ["LIQUIDITY_RISK", "유동성 점검이 먼저 필요한 성격"],
    ]

    lines: list[str] = [
        f"# 급등레이더 {SCHEMA_VERSION} 변환 보고서 - {context['source_title']}",
        "",
        f"## 1. {SCHEMA_VERSION} 변경 요약",
        "- 기존 단일 상태를 price_state, info_state, role_state 3층으로 분리했다.",
        "- +20% 이상이면서 눌림 재검증 성격이 있는 종목은 OVERHEATED_PULLBACK_WAIT로 분리한다.",
        "- 당일 하락과 5일/20일 약화가 겹친 종목은 BREAKDOWN_RISK로 분리한다.",
        "- DISCLOSURE_CHECK 단일 표현을 DISCLOSURE_NONE, DISCLOSURE_EVENT_FOUND, DISCLOSURE_MATERIAL_CHECK, DISCLOSURE_THEME_NOISE로 세분화했다.",
        "- radar_score는 CHECK_NEEDED로 유지하고, review_priority와 data_completeness를 별도로 표시한다.",
        "- 원본 종목명, 종목코드, 등락률, 거래대금, 시총 수치는 그대로 보존했다.",
        "- OVERHEATED는 숫자 점수보다 먼저 위험 재점검 대상으로 표시한다.",
        "- 섹터/테마는 해석 레이어로만 붙이며, 사전 필터로 쓰지 않는다.",
        "",
        "## 2. 데이터 가용성 및 제한 문구",
        f"- 원본 파일: `{context['source_file']}`",
        f"- run_date: {context['run_date']}",
        f"- requested_date: {context['requested_date']}",
        f"- target_date: {context['target_date']}",
        f"- 원본 실행 명령: {context['source_command']}",
        "- 직접 행동 지시 표현은 사용하지 않는다.",
        "- 원본에 없는 수치, KOSPI 대비 초과수익률, 전쟁저점 이후 회복률은 임의 계산하지 않는다.",
        "- DATA_PENDING이면 최종 후보로 닫지 않고 후속 원자료 확인 대상으로 둔다.",
        "",
        "### radar_score 구성요소",
        *md_table(["항목", "가중치", "현재 상태", "필요 원자료"], score_rows),
        "",
        "### v2.1 보조 지표",
        *md_table(
            ["지표", "값"],
            [
                ["radar_score", "CHECK_NEEDED 유지"],
                ["review_priority", "HIGH / MEDIUM / LOW"],
                ["data_completeness", "7개 항목 중 충족 개수"],
            ],
        ),
        "",
        "## 3. 3층 상태 라벨 정의",
        "",
        "### price_state",
        *md_table(["라벨", "의미"], price_rows),
        "",
        "### info_state",
        *md_table(["라벨", "의미"], info_rows),
        "",
        "### role_state",
        *md_table(["라벨", "의미"], role_rows),
        "",
        "## 4. v2 후보 분류표",
        *md_table(
            [
                "종목코드",
                "종목명",
                "등락률",
                "거래대금",
                "시총",
                "price_state",
                "info_state",
                "role_state",
                "radar_score",
                "review_priority",
                "data_completeness",
                "role_state_note",
                "핵심 근거",
                "다음 확인",
            ],
            data_rows,
        ),
        "",
        "## 5. 섹터/테마 해석, 사전 필터 아님",
        "- 전체 시장 급변/거래대금 상위 흐름을 먼저 보고, 섹터/테마는 사후 해석으로만 연결한다.",
        "- THEME_LEADER와 THEME_FOLLOWER는 원본 사유 문구와 가격 흐름을 바탕으로 둔 해석 라벨이다.",
        "- role_state가 MARKET_PROXY인 종목은 개별 후보 판단보다 시장 방향 확인용으로 분리한다.",
        "",
        "## 6. 후속 검증 명령",
        "```powershell",
        f"python scripts\\surge_radar_v2.py --source {source.as_posix()} --output {default_output_path(source).as_posix()}",
        ".\\.venv\\Scripts\\sp.exe screen daily --date <YYYY-MM-DD> --top 30 --down-top 10",
        "```",
        "- StockPrompt CLI가 없으면 위 두 번째 명령은 CHECK_NEEDED로 남긴다.",
        "- 새 급등레이더 산출물도 이 v2.1 변환기를 통과시켜 같은 표 구조로 맞춘다.",
        "",
        "## 7. 확인된 것 / 추정한 것 / 확인 필요한 것",
        "",
        "### 확인된 것",
        f"- 원본에서 파싱한 후보 수: {len(rows)}",
        "- 원본 표에 있던 종목코드, 종목명, 등락률 및 제공된 거래대금/시총은 유지했다.",
        "",
        "### 추정한 것",
        "- 3층 라벨은 원본 상태와 사유 문구를 v2.1 규칙으로 매핑한 해석 값이다.",
        "- OVERHEATED_CHECK는 당일 음봉/조정 흐름이 있으면 PULLBACK_WAIT 또는 BREAKDOWN_RISK로 분리했다.",
        "- SKC, LS ELECTRIC 등 역할이 흔들릴 수 있는 종목은 v2.1 역할 기준표를 먼저 적용했다.",
        "",
        "### 확인 필요한 것",
        "- 2026-03-31 전쟁저점 이후 회복률: CHECK_NEEDED",
        "- KOSPI 대비 5일/20일/60일 초과수익률: CHECK_NEEDED",
        "- DART/KIND 공시 원문: CHECK_NEEDED",
        "- PER/PBR/ROE/BPS/EPS 및 실적 설명력: CHECK_NEEDED",
        "- 외국인/기관 수급과 OHLC 윗꼬리 위험: CHECK_NEEDED",
        "",
    ]
    return "\n".join(lines)


def default_output_path(source: Path) -> Path:
    return source.with_name(f"{source.stem}_v2_1{source.suffix}")


def discover_default_sources() -> list[Path]:
    reports_dir = Path("reports")
    patterns = ["daily_surge_analysis_*.md", "surge_prompt_search_*.md"]
    sources: list[Path] = []
    for pattern in patterns:
        sources.extend(reports_dir.glob(pattern))
    return sorted(path for path in sources if not re.search(r"_v2(?:_1)?$", path.stem))


def convert_file(source: Path, output: Path | None = None) -> Path:
    text = source.read_text(encoding="utf-8")
    rows = parse_tables(text)
    if not rows:
        raise ValueError(f"No supported surge radar table found: {source}")
    converted = [convert_row(row) for row in rows]
    output_path = output or default_output_path(source)
    output_path.write_text(render_report(source, text, converted), encoding="utf-8")
    return output_path


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Convert surge radar markdown reports to v2.1 label structure.")
    parser.add_argument("--source", action="append", help="Source markdown report. Can be repeated.")
    parser.add_argument("--output", help="Output markdown path. Only valid with one --source.")
    return parser.parse_args(argv)


def main(argv: list[str]) -> int:
    args = parse_args(argv)
    sources = [Path(item) for item in args.source] if args.source else discover_default_sources()
    if args.output and len(sources) != 1:
        print("--output can be used only with one --source", file=sys.stderr)
        return 2

    outputs: list[Path] = []
    for source in sources:
        if not source.exists():
            print(f"SKIP missing source: {source}", file=sys.stderr)
            continue
        outputs.append(convert_file(source, Path(args.output) if args.output else None))

    for output in outputs:
        print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
