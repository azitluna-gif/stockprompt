---
name: share-prompt
description: stockprompt에 추가한 프롬프트 또는 변경사항을 GitHub에 푸시해 친구들과 공유한다. 자연어 "친구들과 공유해줘", "푸시해", "프롬프트 공유", "내가 만든 거 올려줘" 한 줄로 git add → commit → push 자동 처리. 사용자 명시 승인 + 안전성 점검 후에만 진행.
---

# 프롬프트 공유 워크플로

비개발자가 새 프롬프트를 만든 후 친구들과 공유하고 싶을 때, git 명령 일절 모르고도 자연어 한 줄로 push할 수 있게 한다.

## 필수 동작 (한 흐름)

사용자: "친구들과 공유해줘", "푸시", "내가 만든 거 올려줘" 같은 요청.

### 1) 현재 상태 점검 (Bash 실행)

```bash
git status --short
```

- **변경사항 없으면**: "올릴 변경이 없습니다 — 이미 최신" 보고 후 종료.
- **변경사항 있으면**: 다음 단계로.

### 2) 변경 내용 사용자에게 보고

`git status` 결과를 정리해서 보여주기 (사용자 친화적):

```
변경된 파일 N개:
  📝 새로 만든 프롬프트: prompts/templates/<name>.md.j2
  📝 수정한 파일: README.md
  📝 새 분석 결과: reports/<file>.md (이건 친구들에게 안 올라감 — gitignore)
```

설명 추가:
- `.md.j2` 파일은 새 프롬프트 본체 → 공유 대상
- `reports/` 폴더 파일은 본인 로컬에만 남음 (gitignore)
- `.env`, `.venv/` 같은 시크릿/환경 파일은 절대 push 안 됨

### 3) 시크릿·위험 파일 점검

```bash
git diff --cached --name-only
git diff --name-only
```

**check 항목** (다음 중 하나라도 staged 됐으면 즉시 중단·경고):
- `.env`, `.env.local`, `.env.*` — API 키 누출 위험
- `*token*`, `*secret*`, `*credential*` 패턴
- `data/`, `docs_cache/` — 캐시는 commit 대상 아님
- `.claude/settings.local.json` — 본인 환경 설정
- `.claude/skills/sp-*` — 자동 생성 (gitignore 처리되지만 한 번 더 확인)

발견 시:
> ⚠️ "<file> 이 시크릿/캐시 파일입니다. 이대로 push하면 위험합니다.
>   1) 실수로 만든 거면 `git restore <file>`로 빼주세요
>   2) 정말 필요하면 알려주세요"

→ 사용자 확인까지 대기.

### 4) 사용자 확인 (commit 메시지 + 공유 의사)

변경사항이 안전하면 사용자에게 한 줄로 확인:

```
이대로 공유할게요:
  📝 새 프롬프트: <name> (<description>)
  💬 commit 메시지 (제안): "feat: <name> 프롬프트 추가 - <description>"

OK하시면 push 진행합니다. 메시지 바꾸고 싶으면 알려주세요.
```

사용자가 "OK", "응", "그래", "푸시", "진행" 같이 응답 → 다음 단계.
"잠깐", "메시지 바꿔", "다른 메시지" → 새 메시지 받기.
"취소" → 종료.

### 5) git add + commit + push

**중요**: push 전에 **반드시 `sp skill sync` 한 번 실행** — PROMPTS.md(사람용 카탈로그)와 AGENTS.md(LLM 컨텍스트)를 최신화. 친구가 git pull 받았을 때 새 프롬프트가 카탈로그에 보여야 함.

```bash
# 0) 카탈로그·컨텍스트 갱신
sp skill sync

# 1) 신뢰할 수 있는 파일만 명시적으로 add
git add prompts/templates/*.md.j2     # 새 프롬프트 본문
git add AGENTS.md                     # LLM 컨텍스트 갱신분
git add PROMPTS.md                    # 사람용 카탈로그 갱신분
git add .claude/skills/<손글씨 skill 폴더>/   # 손글씨 skill만 (sp-*는 gitignore라 자동 제외)

# (이미 사용자가 git add . 같이 더 광범위하게 했으면 그대로 두기)

# 2) commit
git -c user.email="<env에서 또는 git config user.email>" -c user.name="<...>" \
  commit -m "<승인된 메시지>"

# 3) push
git push 2>&1
```

> ⚠️ **`git add .` 또는 `git add -A` 사용 금지** — 의도하지 않은 파일까지 들어갈 위험.
> 명시적으로 파일 또는 폴더 지정.

### 6) 결과 보고

성공 시:
```
✓ 푸시 완료
  커밋: <hash 짧게> - <메시지>
  원격: https://github.com/logicalbeat/stockprompt
  
친구들은 다음 명령으로 받아갑니다:
  cd ~/stockprompt
  git pull

또는 친구가 Claude Desktop에서 "업데이트해줘" 자연어로 호출하면 자동.
```

실패 시 (rejected, conflict 등):
```
✗ Push 실패 — 원격에 새 변경이 있어서 충돌
  
해결 방법:
  1) "최신 받기" 자연어 호출 (update skill 활성화 → 자동 rebase)
  2) 그 다음 다시 "공유해줘"
```

→ "update" skill을 연쇄 호출하라고 안내. 또는 사용자가 OK하면 자동으로 update 실행.

## 절대 하지 말 것

- ❌ 사용자 확인 없이 `git push` 진행 (반드시 4단계 확인 후만)
- ❌ `git add .` 또는 `git add -A` 사용
- ❌ `git push --force`, `git reset --hard`, `git clean -f` — 파괴적 명령
- ❌ `.env`, `.env.*`, `data/`, 시크릿 패턴 파일 staged 상태로 push
- ❌ 충돌 발생 시 임의로 자동 해결 (--force, --strategy=ours 등)
- ❌ 친구가 작성 중인 미커밋 변경을 stash/discard 자동

## 안전 가드 (이미 commit된 시크릿 발견 시)

만약 이전에 실수로 commit된 시크릿(`.env` 등)이 보이면 push 중단하고 안내:
- 시크릿은 git history에서 제거가 어렵고, 일단 push되면 회수 불가
- 즉시: 1) push 중단 2) 해당 API 키 revoke 3) 새 키 발급 4) `.env`로 다시
- 자세한 history 정리는 별도 (git filter-repo / BFG 등) — 사용자에게 안내만, 자동 실행 X

## 빠른 호출 예

```
사용자: "새 프롬프트 만들었어, 친구들과 공유해줘"
skill:
  1) git status → 새 prompts/templates/per_band.md.j2 발견
  2) 사용자에게 "공유할 변경 1개: per_band 프롬프트" 보고
  3) 시크릿 점검 → 깨끗
  4) commit 메시지 제안: "feat: per_band 프롬프트 추가 - PER 5년 밴드 비교"
  5) 사용자 "응"
  6) git add prompts/templates/per_band.md.j2 + commit + push
  7) 결과 + 친구들 받는 법 안내
```

```
사용자: "푸시해" (이미 commit한 상태에서)
skill:
  1) git status → 'nothing to commit, working tree clean'
  2) git log @{u}..HEAD --oneline → 로컬에만 있는 commit 발견
  3) 사용자에게 "이미 commit된 N건이 push 안 됨 — 그대로 push할까요?" 확인
  4) git push
```

```
사용자: "공유해줘"
skill:
  1) git status → .env 변경 발견 (사용자가 KRX 비밀번호 바꿈)
  2) ⚠️ "⚠️ .env에 시크릿이 있어 push하면 안 됩니다.
        실수로 staged 됐으면 'git restore .env' 또는 자연어로 '.env 빼줘'"
  3) 사용자가 빼면 다시 점검 후 진행
```
