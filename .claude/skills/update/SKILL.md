---
name: update
description: stockprompt 저장소를 최신으로 업데이트한다. git pull (원격 새 commit 받기) + sp skill sync (새/변경된 프롬프트의 SKILL.md·AGENTS.md 재생성)를 한 흐름으로 처리. 트리거 예: "업데이트해줘", "stockprompt 업데이트", "git pull 해줘", "최신 받기", "동기화해줘", "친구가 푸시한 거 받기".
---

# stockprompt 업데이트 워크플로

원격 저장소(GitHub)의 최신 변경사항을 받아오고, 새 프롬프트가 추가됐다면 그것까지 자연어로 호출 가능하게 등록한다. post-merge hook이 있으면 sync는 자동이지만, hook이 없는 환경(예: Windows PowerShell 단독)이나 사용자가 명시적으로 확인하고 싶을 때 사용.

## 필수 동작 (한 흐름)

사용자: "업데이트해줘", "git pull", "최신 받기" 등

순서대로 Bash 실행:

### 1) 변경사항 미리보기 (안전)

```bash
git fetch origin
git log HEAD..origin/main --oneline
```

원격에 어떤 새 commit이 있는지 먼저 확인. 결과 빈 경우 → "이미 최신" 보고 후 종료. 결과 있으면 사용자에게 commit 목록 보여주고 진행.

### 2) git pull

```bash
git pull --ff-only origin main
```

`--ff-only`로 fast-forward만 허용 → conflict 위험 차단. 만약 fast-forward 불가 (로컬에 commit 있음)면 다음 단계:
- 로컬 변경이 commit되지 않은 경우 → "stash → pull → stash pop" 안내, 자동 stash는 하지 않음 (사용자 확인 필요)
- 로컬에 별도 commit 있는 경우 → "git pull --rebase origin main" 권장

### 3) skill 동기화

```bash
sp skill sync
```

post-merge hook이 이미 돌았더라도 한 번 더 실행 (idempotent — "변화없음" 메시지면 OK). hook이 없는 환경에서는 이 단계가 새 프롬프트의 SKILL.md·AGENTS.md를 만들어줌.

### 4) 결과 요약

사용자에게 보고할 것:
- pull 받은 commit 개수와 제목들
- skill sync 결과 (신규 N개 / 갱신 N개 / 변화없음 N개)
- 새 프롬프트가 추가됐으면 그 이름과 description 한 줄씩 (`sp prompt list` 출력에서 추출)

## 변형: 풀 리프레시 (사용자가 명시적으로 요청 시만)

사용자가 "완전 재설치", "처음부터 다시" 같이 요청하면:

```bash
./setup.sh        # macOS/Linux
# 또는
.\setup.ps1       # Windows PowerShell
```

→ venv 재확인 + 의존성 재설치 + DB 초기화 + skill sync까지 한 번에. 보통 update만으로 충분하므로 사용자가 명시 요청할 때만.

## 절대 하지 말 것

- ❌ git pull 결과 보지도 않고 "업데이트 완료" 보고
- ❌ `git pull` 충돌 발생 시 임의로 `--force` 또는 reset
- ❌ 사용자 로컬 변경(uncommitted)이 있는데 stash·discard 자동 실행 — 반드시 사용자 확인
- ❌ skill sync 실패해도 무시 — 실패하면 메시지와 함께 보고

## 트러블슈팅 (사용자에게 안내할 것)

| 증상 | 해결 |
|---|---|
| `git pull` 인증 프롬프트가 뜸 | `gh auth login` 다시. macOS는 keychain에 보통 저장됨 |
| `fast-forward only` 거부 | 로컬에 commit이 있음 → `git status` 보고 사용자에게 push할지·rebase할지 묻기 |
| `sp: command not found` | 가상환경 비활성화 — `source .venv/bin/activate` 또는 `.\.venv\Scripts\Activate.ps1` |
| skill sync 후에도 새 명령 안 보임 | Claude Code 재시작 필요 (skill은 세션 시작 시 로드) |

## 빠른 호출 예

```
사용자: "업데이트해줘"
skill:
  1) git fetch origin
  2) git log HEAD..origin/main --oneline
     → "fddee01 docs: ..." "5a7d678 fix: ..." 표시
  3) git pull --ff-only origin main
  4) sp skill sync
     → "신규 1개 + abc, 변화없음 3개" 등
  5) 사용자에게 요약: "최신 commit 2건 받음 (fix·docs)
     + 새 skill 'abc' 추가됨. Claude Code 재시작하면 자연어로 호출 가능"
```

```
사용자: "이미 받았는지 확인만"
skill:
  1) git fetch origin
  2) git log HEAD..origin/main --oneline
  3) 결과 빈 줄이면 "✓ 이미 최신 (마지막 커밋: $(git log -1 --oneline))" 보고
```
