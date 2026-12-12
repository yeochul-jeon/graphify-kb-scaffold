#!/usr/bin/env bash
# scripts/graphify-build.sh
# graphify 그래프 갱신 후 GRAPH_DIGEST.md 를 자동 재생성하는 wrapper.
#
# Usage:
#   scripts/graphify-build.sh                # 증분 코드 재추출 (LLM 없음)
#   scripts/graphify-build.sh --cluster-only # 클러스터링 재실행만
#
# 이 스크립트를 쓰면 'graphify update' 후 DIGEST 재생성을 한 번에 처리.
# 전체 (LLM) 재빌드가 필요할 때는 /graphify 스킬을 직접 사용.
set -euo pipefail
cd "$(dirname "$0")/.."

MODE="${1:-update}"

# semantic 층(G2) — graph.json 대신 추적하는 LLM 추출층. graph.json 이 없는 체크아웃에서
# 'graphify update' 는 경고 없이 AST 만으로 그래프를 만든다(watch.py:1023-1024). 그래서 모드
# 분기 앞에서 층으로 시작 graph.json 을 먼저 만든다. 층 파일이 없는 저장소(scaffold 류)는 동작 불변.
# 근거: docs/plan/plans/2026-12-12-g2-graph-json-semantic-layer.md §설계
LAYER=graphify-out/semantic-layer.json
GRAPH=graphify-out/graph.json
LAYER_SHA=graphify-out/.semantic_layer_sha
# 복원 표지 — restore 가 만들고 export 성공 뒤 지운다. 남아 있으면 복원 빌드가 중간에 끊긴 것이라
# 두 번째 update 를 놓치지 않게 RESTORED=1 로 본다.
PENDING=graphify-out/.semantic_layer_restore_pending
RESTORED=0
if [ ! -f "$LAYER" ] && git ls-files --error-unmatch "$LAYER" >/dev/null 2>&1; then
  echo "✗ $LAYER 는 git 이 추적하는 파일인데 디스크에 없다 — 층 없이 빌드하면 semantic 층을 잃는다. git checkout -- $LAYER 로 되살린 뒤 다시 실행할 것." >&2
  exit 1
fi
if [ -f "$LAYER" ]; then
  if [ "$MODE" = "--cluster-only" ]; then
    # cluster-only 는 update 를 돌리지 않아 복원 그래프에 AST 를 붙이지 못한다 → 복원하지 않고 멈춘다.
    if [ ! -f "$GRAPH" ] || [ -f "$PENDING" ]; then
      echo "✗ graph.json 이 없거나 복원 빌드가 끝나지 않았다 — 평소 빌드(bash scripts/graphify-build.sh)를 먼저 돌릴 것." >&2
      exit 1
    fi
  else
    # sha 를 if 밖에서 구한다 — 계산이 실패하면 set -e 로 멈추게(조건식 안의 $(...) 실패는 삼켜진다).
    LAYER_HASH="$(shasum -a 256 "$LAYER" | cut -d' ' -f1)"
    STALE=0
    if [ -f "$PENDING" ]; then
      # 복원 표지(내용 = 복원에 쓴 층 sha). 현재 층과 같으면 끊긴 복원 빌드를 이어 간다 —
      # 두 번째 update 를 놓치지 않게 RESTORED=1, sha 불일치 정지는 건너뛴다. 다르면 층이 그 사이 바뀐 것.
      if [ "$(tr -d '[:space:]' < "$PENDING")" = "$LAYER_HASH" ]; then
        RESTORED=1
        echo "▶ 복원 표지 발견 — 끊긴 복원 빌드를 이어 감" >&2
      elif [ -f "$LAYER_SHA" ] && [ "$(tr -d '[:space:]' < "$LAYER_SHA")" = "$LAYER_HASH" ]; then
        # 표지는 낡았지만 sha 가 현재 층과 같다 = 직전 복원 빌드가 export 까지 끝내고 표지만 못 지웠다.
        rm -f "$PENDING"
        echo "▶ 직전 복원 빌드의 export 가 끝나 있었음 — 남은 복원 표지를 지우고 평소 빌드로 진행" >&2
      else
        STALE=1
      fi
    # 층이 마지막 export 뒤 밖에서 바뀌었으면(pull) 로컬 graph.json 이 낡은 층을 들고 있다.
    # 자동으로 치우지 않는다 — graph.json 에만 있는 semantic 데이터(/graphify 로 새로 추출하고
    # 아직 export 안 한 것)를 잃을 수 있다. sha 파일이 없으면(첫 빌드) 그냥 진행하고 끝의 check 가 잡는다.
    elif [ -f "$GRAPH" ] && [ -f "$LAYER_SHA" ] && [ "$LAYER_HASH" != "$(tr -d '[:space:]' < "$LAYER_SHA")" ]; then
      # 층이 바뀌었어도(예: 다른 worktree 에서 빌드·커밋한 층이 merge 됨) 현재 graph.json 이 새 층의
      # semantic 내용을 모두 담고 있으면 복원(=커뮤니티 라벨 초기화) 없이 진행한다. 끝의 export 가 층·sha 를 갱신.
      # 빈 수락 목록을 넘겨 check 가 손실 목록 파일을 쓰지 않게 한다 — 이 경우는 수락 대상이 아니라 복원 판단 대상.
      NO_ACCEPT="$(mktemp)"
      if SEMANTIC_LAYER_ACCEPT_LOSS="$NO_ACCEPT" scripts/graphify-py.sh scripts/semantic-layer.py check; then
        echo "▶ 층이 밖에서 바뀌었지만 현재 graph.json 이 새 층의 semantic 내용을 모두 담고 있어 그대로 진행" >&2
      else
        STALE=1
      fi
      rm -f "$NO_ACCEPT"
    fi
    if [ "$STALE" = "1" ]; then
      if [ "${SEMANTIC_LAYER_RESTORE:-}" != "1" ]; then
        echo "✗ $LAYER 가 마지막 export 뒤 밖에서 바뀌었다(.semantic_layer_sha 불일치). graph.json 에만 있는 semantic 데이터(예: /graphify 로 새로 추출하고 아직 export 안 한 것)가 있을 수 있다. 확인 뒤 SEMANTIC_LAYER_RESTORE=1 bash scripts/graphify-build.sh 로 다시 실행하면 graph.json 을 백업하고 층에서 복원한다." >&2
        exit 1
      fi
      BACKUP_DIR="graphify-out/$(date +%Y%m%d-%H%M%S)-pre-layer-restore"
      mkdir -p "$BACKUP_DIR"
      if [ -f "$GRAPH" ]; then
        # 옮기기 전에 지금 graph.json 의 층을 남긴다 — 버린 그래프에만 있던 semantic 데이터를 되찾을 수 있게.
        scripts/graphify-py.sh scripts/semantic-layer.py export --graph "$GRAPH" --layer "$BACKUP_DIR/old-layer.json"
        mv "$GRAPH" "$BACKUP_DIR/graph.json"
        echo "▶ SEMANTIC_LAYER_RESTORE=1 — 기존 graph.json 과 그 층을 $BACKUP_DIR/ 로 옮김" >&2
      fi
    fi
    # G4 — linked worktree 는 graph.json(git 미추적) 없이 시작해 첫 빌드가 복원·라벨 초기화를 탄다.
    # main 체크아웃의 그래프(.graph.prev.json 우선)를 이 worktree 의 층으로 check 한 뒤에만 복사한다.
    # 표지가 있거나 SEMANTIC_LAYER_RESTORE=1 로 옮긴 경우(STALE)는 기존 재개·복원 판단을 따른다.
    # 근거: docs/plan/plans/2026-12-12-g4-worktree-graph-copy.md
    if [ ! -f "$GRAPH" ] && [ ! -f "$PENDING" ] && [ "$STALE" != "1" ]; then
      G4_GIT_DIR="$(git rev-parse --path-format=absolute --git-dir 2>/dev/null || true)"
      G4_COMMON_DIR="$(git rev-parse --path-format=absolute --git-common-dir 2>/dev/null || true)"
      if [ -n "$G4_GIT_DIR" ] && [ -n "$G4_COMMON_DIR" ] \
         && G4_GIT_DIR="$(cd "$G4_GIT_DIR" 2>/dev/null && pwd -P)" \
         && G4_COMMON_DIR="$(cd "$G4_COMMON_DIR" 2>/dev/null && pwd -P)" \
         && [ "$G4_GIT_DIR" != "$G4_COMMON_DIR" ]; then
        # 첫 레코드(빈 줄 앞)의 «worktree » 뒤 값 = main 체크아웃. bare 면 비운다. 파이프를 일찍 닫지 않게 끝까지 읽는다.
        G4_MAIN="$(git worktree list --porcelain 2>/dev/null | awk '
          BEGIN { r = 1 }
          /^$/ { r++; next }
          r == 1 && /^worktree / { p = substr($0, 10) }
          r == 1 && $0 == "bare" { b = 1 }
          END { if (p != "" && !b) print p }' || true)"
        if [ -n "$G4_MAIN" ] && G4_MAIN="$(cd "$G4_MAIN" 2>/dev/null && pwd -P)" && [ "$G4_MAIN" != "$(pwd -P)" ]; then
          G4_SRC=""
          if [ -f "$G4_MAIN/graphify-out/.graph.prev.json" ]; then
            G4_SRC="$G4_MAIN/graphify-out/.graph.prev.json"
          elif [ -f "$G4_MAIN/graphify-out/graph.json" ]; then
            G4_SRC="$G4_MAIN/graphify-out/graph.json"
          fi
          if [ -n "$G4_SRC" ]; then
            # trap 을 mktemp 보다 먼저 건다. mktemp·cp·check 는 모두 if 조건 안에 둔다 — 어느 단계가
            # 실패해도 set -e 로 멈추지 않고 복원 경로로 넘어가며, 만들어진 임시 파일만 지운다.
            G4_TMP=""
            G4_NO_ACCEPT=""
            trap 'rm -f ${G4_TMP:+"$G4_TMP"} ${G4_NO_ACCEPT:+"$G4_NO_ACCEPT"}' EXIT
            if G4_TMP="$(mktemp graphify-out/.graph.copy.XXXXXX)" \
               && G4_NO_ACCEPT="$(mktemp)" \
               && cp "$G4_SRC" "$G4_TMP" \
               && SEMANTIC_LAYER_ACCEPT_LOSS="$G4_NO_ACCEPT" scripts/graphify-py.sh scripts/semantic-layer.py check --graph "$G4_TMP"; then
              mv -f "$G4_TMP" "$GRAPH"
              echo "▶ worktree — main 체크아웃의 그래프($G4_SRC)를 복사(복원·라벨 초기화를 피함)" >&2
            else
              echo "▶ worktree — main 그래프가 이 worktree 의 층을 담지 못해(또는 읽을 수 없어) 복원 경로로 감" >&2
            fi
            rm -f ${G4_TMP:+"$G4_TMP"} ${G4_NO_ACCEPT:+"$G4_NO_ACCEPT"}
            trap - EXIT
          fi
        fi
      fi
    fi
    if [ ! -f "$GRAPH" ]; then
      echo "▶ graph.json 없음 — $LAYER 에서 복원 ..." >&2
      scripts/graphify-py.sh scripts/semantic-layer.py restore
      RESTORED=1
      echo "⚠ semantic-layer.json 에서 graph.json 을 복원했다 — 커뮤니티 번호가 새로 매겨져 .graphify_labels.json 의 이름이 허브 이름으로 바뀐다. 라벨 파일 변경은 커밋 전에 확인할 것." >&2
    fi
  fi
fi

echo "▶ graphify 그래프 갱신 (mode=$MODE) ..." >&2

if [ "$MODE" = "--cluster-only" ]; then
  scripts/graphify-py.sh -m graphify cluster-only .
else
  # 되돌리기 사본 (G2) — 마지막으로 성공한 빌드의 graph.json. 평소에는 끝의 check·export 성공 뒤에만
  # 갱신한다(실패한 빌드를 다시 돌려도 semantic 이 빠진 그래프가 사본을 덮지 않게). 사본이 아직 없으면
  # (층 전환 직후 첫 빌드) 여기서 한 번 만들어 첫 빌드부터 되돌릴 곳이 있게 한다.
  # hardlink 를 쓰지 않는다: rebuild-cross-edges.py 가 graph.json 을 제자리에서 고쳐 쓴다.
  if [ -f "$LAYER" ] && [ -f "$GRAPH" ] && [ ! -f graphify-out/.graph.prev.json ]; then
    cp "$GRAPH" graphify-out/.graph.prev.json.tmp
    mv -f graphify-out/.graph.prev.json.tmp graphify-out/.graph.prev.json
  fi
  # 기본: 증분 코드 재추출 (--update 포함)
  # 0.9.96 부터 `update` 가 논문으로 분류된 md 도 추출한다(upstream #4750). 그 전에 쓰던
  # 런처 graphify-update-md-doc.py 는 2026-11-08 삭제 — docs/research/graphify-0.9.96-upgrade-review.md
  scripts/graphify-py.sh -m graphify update .
  # meta 파일(index.md, backlinks.md, compile-log.md) 구버전 캐시 정리
  scripts/graphify-py.sh scripts/cleanup-meta-caches.py
  # wiki/backlinks.md 결정론적 재생성 (strict-inbound 역인덱싱 — 드리프트 방지)
  echo "▶ wiki/backlinks.md 재생성 ..." >&2
  scripts/graphify-py.sh scripts/rebuild-backlinks.py
  # index.md 목록 표의 「최종 업데이트」 열을 각 파일 frontmatter `updated` 로 주입.
  # 손 관리 사본이라 30회차 실측에서 76건이 어긋나 있었다 — 원장 #61, 사람 결정 ①(2026-08-11).
  # 🔴 방향이 한쪽뿐이다: index.md 만 쓰고 concepts/topics 의 `updated` 는 건드리지 않는다
  #    (반대로 밀면 본문 무변경인데 `updated` 가 올라 #40 경로를 밟는다).
  # ⚠️ PyYAML 불필요 — 시스템 python3 로 돈다.
  echo "▶ index.md 날짜 열 주입 ..." >&2
  python3 scripts/sync-index-dates.py
  # raw→wiki 대조표 재생성. 내용이 같으면 쓰기를 건너뛰므로(generate-source-ledger.py:135-137)
  # 무변경 빌드는 mtime·git diff 를 만들지 않는다 — 실측 real 0.19/0.09/0.09s (3회, 2026-08-25).
  # wiki/_meta 는 .graphifyignore 대상이라 그래프 비용도 0 이다.
  # 편입 근거: 2026-08-12~08-25 실측에서 빌드 36회 대 원장 갱신 8회로 표류가 기본값이었다.
  echo "▶ source-ledger.md 재생성 ..." >&2
  scripts/graphify-py.sh scripts/generate-source-ledger.py
  # wiki [[wikilink]] → graph cross-edge 재적용.
  # 반드시 'graphify update' 다음이어야 한다 — update 가 graph.json 을 전체 재생성하며
  # doc 개념 간 엣지를 지우기 때문. 여기서 되돌려야 회귀가 구조적으로 해소된다.
  echo "▶ cross-concept 엣지 재적용 ..." >&2
  scripts/graphify-py.sh scripts/rebuild-cross-edges.py
  # 복원 직후 첫 빌드는 wikilink 없이 클러스터링돼 커뮤니티 분할이 평소와 다르다.
  # update → cross-edge 를 한 번 더 돌리면 평소 분할로 돌아온다 — G2 계획서 T3 진단.
  if [ "$RESTORED" = "1" ]; then
    echo "▶ 복원 빌드 — graphify update · cross-edge 재적용 한 번 더 ..." >&2
    scripts/graphify-py.sh -m graphify update .
    scripts/graphify-py.sh scripts/rebuild-cross-edges.py
  fi
  # 층 대조 → 내보내기. check 가 실패하면 export 하지 않고 멈춘다(set -e) —
  # 층을 잃은 그래프가 추적 중인 층 파일을 덮어쓰지 못하게.
  if [ -f "$LAYER" ]; then
    echo "▶ semantic 층 대조 ..." >&2
    if ! scripts/graphify-py.sh scripts/semantic-layer.py check; then
      echo "✗ semantic 층이 graph.json 에서 빠졌다 — export 하지 않고 멈춤. 손실 목록: graphify-out/.semantic_layer_loss.txt. 이름을 바꾼 파일이면 /graphify --update 로 새 경로를 다시 추출해야 semantic 노드가 돌아온다. 의도한 손실이면 목록에서 수락할 줄만 남기고 SEMANTIC_LAYER_ACCEPT_LOSS=graphify-out/.semantic_layer_loss.txt bash scripts/graphify-build.sh 로 다시 실행할 것. 마지막으로 성공한 빌드의 graph.json 으로 돌아가려면 원인을 되돌린 뒤(예: git mv 원복) cp graphify-out/.graph.prev.json graphify-out/graph.json 하고 다시 빌드할 것." >&2
      exit 1
    fi
    echo "▶ semantic 층 내보내기 ..." >&2
    scripts/graphify-py.sh scripts/semantic-layer.py export
    rm -f "$PENDING"
    # 성공한 빌드의 그래프를 되돌리기 사본으로 (임시 파일 → mv).
    cp "$GRAPH" graphify-out/.graph.prev.json.tmp
    mv -f graphify-out/.graph.prev.json.tmp graphify-out/.graph.prev.json
  fi
  # GRAPH_REPORT.md 를 방금 바뀐 graph.json 기준으로 재서술.
  # 🔴 반드시 rebuild-cross-edges 다음, build-graph-digest 앞이다.
  #   - 앞: 'graphify update'(:22)가 쓴 REPORT 는 cross-edge **이전** 그래프를 서술한다.
  #         cross-edge 가 엣지 수를 바꾸면 REPORT 만 낡고 DIGEST 와 갈린다 — 2026-08-17
  #         4차 세션에서 실제로 REPORT 9480 vs DIGEST 9490 으로 갈렸다. 그 전 네 세션은
  #         cross-edge 순증이 0이라(866→866, 8387→8387) 우연히 일치해 드러나지 않았다.
  #   - 뒤: build-graph-digest 가 REPORT 를 커뮤니티 이름 파싱용으로 읽는다
  #         (build-graph-digest.py:26,42). REPORT 가 먼저 최신이어야 한다.
  # ⚠️ 재클러스터링하지 않는다. graph.json 의 community 속성을 그대로 읽어 다시 서술만 한다
  #    (`cluster-only` 를 여기 넣으면 파티션이 이동하고 라벨이 hub-fill 로 강등된다).
  # ⚠️ Corpus Check·Token cost 는 'graphify update' 만 아는 값이라 기존 REPORT 에서 승계한다.
  echo "▶ GRAPH_REPORT.md 재서술 (cross-edge 반영) ..." >&2
  scripts/graphify-py.sh scripts/rebuild-graph-report.py
fi

echo "▶ GRAPH_DIGEST.md 재생성 ..." >&2
scripts/graphify-py.sh scripts/build-graph-digest.py

# 자기 측정 문서(self_measuring: true)의 현재 상태 수치 주입.
# 반드시 마지막 — 위 파생 패스가 끝난 뒤라야 방금 만든 graph.json·backlinks.md 를 잰다.
# 주입 결과는 다음 빌드에서야 그래프에 반영되므로, 문서는 "직전 빌드 시점" 임을 명시한다.
#
# --cluster-only 는 제외한다. 그 모드의 목적이 Louvain 재실행인데 Louvain 은 비결정이라
# **입력이 그대로여도 커뮤니티 수가 흔들린다**(실측 840→839→837). 저장소는 이 흔들림을
# 이미 노이즈로 규정했으므로(ID 변동만 있는 diff 는 회귀가 아니다), 여기서 주입하면
# 승인된 wiki 문서의 본문 diff 가 매번 발생해 ALLOW_WIKI_EDIT 우회가 상시화된다.
#
# 🔴 정정 (2026-08-17). 이 자리에 있던 *"기본 경로는 입력이 같으면 클러스터링도 안정적이라
# 이 문제가 없다"* 는 **틀렸다** — 원장 #72 잔여 ②의 「판정 보류」를 실측으로 닫는다.
#   ⓐ 같은 graph.json(6607n/8388e)에 cluster() 만 반복 실행한 결과가 **965·964·966·964**
#      였다. 즉 기본 경로의 Louvain 도 입력이 같아도 안정적이지 않다. 원인은 난수 시드가
#      아니라(networkx 폴백은 seed=42 로 이미 고정) **PYTHONHASHSEED 미고정**이다.
#   ⓑ 기본 경로가 평소 흔들리지 않았던 진짜 이유는 안정성이 아니라 **단락(short-circuit)**
#      이다 — `graphify/watch.py` 가 `same_topology` 면 `cluster(G)` 앞에서 반환하고
#      *"No code-graph topology changes detected; outputs left untouched"* 를 찍는다.
#      토폴로지가 바뀌는 순간 클러스터링이 돌고 커뮤니티 수가 무작위로 ±2 움직인다.
#   ⓒ 따라서 참인 트리거는 「코드 수정」이 아니라 **「graphify update 가 토폴로지 변화를
#      인정할 때」** 다. 2차 세션의 965→964 와 3차 세션의 무변화가 둘 다 이것으로 설명된다.
# 2026-08-17 부로 `scripts/graphify-py.sh` 가 PYTHONHASHSEED=0 을 고정하므로 이 흔들림은
# 제거됐다. 위 --cluster-only 제외는 그대로 둔다 — 고정 이전 산출물과의 비교 가능성과
# 「클러스터링만 돌린 결과를 승인 문서에 주입하지 않는다」는 규범이 독립적으로 유효하다.
if [ "$MODE" != "--cluster-only" ]; then
  echo "▶ 자기 측정 수치 주입 ..." >&2
  scripts/graphify-py.sh scripts/inject-self-metrics.py
else
  echo "▶ 자기 측정 수치 주입 건너뜀 (--cluster-only — Louvain 노이즈 유입 방지)" >&2
fi

echo "✓ graphify build + DIGEST 재생성 완료" >&2
