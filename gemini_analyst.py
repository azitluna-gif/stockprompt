import os
from google import genai
from stockprompt.prompts.registry import PromptRegistry
from stockprompt.prompts.builders import PromptDataContextBuilder

def run_gemini_stock_analysis(ticker_code: str, template_name: str = "valuation"):
    # 1. 구글 API 키 및 StockPrompt 로컬 설정 세팅
    # 시스템 환경변수에 GEMINI_API_KEY가 등록되어 있어야 합니다.
    client = genai.Client()
    
    print(f"🔄 로컬 데이터베이스에서 종목 [{ticker_code}] 컨텍스트 빌드 중...")
    
    # 2. StockPrompt 내부 빌더를 호출하여 구조화된 마크다운 프롬프트 추출
    registry = PromptRegistry()
    builder = PromptDataContextBuilder()
    
    # 로컬 SQLite 및 Parquet 데이터 정합
    context_data = builder.build_context(ticker=ticker_code, needs=["snapshot", "ratios", "dcf"])
    rendered_prompt = registry.render(template_name, context_data)
    
    print("🤖 Google Gemini 모델에게 가치 평가 분석 요청 중...")
    
    # 3. Gemini 최신 모델(gemini-2.5-flash 등)에 컨텍스트 주입 및 호출
    response = client.models.generate_content(
        model='gemini-2.5-flash',
        contents=[
            rendered_prompt,
            "\n\n위의 정량적 재무 및 시세 데이터를 기반으로 정밀한 투자 가치 요약 보고서를 한국어로 작성해줘."
        ]
    )
    
    # 4. 결과 출력 및 파일 저장
    print("\n✨ [Gemini 주식 분석 결과] ✨\n")
    print(response.text)
    
    report_path = f"reports/gemini_{ticker_code}.md"
    os.makedirs("reports", exist_ok=True)
    with open(report_path, "w", encoding="utf-8") as f:
        f.write(response.text)
    print(f"\n💾 리포트가 성공적으로 저장되었습니다: {report_path}")

if __name__ == "__main__":
    # 가상환경 활성화 상태에서 실행 (예: 삼성전자 분석)
    run_gemini_stock_analysis("005930")