"""밸류에이션 요약본 PDF 생성 스크립트"""
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib import colors
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, HRFlowable
)
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
import os, sys

OUTPUT = "valuation_summary_20260609.pdf"

# ── 한글 폰트 등록 ──────────────────────────────────────────
FONT_CANDIDATES = [
    "C:/Windows/Fonts/malgun.ttf",       # 맑은 고딕
    "C:/Windows/Fonts/NanumGothic.ttf",
    "C:/Windows/Fonts/gulim.ttc",
]
FONT_NAME = "Korean"
for fp in FONT_CANDIDATES:
    if os.path.exists(fp):
        try:
            pdfmetrics.registerFont(TTFont(FONT_NAME, fp))
            break
        except Exception:
            continue

# ── 스타일 ───────────────────────────────────────────────────
BASE = FONT_NAME
styles = getSampleStyleSheet()

def S(name, **kw):
    return ParagraphStyle(name, fontName=BASE, **kw)

TITLE   = S("Title",   fontSize=16, leading=22, textColor=colors.HexColor("#1a1a2e"), spaceAfter=4)
H1      = S("H1",      fontSize=13, leading=18, textColor=colors.HexColor("#16213e"), spaceBefore=10, spaceAfter=4)
H2      = S("H2",      fontSize=11, leading=16, textColor=colors.HexColor("#0f3460"), spaceBefore=6, spaceAfter=3)
BODY    = S("Body",    fontSize=9,  leading=14)
SMALL   = S("Small",   fontSize=8,  leading=12, textColor=colors.grey)
NOTE    = S("Note",    fontSize=8,  leading=12, textColor=colors.HexColor("#c0392b"))

def P(text, style=BODY): return Paragraph(text, style)
def SP(n=4):             return Spacer(1, n)
def HR():                return HRFlowable(width="100%", thickness=0.5, color=colors.HexColor("#cccccc"), spaceAfter=4)

# ── 표 스타일 헬퍼 ────────────────────────────────────────────
HEADER_BG  = colors.HexColor("#1a1a2e")
ROW_ALT    = colors.HexColor("#f4f6fb")
ROW_WHITE  = colors.white
BORDER     = colors.HexColor("#dddddd")

def tbl_style(header_rows=1, col_widths=None):
    return TableStyle([
        ("FONTNAME",      (0,0), (-1,-1), BASE),
        ("FONTSIZE",      (0,0), (-1,-1), 8),
        ("LEADING",       (0,0), (-1,-1), 12),
        ("BACKGROUND",    (0,0), (-1, header_rows-1), HEADER_BG),
        ("TEXTCOLOR",     (0,0), (-1, header_rows-1), colors.white),
        ("FONTSIZE",      (0,0), (-1, header_rows-1), 8),
        ("ROWBACKGROUNDS",(0,header_rows), (-1,-1), [ROW_WHITE, ROW_ALT]),
        ("GRID",          (0,0), (-1,-1), 0.4, BORDER),
        ("VALIGN",        (0,0), (-1,-1), "MIDDLE"),
        ("TOPPADDING",    (0,0), (-1,-1), 4),
        ("BOTTOMPADDING", (0,0), (-1,-1), 4),
        ("LEFTPADDING",   (0,0), (-1,-1), 5),
        ("RIGHTPADDING",  (0,0), (-1,-1), 5),
    ])

def highlight_style(rows, col, color):
    return [("TEXTCOLOR", (col, r), (col, r), color) for r in rows]

def make_table(data, col_widths, style_extra=None):
    ts = tbl_style()
    if style_extra:
        ts.add(*style_extra) if not isinstance(style_extra[0], tuple) else [ts.add(*s) for s in style_extra]
    t = Table(data, colWidths=col_widths)
    t.setStyle(ts)
    return t

# ── 문서 빌드 ─────────────────────────────────────────────────
W, H = A4
MARGIN = 18*mm
doc = SimpleDocTemplate(
    OUTPUT, pagesize=A4,
    leftMargin=MARGIN, rightMargin=MARGIN,
    topMargin=MARGIN,  bottomMargin=MARGIN,
)

story = []

# 제목
story += [
    P("📊 밸류에이션 종합 요약", TITLE),
    P("기준일: 2026-06-09  |  분석 대상: 이수페타시스 · 삼성전기 · 롯데에너지머티리얼즈", SMALL),
    SP(6), HR(),
]

# ── 1. 핵심 수치 ────────────────────────────────────────────
story += [P("1. 핵심 수치 한눈에 보기", H1)]

snap_data = [
    ["구분", "이수페타시스 (007660)", "삼성전기 (009150)", "롯데에너지머티리얼즈 (020150)"],
    ["현재가",         "116,100원",      "1,968,000원  ▲+16%",  "48,650원"],
    ["시가총액",       "8.52조",         "152.72조",            "2.55조"],
    ["FY2025 EPS",    "2,186원",         "9,420원",             "-3,192원 (적자)"],
    ["TTM PER",       "53.1x",           "208.9x",              "N/A"],
    ["PBR",           "11.3x",           "15.6x",               "1.42x"],
    ["증권사 평균 목표주가", "~175,000원", "~1,867,000원",      "~60,000원"],
    ["현재가 vs 목표주가", "▼-34% (할인)", "▲+5% (근접/초과)", "▼-19% (할인)"],
]
cw = [38*mm, 48*mm, 50*mm, 52*mm]
ts2 = tbl_style()
ts2.add("TEXTCOLOR", (1, 7), (1, 7), colors.HexColor("#27ae60"))
ts2.add("TEXTCOLOR", (2, 7), (2, 7), colors.HexColor("#e74c3c"))
ts2.add("TEXTCOLOR", (3, 7), (3, 7), colors.HexColor("#27ae60"))
t = Table(snap_data, colWidths=cw)
t.setStyle(ts2)
story += [t, SP(8)]

# ── 2. 시나리오 목표주가 ────────────────────────────────────
story += [P("2. 시나리오별 목표주가", H1)]

scen_data = [
    ["시나리오", "이수페타시스", "삼성전기", "롯데에너지머티리얼즈"],
    ["🐂 Bull",  "228,000원 (+96%)",     "2,176,000원 (+11%)",  "75,300원 (+55%)"],
    ["📊 Base",  "158,500원 (+37%)",     "1,620,000원 (-18%)",  "54,800원 (+13%)"],
    ["🐻 Bear",  "66,000원  (-43%)",     "465,000원  (-76%)",   "30,800원 (-37%)"],
    ["📐 관찰 구간", "66,000~158,500원", "465,000~1,620,000원", "30,800~54,800원"],
]
cw2 = [30*mm, 52*mm, 52*mm, 54*mm]
ts3 = tbl_style()
# Bull 행 녹색
for c in range(1,4): ts3.add("TEXTCOLOR", (c,1),(c,1), colors.HexColor("#27ae60"))
# Bear 행 빨강
for c in range(1,4): ts3.add("TEXTCOLOR", (c,3),(c,3), colors.HexColor("#e74c3c"))
t2 = Table(scen_data, colWidths=cw2)
t2.setStyle(ts3)
story += [t2, SP(8)]

# ── 3. 종목별 포지션 ──────────────────────────────────────────
story += [P("3. 종목별 한 줄 포지션", H1), SP(2)]

positions = [
    ("이수페타시스 (007660) — Base 대비 저평가 구간",
     "현재가(116,100원)는 Base 목표주가(158,500원) 대비 27% 할인. FY2027 Forward PER 25.6x로 "
     "성장 기대 미완전 선반영. 초고다층 PCB 독과점 + AI 수요 가속이 지속되면 Bull(228,000원) "
     "진행 여력 충분. 핵심 모니터링: 분기 수주 잔고 + 다중적층 매출 비중."),
    ("삼성전기 (009150) — 오늘 급등으로 목표주가 상단 선취",
     "현재가(1,968,000원)는 오늘 +16% 급등 후 증권사 평균 목표주가를 이미 상회. FY2027 "
     "Forward PER 72.9x는 극히 공격적인 기대 선반영. Base(1,620,000원) 대비 21% 프리미엄. "
     "MLCC·FC-BGA 실적 가시화 전까지 고밸류에이션 부담 존재. 핵심 모니터링: MLCC OPM 20% 유지 + FC-BGA 흑자 전환 시점."),
    ("롯데에너지머티리얼즈 (020150) — 전환기 할인 구간, 회로박이 열쇠",
     "FY2025~2026 연속 적자로 전통 PER 산정 불가. PBR 1.42x는 Base(1.6x)와 Bear(0.9x) 사이. "
     "현재가는 Base 목표주가(54,800원) 대비 11% 할인. 회로박 출하량 분기 데이터와 스틱 "
     "오버행 해소가 단기 주가 방향 결정. 핵심 모니터링: 회로박 분기 출하량 + 스틱 지분 담보 현황."),
]

for title, body in positions:
    story += [P(f"■ {title}", H2), P(body, BODY), SP(6)]

# ── 4. 리스크 비교 ────────────────────────────────────────────
story += [HR(), P("4. 리스크 비교", H1)]

risk_data = [
    ["구분",      "이수페타시스",                    "삼성전기",                          "롯데에너지머티리얼즈"],
    ["상방 리스크", "Rubin GPU 수요 급증\n다중적층 단가 인상", "MLCC 슈퍼사이클\n엑시노스 채택 확대", "회로박 가이던스 달성\n전고체 배터리 수혜"],
    ["하방 리스크", "CAPEX 사이클 둔화\n중국 경쟁사 진입",   "현재가 이미 고밸류 선반영\nFC-BGA 적자 지속", "스틱 오버행\n전지박 침체 장기화"],
    ["현 주가 매력도", "★★★★☆",                    "★★☆☆☆",                           "★★★☆☆"],
]
cw3 = [30*mm, 56*mm, 56*mm, 46*mm]
ts4 = tbl_style()
ts4.add("TEXTCOLOR", (1,3),(1,3), colors.HexColor("#27ae60"))
ts4.add("TEXTCOLOR", (2,3),(2,3), colors.HexColor("#e74c3c"))
ts4.add("TEXTCOLOR", (3,3),(3,3), colors.HexColor("#f39c12"))
t3 = Table(risk_data, colWidths=cw3)
t3.setStyle(ts4)
story += [t3, SP(10)]

# 면책
story += [
    HR(),
    P("※ 본 자료는 정보 제공 목적으로 작성되었으며, 투자 권유가 아닙니다. "
      "투자 판단의 책임은 투자자 본인에게 있습니다.", SMALL),
    P("생성: Claude (stockprompt) | 2026-06-09", SMALL),
]

doc.build(story)
print(f"✓ PDF 생성 완료: {os.path.abspath(OUTPUT)}")
