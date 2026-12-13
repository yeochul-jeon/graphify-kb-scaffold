#!/usr/bin/env python3
"""wiki 의 깨진 [[링크]] 를 찾는다 — wiki/_meta/weather.md «깨진 링크» 행의 정의를 그대로 구현.

정의:
- 텍스트는 wiki_scan.mask_text 로 코드 스팬·펜스를 가린 뒤 본다(줄 수 보존 → 줄 번호에 그대로 씀).
- 링크는 \\[\\[([^\\[\\]\\n]+)\\]\\] — 줄바꿈과 [ 를 넘지 않는다(짝 없는 [[ 가 다음 링크까지 묶지 않게).
  대상 = group(1).split("|")[0].split("#")[0].strip() (rebuild-backlinks.py 와 같음).
- 대상이 wiki_scan.PLACEHOLDER 면 건너뛴다.
- 대상이 raw/·output/ 로 시작하면 저장소 뿌리 기준 파일 존재로 판정(디렉터리는 깨짐).
- 그 밖은 wiki/concepts/*.md · wiki/topics/*.md 파일 이름(확장자 뺌) 집합에 있으면 정상.

사용:
  python3 scripts/check-wikilinks.py            # concepts + topics + index.md 전체
  python3 scripts/check-wikilinks.py <파일>...   # 그 파일들만(현재 폴더 기준 경로). backlinks.md·_meta/* 는 건너뜀
  --root <경로>                                  # 저장소 뿌리(기본: 이 스크립트의 상위 폴더의 상위)
stdout: 깨진 링크마다 `<상대경로>:<줄>: [[<대상>]]`. stderr 마지막 줄: 범주별 수.
exit: 깨진 링크 있으면 1, 없으면 0, 인자로 준 파일이 없으면 2.
"""
import argparse
import glob
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wiki_scan

LINK_RE = re.compile(r"\[\[([^\[\]\n]+)\]\]")


def excluded(rel):
    """측정 정의에서 뺀 파일: backlinks.md(역인덱스) · _meta/*(자기참조 예시)."""
    return rel == "wiki/backlinks.md" or rel.startswith("wiki/_meta/")


def main(argv=None):
    ap = argparse.ArgumentParser(description="wiki 깨진 [[링크]] 검사")
    ap.add_argument("files", nargs="*")
    ap.add_argument("--root", default=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    args = ap.parse_args(argv)
    root = os.path.realpath(args.root)  # /var → /private/var 처럼 링크된 경로에서도 상대경로가 맞게
    wiki = os.path.join(root, "wiki")
    pages = sorted(glob.glob(os.path.join(wiki, "concepts", "*.md")) + glob.glob(os.path.join(wiki, "topics", "*.md")))
    slugs = {os.path.splitext(os.path.basename(p))[0] for p in pages}

    if args.files:
        missing = [f for f in args.files if not os.path.isfile(f)]
        if missing:
            for f in missing:
                print(f"오류: 파일 없음: {f}", file=sys.stderr)
            return 2
        targets = []
        for f in args.files:
            rel = os.path.relpath(os.path.realpath(f), root)
            if excluded(rel):
                print(f"건너뜀: {f} (측정 정의 제외)", file=sys.stderr)
            else:
                targets.append(os.path.realpath(f))
    else:
        targets = pages + [os.path.join(wiki, "index.md")]

    n = {"slug": 0, "raw": 0, "output": 0, "placeholder": 0, "broken": 0}
    for path in targets:
        rel = os.path.relpath(path, root)
        with open(path, encoding="utf-8") as fh:
            text = wiki_scan.mask_text(fh.read(), source=rel)
        for lineno, line in enumerate(text.splitlines(), 1):
            for m in LINK_RE.finditer(line):
                t = m.group(1).split("|")[0].split("#")[0].strip()
                if t in wiki_scan.PLACEHOLDER:
                    n["placeholder"] += 1
                    continue
                if t.startswith(("raw/", "output/")):
                    n[t.split("/", 1)[0]] += 1
                    ok = os.path.isfile(os.path.join(root, t))
                else:
                    n["slug"] += 1
                    ok = t in slugs
                if not ok:
                    n["broken"] += 1
                    print(f"{rel}:{lineno}: [[{t}]]")
    print(f"검사 {len(targets)}파일 · 링크 슬러그 {n['slug']} · raw {n['raw']} · output {n['output']} · "
          f"PLACEHOLDER 건너뜀 {n['placeholder']} · 깨진 링크 {n['broken']}", file=sys.stderr)
    return 1 if n["broken"] else 0


if __name__ == "__main__":
    sys.exit(main())
