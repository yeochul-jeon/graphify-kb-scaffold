#!/usr/bin/env bash
# 범용 URL 콘텐츠 수집 래퍼 (Substack 글은 공식 API 먼저 → Jina Reader 1차 → raw HTML 폴백).
# WebFetch는 (1) SPA/JS 렌더 페이지에서 빈 셸만 반환하고 (2) 결과를 소형 모델로
# 요약해버려 아카이브용 원문 보존이 불가 — 이 스크립트가 두 문제를 모두 해결한다.
set -euo pipefail

URL="${1:?Usage: ingest-fetch.sh <URL>}"
MIN_LEN=200  # 빈 응답만 걸러내는 최소 안전선 (jina 자체 오류는 422 등 상태코드로, 대상 사이트 차단은 머리 Warning 줄로 판정 — 길이로 짧은 정상 글을 오탐하지 않도록 낮게 유지)

TMP=$(mktemp)
trap 'rm -f "$TMP"' EXIT

UA="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"

# --- Tier 0: Substack 글 (*.substack.com/p/<slug>) — 공개 API 의 body_html 을 마크다운으로 변환 ---
# jina 는 Substack 글에서 exit 0 이어도 H2·H3 소제목을 빠뜨린다(3회, 2026-11-06). API 는 구독자 전용 글도 200 으로
# 잘린 본문을 주므로 본문 단어 수를 wordcount 와 견줘 truncated 를 알린다. 변환에는 uv 가 필요하다.
if [[ "$URL" =~ ^https?://([A-Za-z0-9-]+\.substack\.com)/p/([A-Za-z0-9_-]+)/?([?#].*)?$ ]]; then
  API="https://${BASH_REMATCH[1]}/api/v1/posts/${BASH_REMATCH[2]}"
  CODE=$(curl -sL --max-time 30 -A "$UA" -o "$TMP" -w '%{http_code}' "$API" 2>/dev/null || echo "000")
  if [ "$CODE" = "200" ] && uv run -q --with markdownify python3 -I - "$TMP" <<'PY'
import json, re, sys
from markdownify import markdownify
d = json.load(open(sys.argv[1], encoding="utf-8"))
html = d.get("body_html") or ""
if not html:
    sys.exit("tier0: body_html 없음 (audience=%s)" % d.get("audience"))
words, total = len(re.sub(r"<[^>]+>", " ", html).split()), d.get("wordcount") or 0
print("Title: %s\nSubtitle: %s\nPublished: %s\nURL Source: %s\n\nMarkdown Content:\n%s" % (
    d.get("title"), d.get("subtitle") or "", d.get("post_date"), d.get("canonical_url"),
    markdownify(html, heading_style="ATX", bullets="-").strip()))
print("tier=0 (substack-api) audience=%s words=%d wordcount=%d truncated=%s images=%d" % (
    d.get("audience"), words, total, "yes" if words < total * 0.8 else "no", html.count("<img")), file=sys.stderr)
if "<img" in html:
    print("그림은 본문의 substackcdn.com 주소 그대로 받는다 — 안에 든 S3 주소는 연결이 끊긴다(26/26 실패, 2026-12-28)", file=sys.stderr)
PY
  then
    exit 0
  fi
  echo "tier0 실패 (substack-api http=${CODE}) — tier1(jina)로 폴백" >&2
fi

# --- Tier 1: Jina AI Reader (헤드리스 렌더링 + Markdown 변환, SPA/JS 대응, API 키 불필요) ---
# jina 는 대상 사이트가 403·405·520·CAPTCHA 여도 http 200 으로 오류 페이지를 주므로, 상태코드 외에 머리의 Warning 줄을 본다. 길이는 빈 응답 방지용 보조 체크만.
CODE=$(curl -sL --max-time 30 -o "$TMP" -w '%{http_code}' "https://r.jina.ai/${URL}" 2>/dev/null || echo "000")
LEN=$(wc -c < "$TMP" | tr -d ' ')

if [ "$CODE" = "200" ] && [ "$LEN" -ge "$MIN_LEN" ]; then
  # OT-10 ① 오류 페이지를 본문으로 받는 것 차단 — docs/plan/plans/2026-12-06-ingest-fetch-block-page.md
  BLOCK=$(LC_ALL=C awk '{ sub(/\r$/, "") }
    $0 == "Markdown Content:" { if (hit != "") print hit; exit }
    hit == "" && (/^Warning: Target URL returned error [45][0-9][0-9]([: \t]|$)/ || /^Warning: This page maybe requiring CAPTCHA([,.: \t]|$)/) { hit = $0 }' "$TMP")
  if [ -z "$BLOCK" ]; then
    echo "tier=1 (jina-reader) http=${CODE} len=${LEN}" >&2
    cat "$TMP"
    exit 0
  fi
  echo "tier1 차단 페이지 (${BLOCK}) — tier2(raw HTML)로 폴백" >&2
else
  echo "tier1 실패 (http=${CODE} len=${LEN}) — tier2(raw HTML)로 폴백" >&2
fi

# --- Tier 2: 직접 curl + 브라우저 UA (raw HTML — 호출자가 마크다운 변환 책임) ---
# Content-Type이 text/* 계열이 아니면(PDF·이미지 등 바이너리) 실패 처리 — 바이너리가 "성공"으로 오인되는 것을 방지.
RESPONSE=$(curl -sL --max-time 30 -A "$UA" -o "$TMP" -w '%{http_code} %{content_type}' "$URL" 2>/dev/null || echo "000 ")
CODE=$(echo "$RESPONSE" | awk '{print $1}')
CTYPE=$(echo "$RESPONSE" | cut -d' ' -f2-)
LEN=$(wc -c < "$TMP" | tr -d ' ')

if [ "$CODE" = "200" ] && [ "$LEN" -ge "$MIN_LEN" ] && echo "$CTYPE" | grep -qiE '^(text/|application/xhtml)'; then
  echo "tier=2 (raw-html, HTML→마크다운 변환은 호출자 책임) http=${CODE} content-type=${CTYPE} len=${LEN}" >&2
  cat "$TMP"
  exit 0
fi
echo "tier2 실패 (http=${CODE} content-type=${CTYPE} len=${LEN})" >&2

echo "ERROR: 두 티어 모두 실패 (tier1/tier2 http 코드 확인) — WebFetch 폴백 또는 사용자 직접 붙여넣기 요청" >&2
exit 1
