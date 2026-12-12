# 지식그래프 통합 가이드 (`/graphify`)

> 이 가이드는 `graphify-out/` 지식그래프가 무엇이며, 어떻게 만들고 활용하는지 설명합니다.
> 슬래시 커맨드 전체 목록은 [docs/guide/commands.md](commands.md)를 참고하세요.

---

## 설치

### 기본 설치 (권장: pipx)

```bash
pipx install graphifyy          # pipx 없으면: brew install pipx
# 또는 pip (macOS Sonoma 이상에서 PEP 668 오류 시 → troubleshooting.md 3번)
pip install graphifyy
```

### 선택 extras

| extras | 설치 명령 | 활성화 기능 |
|---|---|---|
| `[video]` | `pipx install 'graphifyy[video]'` | MP4 · MOV · MKV · WebM · AVI · MP3 · WAV · M4A · OGG · YouTube URL |
| `[office]` | `pipx install 'graphifyy[office]'` | DOCX · XLSX |

### 이 프로젝트에서 사용하는 방법

`bash scripts/graphify-bootstrap.sh` 를 실행하면 `graphifyy` 설치 + Python 인터프리터 경로 감지 (`graphify-out/.graphify_python`)를 한 번에 처리합니다.

> **주의: `graphify install` / `graphify claude install` 실행 금지**  
> 상위 graphify v0.4.13+는 설치 후 `graphify install` 명령으로 `CLAUDE.md` / `.claude/settings.json` 에 훅을 자동 주입합니다.  
> 이 프로젝트는 이미 커스텀 설정을 보유하므로, 위 명령을 실행하면 **기존 파일이 덮어써집니다**.  
> 신규 저장소에서 graphify를 처음 통합할 때만 사용하세요.
> 이 문서를 가진 저장소(graphify-kb·scaffold·scaffold 로 만든 저장소)는 모두 이미 설정돼 있어 이 예외에 해당하지 않는다 — `AGENTS.md` 「`graphify install` 실행 금지」.

---

## graphify란?

**graphify**는 볼트 전체 파일을 읽어 **노드·엣지 지식그래프**로 변환하는 외부 도구입니다.

> 중요: graphify는 이 저장소에 포함된 코드가 아닙니다. `~/.claude/skills/graphify/SKILL.md`가 관리하는 외부 `graphifyy` pip 패키지 (v0.4.13+, MIT 라이선스)입니다. 설치는 `bash scripts/graphify-bootstrap.sh` 로 처리합니다.

### 왜 필요한가?

| 볼트 규모 | graphify 없이 | graphify 있으면 |
|---|---|---|
| ~10개 파일 | wiki/index.md 한 번 읽으면 충분 | 큰 차이 없음 |
| ~60개 파일 | 관련 파일을 일일이 찾아야 함 | god nodes/communities로 핵심 파악 |
| 100개+ 파일 | Claude가 전체 컨텍스트를 읽다가 한계 도달 | graphify query로 관련 source_file을 좁힌 뒤 필요 시 GRAPH_REPORT.md로 전체 지도 파악 |

이 볼트가 지금 어느 구간인지, 노드·엣지·커뮤니티가 몇 개인지는 `graphify-out/GRAPH_REPORT.md` 를 직접 본다. **수치는 여기에 옮겨 적지 않는다** — 재빌드마다 바뀌므로 사본은 반드시 낡는다 (`docs/architecture.md` 산출물 표와 같은 규율).

---

## 출력 산출물

모든 산출물은 `graphify-out/` 에 저장됩니다.

| 파일 | 역할 |
|---|---|
| `graph.html` | 브라우저에서 볼 수 있는 인터랙티브 지식그래프 |
| `GRAPH_REPORT.md` | god nodes · 커뮤니티 요약 · Knowledge Gaps (query 결과 이후 전역 지형이 필요할 때 확인) |
| `graph.json` | 노드·엣지 전체 데이터 (GraphRAG · 외부 도구 연동). **2026-12-12 부터 git 추적 안 함** — 빌드가 만드는 로컬 파일 |
| `semantic-layer.json` | git 추적. graph.json 가운데 `graphify update` 가 다시 만들 수 없는 부분(LLM 추출 노드·링크·hyperedge, 그 원천 문서의 AST 노드·링크). graph.json 이 없으면 `graphify-build.sh` 가 이것으로 복원 — 아래 «graph.json 추적 해제와 semantic 층» |
| `cache/*.json` | SHA256 기반 LLM 응답 캐시 (중복 호출 방지) |
| `transcripts/` | 영상·오디오 파일 전사(transcription) 캐시 (`[video]` extras 사용 시) |
| `.graphify_python` | 인터프리터 경로 캐시 (`scripts/graphify-bootstrap.sh` 생성) |

### `graph.html` — 인터랙티브 시각화

브라우저에서 볼 수 있는 PyVis 기반 지식그래프입니다.

```bash
open graphify-out/graph.html
```

- 노드를 클릭하면 연결된 개념이 강조됩니다.
- 드래그로 레이아웃을 조정할 수 있습니다.
- 연결이 많은 god nodes가 중앙에 위치합니다.

### 2. `GRAPH_REPORT.md` — LLM + 사람 읽기용 요약

가장 자주 참조하는 파일입니다. 다음 내용을 담고 있습니다:

- **God Nodes** (연결 수 기준 핵심 추상 10개)
- **22개 Community 목록** (코드 클러스터별 설명 + 구성 노드)
- **Knowledge Gaps** (고립된 노드, 저응집 커뮤니티)
- **Surprising Connections** (예상치 못한 연결 관계)
- **Suggested Questions** (그래프가 답하기 좋은 질문)

```bash
# query 결과로 전역 지형이 더 필요할 때 확인한다
cat graphify-out/GRAPH_REPORT.md
```

### 3. `graph.json` — 기계 읽기용

GraphRAG, 외부 도구, 커스텀 스크립트와 연동할 때 사용합니다.
모든 노드와 엣지의 메타데이터(파일 경로, 신뢰도, 관계 유형)가 담겨 있습니다.

#### graph.json 추적 해제와 semantic 층 (2026-12-12, 원장 G2)

graph.json 이 GitHub 50MiB 경고를 넘어(57MB) git 추적을 끊었습니다. 대신 `graphify-out/semantic-layer.json`(약 9MB)을 추적합니다. 경위·시험 결과: `docs/plan/plans/2026-12-12-g2-graph-json-semantic-layer.md`.

- **`graphify update` 를 직접 돌리지 말고 `bash scripts/graphify-build.sh` 를 씁니다.** 빌드 스크립트만 층 복원·대조(check)·내보내기(export)를 합니다. graph.json 이 없는 체크아웃에서 `graphify update` 를 직접 돌리면 경고 없이 AST 만 있는 그래프가 생깁니다.
- **`/graphify` 로 LLM 추출을 한 뒤에는 `bash scripts/graphify-build.sh` 를 한 번 돌려** 새 semantic 노드를 층으로 내보내고 함께 커밋합니다.
- **새 클론·새 PC**: `bash scripts/graphify-bootstrap.sh` → `bash scripts/graphify-build.sh`. graph.json 이 없으면 층에서 복원하고 `update` 를 한 번 더 돌립니다. 이때 커뮤니티 번호가 새로 매겨져 `.graphify_labels.json` 의 이름이 허브 이름으로 바뀝니다(경고 줄이 찍힘) — 라벨 파일 변경은 커밋 전에 확인합니다.
- **층이 밖에서 바뀌면 멈춥니다**: `.semantic_layer_sha`(ignore) 와 층 파일 해시가 다르면 빌드가 exit 1. graph.json 에만 있는 semantic 데이터가 없는지 확인한 뒤 `SEMANTIC_LAYER_RESTORE=1 bash scripts/graphify-build.sh` 로 백업(`graphify-out/<시각>-pre-layer-restore/`, 옛 층 `old-layer.json` 포함) 후 복원합니다.
- **semantic 데이터가 빠지면 멈춥니다**: 원천 파일 이름 바꾸기·삭제 등으로 층의 레코드가 그래프에서 빠지면 빌드가 exit 1 하고 `graphify-out/.semantic_layer_loss.txt` 에 원천별 손실을 씁니다. 이름을 바꾼 파일이면 `/graphify --update` 로 새 경로를 다시 추출해야 semantic 노드가 돌아옵니다. 손실을 받아들일 때만 `SEMANTIC_LAYER_ACCEPT_LOSS=graphify-out/.semantic_layer_loss.txt bash scripts/graphify-build.sh`(목록에 든 원천의 손실만 수락).
- **되돌리기 사본**: 빌드가 check·export 까지 성공하면 그 graph.json 을 `graphify-out/.graph.prev.json`(ignore)에 둡니다. check 가 실패하면 원인(예: 이름 바꾼 파일)을 되돌린 뒤 `cp graphify-out/.graph.prev.json graphify-out/graph.json` 하고 다시 빌드합니다. 실패한 빌드를 다시 돌려도 이 사본은 바뀌지 않습니다.
- **worktree**: 새 worktree 에는 graph.json 이 없습니다. 2026-12-12(원장 G4)부터 빌드가 main 체크아웃의 `.graph.prev.json`(없으면 graph.json)을 이 worktree 의 층으로 대조한 뒤 자동으로 복사해 복원·라벨 초기화를 피합니다(«▶ worktree — main 체크아웃의 그래프(…)를 복사» 줄). main 그래프가 이 worktree 의 층을 담지 못하면 «복원 경로로 감» 줄과 함께 기존 복원으로 갑니다 — 그때는 라벨 파일 변경을 커밋하지 않습니다.
- 추적 해제 이전 커밋을 checkout 하면 git 이 ignore 된 로컬 graph.json 을 그 커밋의 것으로 덮습니다. 돌아온 뒤에는 `cp graphify-out/.graph.prev.json graphify-out/graph.json` 으로 마지막으로 성공한 빌드의 graph.json 을 되살립니다 — 그대로 빌드하면 복원 경로를 타서 라벨이 지워집니다.

---

## 최초 빌드

Claude Code 세션에서:

```
/graphify .
```

또는:

```
/graphify
```

처음 실행 전 준비:
1. `bash scripts/graphify-bootstrap.sh` — `graphifyy` 설치 + 인터프리터 경로 저장 (Python 3.10+ 필요).
2. `/graphify .` 실행 시 볼트 전체 파일을 스캔합니다 (시간이 다소 걸릴 수 있습니다).
3. `graphify-out/` 디렉토리에 산출물이 생성됩니다 (아래 "출력 산출물" 참고).
4. 이미 있는 저장소를 새로 clone 했다면 `/graphify .` 대신 `bash scripts/graphify-build.sh` — 추적 중인 `semantic-layer.json` 에서 graph.json 을 복원합니다(LLM 호출 없음).

완료 후 확인:

```bash
open graphify-out/graph.html
```

---

## 재빌드 방법

파일을 추가하거나 수정한 뒤에는 그래프를 업데이트해야 합니다.

### 방법 1: 증분 재빌드 (권장)

변경된 파일만 처리해 빠르게 업데이트합니다.

```
/graphify . --update
```

또는 LLM 없는 증분 재추출 wrapper:

```bash
bash scripts/graphify-build.sh
```

> AGENTS.md 규칙: 코드 파일을 수정한 뒤에는 이 명령을 실행해 그래프를 최신 상태로 유지하세요. `graphify update` 만 따로 부르면 DIGEST·backlinks 재생성이 빠집니다 — 아래 §.md 논문 판정과 빌드 경로.

### 방법 2: 전체 재빌드

캐시를 무시하고 처음부터 다시 빌드합니다.

```
/graphify . --wiki
```

### 어떤 방법을 언제?

| 상황 | 방법 |
|---|---|
| 파일 몇 개 추가/수정 | 증분 재빌드 (`--update`) |
| 대량 파일 변경 (50개+) | 전체 재빌드 (`--wiki`) |
| 그래프 이상하게 느껴질 때 | 전체 재빌드 |
| 코드 수정 후 AGENTS.md 지시 | `bash scripts/graphify-build.sh` |

### .md 논문 판정과 빌드 경로

graphify 는 `.md` 앞 3,000자에서 논문 신호(`arxiv`·`abstract`·`doi:`·arXiv ID `1706.03762` 형태 등 13종) 중 3개 이상이 맞으면 그 파일을 `paper` 로 분류합니다. 0.9.95 까지 `graphify update`(LLM 없는 증분 재추출)는 `paper` 를 건너뛰어서, arXiv 원문을 담은 md 가 경고 없이 그래프에서 빠졌습니다 — 2026-10-25 에 6건을 발견했습니다(계획 `docs/plan/plans/2026-10-25-graphify-paper-misclassification.md`, upstream https://github.com/Graphify-Labs/graphify/issues/4750).

- **현재(2026-11-08~)**: 엔진을 **0.9.96 으로 고정**했습니다(`scripts/graphify-bootstrap.sh` 설치 줄 4곳). 0.9.96 부터 `update` 가 `paper` 로 분류된 `.md`·`.mdx`·`.qmd` 도 추출하므로(분류 자체는 그대로), `scripts/graphify-build.sh` 는 `scripts/graphify-py.sh -m graphify update .` 를 직접 부릅니다. 그동안 쓰던 런처 `graphify-update-md-doc.py`(`_looks_like_paper` 몽키패치)는 같은 날 삭제했습니다. 검토: `docs/research/graphify-0.9.96-upgrade-review.md`.
- **가드**: `python3 scripts/lint-metrics.py --check` 가 「노드 0 md」(그래프에 노드가 없는 `raw/**`·`wiki/concepts`·`wiki/topics` md)를 출력하고, 1건이라도 있으면 exit 1 입니다. 정의는 `wiki/_meta/weather.md` §측정 정의 「노드 0 md」.
- **버전을 올리지 않은 이유(0.9.97~)**: 2026-11-08 질문 20개 비교에서 0.9.103·0.9.104 는 정답 페이지 5/20, 0.9.96 은 8/20(0.9.68 과 같음)이었습니다(`graphify query --budget 1500`, 검토 문서 §7).

**엔진을 올릴 때 확인 (probe 시험)** — `lint-metrics.py --check` exit 0 만으로는 판별되지 않습니다. 기존 논문 md 는 이미 노드가 있고, 같은 사본의 두 번째 빌드는 재추출을 하지 않기 때문입니다(2026-11-08, 버그가 있는 0.9.68 에서도 통과). 대신:

1. 논문으로 분류되는 md 를 새 이름으로 복사합니다 — 예: `cp raw/arxiv-harness-design-coding-agents-abstract.md raw/zz-paper-probe.md`.
2. `bash scripts/graphify-build.sh` 후 `graph.json` 에서 `source_file` 에 `zz-paper-probe` 가 든 노드 수를 셉니다. 0 이면 새 버전이 논문 md 를 다시 빠뜨립니다(0.9.68 런처 없이 0, 0.9.96 은 4).
3. 복사본을 지우고 다시 빌드합니다.

같은 비교를 탐색 품질에도 합니다: 최근 `output/answer-*.md` 의 `> 질문:`·`> 참조:` 줄로 질문 20개를 뽑아 새 버전에서 `graphify query` 결과에 참조 페이지가 나오는지 셉니다.

---

## /graphify 하위 명령

### `/graphify add <URL>`

URL 자료를 바로 그래프에 추가합니다.

```
/graphify add https://example.com/article
```

### `/graphify query "질문"`

그래프 구조 기반으로 질의합니다.

```
/graphify query "Circuit Breaker와 가장 연결된 개념은?"
```

### `/graphify path A B`

두 노드 사이의 최단 경로를 찾습니다.

```
/graphify path "kafka" "circuit-breaker"
```

### `/graphify explain <노드명>`

특정 노드의 연결 관계와 커뮤니티 역할을 설명합니다.

```
/graphify explain "Claude Code Harness"
```

### `--watch` 모드

파일 변경을 감지해 자동으로 증분 재빌드합니다.

```
/graphify . --watch
```

### `--obsidian` 모드

Obsidian Graph View와 호환되는 형식으로 출력합니다.

```
/graphify . --obsidian
```

### `--mode deep`

심층 분석 모드로 빌드합니다. LLM 호출 횟수가 증가해 더 세밀한 관계를 추출합니다 (비용 주의).

```
/graphify . --mode deep
```

### 내보내기 플래그

```
/graphify . --svg       ← SVG 그래프 이미지 내보내기
/graphify . --graphml   ← GraphML 형식 (Gephi, yEd 등 외부 도구 호환)
/graphify . --neo4j     ← Neo4j 가져오기 파일 생성
```

---

## 지원 입력 타입

graphify는 아래 파일 형식을 모두 그래프 노드로 처리합니다.

| 카테고리 | 형식 |
|---|---|
| **코드** | Python, TypeScript, JavaScript, Go, Rust, Java, C/C++, Ruby, C#, Kotlin, Scala, PHP, Swift, Dart, Lua, Zig 등 20+ 언어 |
| **문서** | Markdown, 텍스트, RST, DOCX, XLSX, PDF |
| **이미지** | PNG, JPG, WebP, GIF |
| **영상·오디오** | MP4, MOV, MKV, WebM, AVI, M4V, MP3, WAV, M4A, OGG (`[video]` extras 필요) |
| **URL** | YouTube URL (`[video]` extras 필요) |

---

## CLAUDE.md 자동 통합

`CLAUDE.md`에는 두 가지 graphify 관련 규칙이 있습니다:

**규칙 1**: 아키텍처·코드베이스·개념 질문 전에 `scripts/graphify-py.sh -m graphify query "<질문>" --budget 1500`을 먼저 실행합니다(파일 목록·설정값 확인은 제외).

**규칙 2**: `.claude/settings.json`의 PreToolUse 훅이 Glob/Grep 호출 시 query-first 탐색을 자동 유도합니다.

탐색 순서: `graphify query` → query 결과의 `source_file` → 필요 시 `wiki/index.md` 태그 프리페이스 → 필요 시 `graphify-out/GRAPH_DIGEST.md` → 최후에 `GRAPH_REPORT.md`.

---

## 비용 관리

### `graphify-out/cost.json`

각 빌드 세션의 LLM 호출 비용을 기록합니다.

```bash
cat graphify-out/cost.json
```

### `graphify-out/cache/`

동일 파일의 LLM 응답을 해시 기반으로 캐시합니다.
파일 내용이 변경되지 않으면 캐시를 재사용하므로 비용이 들지 않습니다.
현재 캐시 파일 수: ~140개 (`graphify-out/cache/*.json`)

### 비용 절약 팁

- 전체 재빌드보다 증분 재빌드(`--update`)를 우선 사용하세요.
- 여러 파일을 수정한 뒤 한 번에 재빌드하세요 (파일마다 재빌드하지 않고).
- `--watch` 모드는 편리하지만 빈번한 저장 시 비용이 누적될 수 있습니다.

---

## 볼트 그래프 상태는 어디서 보나

🔴 **수치를 이 문서에 옮겨 적지 않는다.** 재빌드마다 바뀌므로 사본은 반드시 낡는다 — 실제로 이 절은 2026-04-14 값(`372 노드 · 644 엣지 · 22 커뮤니티` · `138 파일`)을 4개월간 들고 있었고, 2026-08-17 시점 실측은 노드가 **17배 이상**이었다.

`graphify-out/GRAPH_REPORT.md` 를 직접 본다. 거기 실리는 항목은 이렇다:

- 처리한 파일 수 · 단어 수 (`## Corpus Check`)
- 노드 · 엣지 · 커뮤니티 수 (`## Summary`)
- Top God Nodes (연결이 가장 많은 노드)
- Knowledge Gaps (고립 노드 — 연결 개선 여지)

빠른 요약만 필요하면 `graphify-out/GRAPH_DIGEST.md` (≤80줄).

---

## 관련 문서

- [docs/architecture.md](../architecture.md) — 전체 시스템 구조에서 graphify의 위치
- [docs/guide/commands.md](commands.md) — 전체 슬래시 커맨드 레퍼런스
- [docs/guide/troubleshooting.md](troubleshooting.md) — graphify 설치·실행 오류 해결
- [graphify-out/GRAPH_REPORT.md](../../graphify-out/GRAPH_REPORT.md) — 현재 그래프 상태 (자동 생성)

---

## 업스트림 레퍼런스

이 프로젝트가 사용하는 graphify 상위 소스 (스킬 포크 기준 v0.9.40, MIT 라이선스, 2026-09-23 기준):

| 링크 | 내용 |
|---|---|
| [github.com/safishamsi/graphify](https://github.com/safishamsi/graphify) | 공식 GitHub 저장소 (README · CHANGELOG · Issue) |
| [pypi.org/project/graphifyy/](https://pypi.org/project/graphifyy/) | PyPI 패키지 (패키지명 `graphifyy`, double-y) |
| [graphify.net/kr/](https://graphify.net/kr/) | 공식 홈페이지 (한국어) |
| [github.com/sponsors/safishamsi](https://github.com/sponsors/safishamsi) | 후원 |

> ⚠️ **정본 graphify-kb 에서만** — `scripts/check-mirrors.py` 가 없는 저장소(scaffold·scaffold 로 만든 저장소)에서는 스킬을 고치지 않는다. graphify-kb 에서 고친 뒤 graphify-kb 쪽에서 `sync-scaffold.sh --target <그 저장소>` 로 밀어 넣는다.
>
> graphify 스킬 수정 시: `.claude/skills/graphify/SKILL.md` (core) 와 `.claude/skills/graphify/references/*.md` (8분할 lazy-load) 를 직접 편집하세요.

## 전역 스코프 금지

graphify 스킬은 **repo-local 사본만** 쓴다. 사용처 3곳은 각자 사본을 갖는다:
`graphify-kb`(포크) · `graphify-kb-scaffold`(sync 대상) · `NextStyle/wiki`(바닐라).

### 왜 금지인가

`graphify install` 을 `--project` 없이 실행하면 CLI 가 두 가지를 **전역에** 만든다
(`graphify/__main__.py:656-657`):

| 산출물 | 영향 |
|---|---|
| `~/.claude/skills/graphify/` | graphify 를 안 쓰는 **모든 프로젝트**에 스킬이 로드됨 |
| `~/.claude/CLAUDE.md` 등록 블록 | 하드코딩된 전역 경로가 모든 세션 컨텍스트에 주입됨 |

게다가 전역 사본이 프로젝트 오버라이드를 **가린다**. 2026-08-10 조사에서
이 프로젝트가 자기 포크(0.4.12)가 아니라 전역(0.8.39)으로 돌고 있던 것이 확인됐다.

### 재발 이력과 방어선

2026-04-16 커밋 `8093488` 이 전역 스킬·CLAUDE.md 블록을 제거했으나 6월에 되살아났다.
원인 사슬: CLI 가 `install`/`uninstall`/`hook-check`/`hook-guard` 를 뺀 **모든 명령**에서 버전을 대조해
`Run 'graphify install' to update` 경고를 띄운다(0.9.68 `__main__.py:594-600` `_silent_cmds`) → 프로젝트 규칙이
강제하는 `graphify-build.sh`(내부적으로 `graphify update`)마다 경고가 뜸 → 지시대로 실행 → 전역 부활.

방어선 3중으로 설계했으나, 현재 이 PC 에서 동작하는 것은 1번(전역 스킬 없음)뿐이다. 2·3번 훅은 없다(2026-11-14 확인: `~/.claude/hooks/` 에 차단 훅 파일 없음, `~/.claude/settings.json` 에 `block-global-graphify`·`skills/graphify` 0건).
1. **원인 제거** — 전역 스킬(`~/.claude/skills/graphify/`)을 두지 않는다. CLI 의 버전 경고는 전역 스킬 경로의 `.graphify_version` 만 대조하므로(`graphify/__main__.py` `_check_skill_version`), 전역 스킬이 없으면 포크 버전과 무관하게 경고가 뜨지 않는다.
2. **차단** — 전역 `~/.claude/hooks/block-global-graphify-install.sh` (PreToolUse/Bash). **(이 PC 에 없음)**
   `--project`·`--help`·`-h` 없는 `graphify install` 을 exit 2 로 막는다.
3. **탐지** — 전역 SessionStart 훅이 `~/.claude/skills/graphify` 존재 시 경고한다. **(이 PC 에 없음)**
   터미널에서 직접 친 경우처럼 (2)가 못 보는 경로를 잡는다.

### upstream 버전 추적 · 재포크 절차

> ⚠️ **이 절 전체는 정본 graphify-kb 에서만 수행한다** — `scripts/check-mirrors.py` 가 없는 저장소(scaffold·scaffold 로 만든 저장소)에서는 아래의 스킬 재작성·`check-mirrors.py` 실행·`.agents/` 복사·`sync-scaffold.sh` 실행을 하나도 하지 않는다.

`regen-graphify-skill.sh` 는 `8093488` 에서 삭제됐다. 수동 절차:

```bash
graphify --version                     # upstream 현재 버전
cat .claude/skills/graphify/.graphify_version   # 포크 기준 버전
```

다르면 재포크한다 — upstream 원본을 가져와 **델타 3종만** 재적용:

1. **Step 1 탐지 블록** → `bash scripts/graphify-bootstrap.sh --root-stdin` 에 경로를 quoted heredoc(`<<'GRAPHIFY_ROOT_EOF'`) 본문으로 넘기는 블록.
   경로를 명령줄에 치환하지 않는다(upstream 0.9.68 #3742 와 같은 이유).
   Interpreter guard 블록도 `[ -f graphify-out/.graphify_python ] || bash scripts/graphify-bootstrap.sh`.
2. **인터프리터 호출** → `$(cat graphify-out/.graphify_python)` 및 bare `python3` 을
   `scripts/graphify-py.sh` 로 치환.
3. **잔여 `$(...)`** 제거 — `PROJECT_ROOT=$(cat ...)`, `LOCAL_PATH=$(graphify clone ...)` 처럼
   값을 셸 변수에 담는 곳은 "출력해서 읽고 직접 치환" 방식으로 바꾼다.
   **예외** — `references/add-watch.md` 의 `"$(cat graphify-out/.graphify_root)"` 는 남긴다.
   경로를 읽어 명령줄에 직접 치환하면 경로 속 `$(...)` 가 실행된다(upstream 0.9.68 #3742).
   승인 프롬프트 1회를 보안과 바꾼 것이다(2026-09-28).

> 델타의 목적은 하나다: `$(...)` command substitution 이 Claude Code 승인 프롬프트를
> 유발하므로 치환을 스킬 밖(스크립트 내부)에서 처리한다.

**재포크 사후 검사** (눈으로 넘기지 말 것):

```bash
# ⚠️ 정본 graphify-kb 전용 — scripts/check-mirrors.py 가 없는 저장소에서는 이 블록을 실행하지 않는다
grep -rn '\$(' .claude/skills/graphify/SKILL.md .claude/skills/graphify/references/*.md
#   → 실행 블록 내 1건만 정상: references/add-watch.md 의 "$(cat graphify-out/.graphify_root)"
#      (델타 ③ 예외 — 경로를 명령줄에 치환하지 않기 위해 남긴다). 그 밖에는 산문 설명(`$(...)` 표기)만.
grep -rn 'python3\|\$PYTHON' .claude/skills/graphify/SKILL.md .claude/skills/graphify/references/*.md
#   → 2건만 정상: SKILL.md 의 치환 규약 설명 1건,
#      references/exports.md 의 Claude Desktop MCP 설정 JSON 1건
#      (외부 앱이 읽는 설정이라 상대경로 래퍼로 바꾸면 안 된다)
python3 scripts/check-mirrors.py
#   → exit 0. Codex 용 사본 복사가 실제로 됐는지 보는 검사다.
#      2026-08-19 신설. 종전 `diff -rq .agents/skills/graphify/ .claude/skills/graphify/`
#      를 흡수했으므로 그것을 따로 돌릴 필요는 없다.
#      같은 실행이 `.claude/settings.json` ↔ `.codex/hooks.json` 투영도 대조하고,
#      매핑표에 선언되지 않은 미러 자산이 있으면 실패한다 (원장 #74).
```

마지막으로 `.graphify_version` 을 새 버전으로 갱신하고,
`.agents/skills/graphify/` (Codex 용 사본) 에 같은 내용을 복사한 뒤
`bash scripts/sync-scaffold.sh --apply` 로 scaffold 에 전파한다.

> 🔴 **복사와 버전 스탬프의 순서를 붙여 두지 말 것 — 갈리면 사본이 거짓 버전을 든다.**
> 0.9.40 재포크(`1f814aa`)가 `.claude/` 만 고치고 이 복사 단계를 건너뛴 뒤,
> 후속 커밋(`98910f1`)이 **양쪽 `.graphify_version` 을 함께 0.9.40 으로 올렸다.**
> 그래서 `.agents/skills/graphify/` 는 **0.9.40 을 표방하면서 내용은 재포크 직전
> (`1f814aa~1`) 상태로 4개 파일이 동결**돼 있었다 — SKILL.md·`extraction-spec`·`query`·
> `update` 가 `1f814aa~1` 의 `.claude/` 판과 **바이트 동일**임을 md5 로 확인했다(2026-08-17).
> 누락분에는 시맨틱 캐시 `prompt_file`(SPEC_PATH) 귀속, `check_semantic_cache`/
> `save_semantic_cache` 의 `root=`·`allowed_source_files=`, 빈 그래프·축소 가드가 들어 있어
> **Codex 쪽이 그 사본으로 돌면 캐시를 엉뚱한 자리에 쓰고 가드 없이 산출물을 덮어쓴다.**
> 위 `scripts/check-mirrors.py` 가 이 상태를 잡는 검사이며, 그래서 사후 검사 블록 안에 있다
> (2026-08-19 이전에는 `diff -rq` 였고, 그 검사는 스킬 폴더 한 쌍만 봤다 — 원장 `#74`).
> 재포크 생성 시점(`4e84e32`)의 의도적 델타는 `Claude`→`Codex` 낱말 치환 6곳뿐이었고
> 그것도 `4aa0ec5` 의 references 재편에서 이미 사라졌다 — **지금 규범은 그대로 복사다.**
