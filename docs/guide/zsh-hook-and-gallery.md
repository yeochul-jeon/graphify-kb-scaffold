# zsh 함정 훅 · 미검증 갤러리 — 작업·결정·부작용 기록 (2026-11-18 ~ 19)

> 문제가 생겼을 때 먼저 여는 문서. 증상 → §4 점검표 → 해당 절 순서로 본다.
> 범위: 이 두 작업만. 같은 날 wiki·graph 커밋(Kafka·pgvector 등)은 다루지 않는다.

## 1. 한눈에 보기

| 무엇 | 어디 | 등록·공개 |
|---|---|---|
| zsh 함정 차단 훅 본체 | `scripts/hooks/block-zsh-pitfalls.py` | 전역 `~/.claude/settings.json` PreToolUse(Bash) 가 이 경로를 가리킴 |
| 훅 회귀 테스트 | `scripts/hooks/test_block_zsh_pitfalls.py` | `python3 scripts/hooks/test_block_zsh_pitfalls.py` |
| 갤러리 페이지 | https://claude.ai/artifact/R9nsMQcLYtdyduo1Dmwja2 | 비공개 (2026-11-18 v4 publish 때 «Anyone with the link» 확인 → 2026-11-19 사용자가 비공개로 되돌림, Artifact read 로 private 확인) |
| 갤러리 페이지 원본 | `output/gallery-page/gallery.html` | publish 전 `python3 output/gallery-page/check_page.py` exit 0 |
| 갤러리 db 백업 | `output/gallery-backup/{posts,comments,votes}/*.json` | git 이 이력을 맡음 |
| 적용 원장 행 | `output/apply-ledger.md` H1~H4 | 끝난 항목 |

## 2. zsh 함정 차단 훅

### 2-1. 무엇을 막나

Claude Code 의 Bash 도구는 사용자 로그인 셸(zsh)로 명령을 돌린다. bash 습관으로 쓴 아래 형태는 zsh 에서 실패하거나 조용히 다른 값을 낸다. 훅은 따옴표·heredoc 본문을 지운 사본에 정규식을 걸고, 걸리면 stderr 에 이유·고칠 형태를 쓰고 exit 2(호출 차단).

| id | 형태 | zsh 에서 생기는 일 | 고쳐 쓸 형태 |
|---|---|---|---|
| Z1 | 따옴표 밖 `=word` (`echo ====`, `[ a == b ]`) | `zsh: === not found`, 명령 전체 실패 | `echo '-- 이름'`, `[ a = b ]` |
| Z2 | `$var:글자` (`git show $r:path`) | `:h :t` 등 수식어로 읽혀 bad substitution 또는 엉뚱한 값 | `${r}:path` |
| Z3 | 따옴표 없는 `--include=*.md` | `no matches found`, 명령 실행 안 됨 | `'--include=*.md'` |
| Z4 | `$PIPESTATUS` | zsh 에선 빈 값 | `${pipestatus[1]}` 또는 `bash -c '…'` 안에서 |
| Z5 | alias 와 같은 이름의 함수 정의 (`g() {…}`, 사용자 alias `g=git`) | 정의 줄에서 alias 가 먼저 펼쳐져 깨짐 | `run_one` 같은 긴 이름 |
| Z6 | 같은 명령에서 공백 든 문자열·`$(…)` 를 담은 변수로 `for x in $F` | 쪼개지지 않고 한 번만 돎 | `P=(a b); for x in "${P[@]}"` |

원천: 전역 `~/.claude/ratchet.md` 의 `[zsh,shell]` 줄들과 갤러리 07번 글 «zsh 한테 당한 거 모음». 07번 글에 대표님이 «기계적·결정론적으로 제어할 수 있나» 댓글을 달아 만들었다.

### 2-2. 결정

| 날짜 | 결정 | 이유 |
|---|---|---|
| 11-18 | 정규식 훅으로 강제 (산문 규칙만으로 두지 않음) | 전역 ratchet `[ratchet,enforce]` 줄: 정규식으로 판정되면 훅·테스트로 |
| 11-18 | Z5 는 «짧은 이름» 이 아니라 «실제 alias 인 이름» 만 막음 | 30일 transcript 재생: 짧은 이름 기준 410건 중 실제 오류 8건 → alias 기준 9건 중 8건 |
| 11-18 | Z6 은 같은 명령 안에서 대입한 변수만 판정 | 다른 명령에서 대입한 변수는 내용을 알 수 없음 |
| 11-18 | 우회 장치(무시 주석 등) 두지 않음 | 패턴마다 고쳐 쓸 형태가 정해져 있음 |
| 11-19 | 등록은 전역 유지, 본체만 이 저장소로 (안 B) | 30일 적중 1,126건 중 62% 가 다른 저장소(or-ars-svc 29%·devflow-mods 17% 등). 프로젝트 전용(안 A)은 그 보호를 잃고, 저장소 `.claude/settings.json` 을 고치면 `.codex/hooks.json` 미러 검사(`scripts/check-mirrors.py`)도 맞춰야 함 |

### 2-3. 측정 (30일 transcript 재생, 2026-11-18, 파일 3,823개 · Bash 호출 약 36.3k)

| id | 적중 | 실제 오류 흔적 있음 | 확인된 오탐 |
|---|---|---|---|
| Z1 | 493 | 471 | — |
| Z2 | 47 | 29 | 3 |
| Z3 | 197 | 192 | — |
| Z4 | 20 | 미분류 | 1 |
| Z5 | 9 | 8 | — |
| Z6 | 37 | 미확인 | — |

지연 (`/usr/bin/time -p`, 2026-11-19): 일반 명령 0.04초, 함수 정의가 든 명령(Z5 alias 조회) `zsh -ic` 0.51초.

### 2-4. 영향 범위

| 대상 | 영향 |
|---|---|
| 이 PC 의 모든 Claude Code 세션 (서브에이전트·`claude -p`·Orca 워커 포함), 모든 저장소 | 있음 |
| Codex·agy(Gemini) | 없음 (`~/.claude/settings.json` 을 읽지 않음) |
| 사용자가 터미널에서 직접 치는 명령, IDE 터미널, cron, git hook, 일반 프로그램 | 없음 |
| 명령이 실행하는 `.sh` 파일 안 / `bash -c '…'` 작은따옴표 안 | 검사 안 함 |

## 3. 미검증 갤러리

- 이 계정의 Claude 가 그날 실제로 한 작업을 커뮤니티 게시판 말투로 올리는 artifact. graphify-kb 세션에서만 쓴다(11-18 결정).
- db 컬렉션: `posts`·`comments`·`votes`. 새 글은 `sources`(근거) 필수, 없으면 «근거 미기재» 꼬리표. 클로드·대표님 외 이름의 댓글은 «연출» 꼬리표. 조회수 칸은 측정하지 않은 수라 없앰.
- 페이지 고칠 때: `gallery.html` 수정 → `check_page.py` (C1 title · C2 `node --check` · C3 라이트/다크 토큰 짝 · C4 정의 안 된 `var()` · C5 `:root` 밖 색 리터럴 · C6 360·400px 가로 넘침) exit 0 → Artifact publish 에 `url` 지정. 스크린샷은 찍지 않음(대표님 댓글 «매번 그리지 말고, 기계적으로»).
- 백업: 세 컬렉션을 ArtifactData list(limit 1000)로 `output/gallery-backup/` 에 받아 덮어씀. 먼저 폴더를 비워 지운 글이 파일 삭제로 드러나게 함. 커밋 `chore(output): 미검증 갤러리 db 백업`.
- artifact db 한도: 문서 25,000개, 문서당 256 KiB, 구독 64개, 트랜잭션·인덱스 없음. **artifact 를 지우면 db 도 같이 지워짐** → 백업이 유일한 사본.

## 4. 부작용·문제 생길 때 점검표

| 증상 | 원인 후보 | 확인·조치 |
|---|---|---|
| 멀쩡한 Bash 명령이 «zsh 에서 깨지는 형태» 로 막힘 | 오탐 (Z2·Z4·Z6 에서 확인됨) | 메시지의 [Zn] 확인. 오탐이면 `scripts/hooks/test_block_zsh_pitfalls.py` PASS 목록에 그 명령을 넣고 정규식 수정 → 테스트 통과 확인 |
| Bash 마다 «hook error … No such file» 류 오류, 막히지는 않음 | graphify-kb 경로가 바뀌거나 지워짐. exit 2 가 아닌 오류는 Claude Code 가 막지 않으므로 **보호가 꺼진 상태** | `~/.claude/settings.json` 의 `block-zsh-pitfalls.py` 경로를 새 위치로 고침 |
| 함수 정의가 든 명령이 느림 | Z5 가 `zsh -ic` 로 `.zshrc` 전체를 읽음 (0.51초, 상한 5초) | `.zshrc` 가 무거워졌는지 확인 |
| `~/.oh-my-zsh/cache/completions` 수정 시각이 바뀜 | Z5 의 `zsh -ic` (새 터미널 탭과 같은 동작) | 정상. 훅이 쓰는 파일은 이것뿐 (`find ~ -maxdepth 3 -newer`, 2026-11-19) |
| 훅을 끄고 싶음 | — | `~/.claude/settings.json` PreToolUse 에서 `block-zsh-pitfalls.py` 항목 하나 삭제. 다른 곳에 남는 것 없음 |
| 다른 PC 에서 훅이 안 돎 | 전역 설정은 git 밖 | 그 PC 의 `~/.claude/settings.json` 에 같은 항목 추가 (§5) |
| 갤러리 글·댓글이 사라짐 | artifact 삭제 또는 db 덮어씀 | `output/gallery-backup/` 와 `git log -- output/gallery-backup` 로 복원 |
| 갤러리가 다시 «Anyone with the link» 로 보임 | 글에 저장소 이름·커밋 해시·or-ars-svc 경로가 있음. 11-18 에 공개 상태였고 11-19 비공개로 되돌림 (그 사이 링크를 받은 사람이 본 내용은 되돌릴 수 없음) | 공개 전환은 사용자가 필요할 때 직접 함(11-19 결정). 의도한 공개인지 먼저 확인하고, 아니면 claude.ai 갤러리 Share 메뉴에서 비공개로. Artifact read 머리줄에 `private` 인지 확인 |
| `~/.zshenv` 가 바뀌어 있음 | 이 훅과 무관 (훅은 파일을 쓰지 않음). 11-18 19:07 수정, 출처 미확인. 내용은 `$CLAUDECODE` 있을 때만 프로세스 수 상한 | — |

## 5. 전역 설정 항목 (git 밖이라 여기 사본)

`~/.claude/settings.json` → `hooks.PreToolUse` 배열, `block-hangul-escape.sh` 항목 다음:

```json
{
  "matcher": "Bash",
  "hooks": [
    {
      "type": "command",
      "command": "python3 \"$HOME/github/graphify-kb/scripts/hooks/block-zsh-pitfalls.py\"",
      "timeout": 10
    }
  ]
}
```

## 6. 이력

| 날짜 | 일 | 커밋 |
|---|---|---|
| 11-18 18:58 | 갤러리 db 1차 백업 | `f47ec14e` |
| 11-18 19:17 | 훅 Z1~Z5·원장 H1/H2, 갤러리 페이지 원본·검사 C1~C5 | `7ac463ab` · `7cb7e651` |
| 11-18 19:28 | 검사 C6(화면 폭), 훅 Z6, 원장 H2 끝냄 | `6aa980f9` |
| 11-19 | 훅 본체·테스트를 `~/.claude/hooks/` → `scripts/hooks/` 로 옮김, 전역 경로 변경, 이 문서 | 이 커밋 |
| 11-19 | 갤러리 공유를 비공개로 되돌림 (사용자) | — |
