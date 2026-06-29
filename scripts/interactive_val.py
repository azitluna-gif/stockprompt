import os
import sys
import subprocess
import urllib.request
import urllib.parse
import json
import ssl
import webbrowser

# Ensure UTF-8 output but do NOT reconfigure stdin! 
# Windows CMD input is CP949 by default. Reconfiguring stdin to utf-8 corrupts Korean inputs!
sys.stdout.reconfigure(encoding="utf-8")

# Try to import markdown for beautiful HTML rendering
try:
    import markdown
    HAS_MARKDOWN = True
except ImportError:
    HAS_MARKDOWN = False

# Popular stock name mapping for user convenience / offline fallback
STOCK_MAP = {
    "삼성전자": "005930",
    "삼성": "005930",
    "SK하이닉스": "000660",
    "하이닉스": "000660",
    "sk하이닉스": "000660",
    "네이버": "035420",
    "NAVER": "035420",
    "naver": "035420",
    "카카오": "035720",
    "현대차": "005380",
    "현대자동차": "005380",
    "LG에너지솔루션": "373220",
    "삼성전기": "009150"
}

def search_stock_code(name):
    # Clean the input to handle any potential whitespace
    clean_name = name.replace(" ", "").strip()
    
    # Check offline map first
    for key, code in STOCK_MAP.items():
        if key.replace(" ", "") == clean_name:
            return code
        
    # Query Naver Finance Auto-Complete API
    encoded_name = urllib.parse.quote(name)
    url = f"https://ac.finance.naver.com/ac?q={encoded_name}&q_enc=utf-8&st=111&frm=stock&r_format=json&r_enc=utf-8&r_unicode=1&t_koreng=1&r_lt=111"
    
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
        'Referer': 'https://finance.naver.com/',
        'Accept': 'application/json, text/javascript, */*; q=0.01'
    }
    
    try:
        req = urllib.request.Request(url, headers=headers)
        context = ssl._create_unverified_context()
        # Set a short timeout (5 seconds) so it doesn't hang if there's no internet
        with urllib.request.urlopen(req, timeout=5.0, context=context) as response:
            data = json.loads(response.read().decode('utf-8'))
            items = data.get('items', [])
            if items and items[0]:
                for item in items[0]:
                    if isinstance(item, list) and len(item) >= 2:
                        stock_name = item[0]
                        stock_code = item[1]
                        if stock_name.replace(" ", "") == clean_name:
                            return stock_code
                
                # Default to the first match if no exact match
                first_item = items[0][0]
                if isinstance(first_item, list) and len(first_item) >= 2:
                    return first_item[1]
    except Exception as e:
        print(f"[디버그] 네이버 금융 API 통신 오류: {e}")
    return None

def convert_md_to_html(md_file_path):
    if not HAS_MARKDOWN:
        return md_file_path # fallback to text if markdown missing
        
    with open(md_file_path, "r", encoding="utf-8") as f:
        md_text = f.read()
        
    html_body = markdown.markdown(md_text, extensions=['tables'])
    
    html_template = f"""
    <!DOCTYPE html>
    <html lang="ko">
    <head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>주식 밸류에이션 보고서</title>
    <link href="https://fonts.googleapis.com/css2?family=Noto+Sans+KR:wght@300;400;500;700&display=swap" rel="stylesheet">
    <style>
        body {{
            font-family: 'Noto Sans KR', -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif;
            line-height: 1.7;
            color: #2c3e50;
            background-color: #f0f2f5;
            padding: 40px 20px;
            margin: 0;
        }}
        .container {{
            max-width: 900px;
            margin: 0 auto;
            background: #fff;
            padding: 50px 60px;
            border-radius: 12px;
            box-shadow: 0 8px 24px rgba(0,0,0,0.06);
        }}
        h1 {{ 
            color: #1a73e8; 
            border-bottom: 2px solid #e8f0fe; 
            padding-bottom: 0.4em; 
            font-size: 2.2em;
        }}
        h2 {{ 
            color: #202124; 
            margin-top: 1.5em;
            border-bottom: 1px solid #dadce0; 
            padding-bottom: 0.3em;
        }}
        h3 {{ color: #5f6368; }}
        table {{ 
            border-collapse: collapse; 
            width: 100%; 
            margin: 25px 0; 
            font-size: 0.95em;
        }}
        th, td {{ 
            border: 1px solid #e0e0e0; 
            padding: 12px 15px; 
            text-align: left;
        }}
        th {{ 
            background-color: #f8f9fa; 
            font-weight: 700; 
            color: #3c4043;
        }}
        tr:nth-child(even) {{ background-color: #fcfcfc; }}
        tr:hover {{ background-color: #f1f3f4; }}
        strong {{ color: #1967d2; }}
        ul, ol {{ padding-left: 25px; }}
        li {{ margin-bottom: 8px; }}
    </style>
    </head>
    <body>
    <div class="container">
        {html_body}
    </div>
    </body>
    </html>
    """
    
    html_file_path = md_file_path.replace(".md", ".html")
    with open(html_file_path, "w", encoding="utf-8") as f:
        f.write(html_template)
        
    return html_file_path

def main():
    print("==========================================")
    print("      주식 밸류에이션 보고서 생성기       ")
    print("==========================================")
    print()
    
    while True:
        # Default input uses sys.stdin. If we forced UTF-8 on Windows, cp949 Korean input breaks.
        user_input = input("분석할 종목의 6자리 코드 또는 종목명을 입력하세요: ").strip()
        if not user_input:
            continue
            
        # Check if 6 digit code directly
        if user_input.isdigit() and len(user_input) == 6:
            ticker = user_input
            break
            
        # Try to resolve by name
        resolved_code = search_stock_code(user_input)
        if resolved_code:
            ticker = resolved_code
            print(f"-> '{user_input}'의 종목코드 {ticker}를 찾아내어 진행합니다.")
            break
            
        print(f"[오류] '{user_input}' 종목명을 조회할 수 없거나 올바르지 않은 종목코드입니다.")
        print("정확한 종목명(예: 삼성전기, SK하이닉스) 또는 6자리 종목코드(예: 009150)를 입력해 주세요.")
        print()

    project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    sp_cmd = os.path.join(project_root, ".venv", "Scripts", "sp.exe")
    venv_python = os.path.join(project_root, ".venv", "Scripts", "python.exe")
    report_script = os.path.join(project_root, "scripts", "generate_report.py")
    
    print(f"\n[1/2] '{ticker}' 데이터 수집 중 (sp fetch all {ticker})...")
    # Run fetch all
    subprocess.run([sp_cmd, "fetch", "all", ticker])
    
    print(f"\n[2/2] '{ticker}' 밸류에이션 보고서 생성 중...")
    # Run report generator
    subprocess.run([venv_python, report_script, ticker])
    
    # Find generated report
    report_dir = os.path.join(project_root, "reports")
    found_file = None
    if os.path.exists(report_dir):
        files = [f for f in os.listdir(report_dir) if ticker in f and f.endswith(".md")]
        if files:
            # Sort by modification time descending
            files.sort(key=lambda x: os.path.getmtime(os.path.join(report_dir, x)), reverse=True)
            found_file = os.path.join(report_dir, files[0])
            
    if found_file:
        print("\n==========================================")
        print(" 데이터 처리가 완료되었습니다!")
        
        # Convert MD to HTML and get the new path
        final_file = convert_md_to_html(found_file)
        
        print(f" 보고서 경로: {final_file}")
        print("==========================================")
        print("\n아름답게 꾸며진 웹 보고서를 엽니다...")
        
        # Open in default web browser
        webbrowser.open(f"file:///{final_file}")
        
    else:
        print(f"\n[완료] 보고서 생성이 끝났습니다. reports 폴더를 확인해 주세요.")
        
    input("\n종료하려면 엔터를 누르세요...")

if __name__ == "__main__":
    main()
