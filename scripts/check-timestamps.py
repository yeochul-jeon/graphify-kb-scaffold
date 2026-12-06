#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""원장·계획서의 시각이 실제로 주입된 값인지 커밋 전에 대조한다 (원장 A69).

대상 줄 (정해진 칸만 본다 — 본문 서술의 시각은 보지 않는다):
  - output/apply-ledger.md        의  `> 갱신:` 줄
  - docs/plan/plans/*.md          의  `> 작성:` 줄

판정: staged diff 에서 대상 줄에 **새로 생긴** HH:MM(같은 파일에서 지운 줄에 없던 시각)이
`.work-log/time-injections.log`(scripts/inject-current-time.sh 가 남긴 주입 값)에 같은 날짜로
있어야 한다. 날짜는 같은 줄의 가장 가까운 앞쪽 YYYY-MM-DD 를 쓴다. «02:05 이후» 처럼
«이후» 를 붙여도 그 02:05 는 주입 값이어야 한다.

우회: ALLOW_UNGROUNDED_TIME=1 ALLOW_UNGROUNDED_TIME_REASON="<사유>" git commit ...
실행: python3 scripts/check-timestamps.py --staged   (exit 0 통과 · 1 위반 · 2 사용 오류)
"""
import os
import re
import subprocess
import sys

LOG = ".work-log/time-injections.log"
TARGETS = [
    (re.compile(r"^output/apply-ledger\.md$"), "> 갱신:"),
    (re.compile(r"^docs/plan/plans/[^/]+\.md$"), "> 작성:"),
]
DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
TIME = re.compile(r"(?<![\d:])([01]\d|2[0-3]):[0-5]\d(?![\d:])")


def line_times(line):
    """줄 안의 (날짜, HH:MM) 목록. 날짜는 그 시각 앞쪽에서 가장 가까운 YYYY-MM-DD."""
    out = []
    for m in TIME.finditer(line):
        dates = DATE.findall(line[: m.start()])
        out.append((dates[-1] if dates else None, m.group(0)))
    return out


def parse_diff(diff_text):
    """git diff -U0 출력 → {경로: (추가 줄 목록, 삭제 줄 목록)}."""
    files, cur = {}, None
    for raw in diff_text.splitlines():
        if raw.startswith("+++ "):
            path = raw[4:]
            cur = path[2:] if path.startswith("b/") else None
            if cur is not None:
                files.setdefault(cur, ([], []))
        elif raw.startswith("--- "):
            continue
        elif cur is not None and raw.startswith("+"):
            files[cur][0].append(raw[1:])
        elif cur is not None and raw.startswith("-"):
            files[cur][1].append(raw[1:])
    return files


def load_log(text):
    return {tuple(l.split()) for l in text.splitlines() if len(l.split()) == 2}


def violations(diff_text, injected):
    """위반 목록 [(경로, 날짜, HH:MM, 줄)]."""
    out = []
    for path, (added, removed) in parse_diff(diff_text).items():
        prefix = next((p for rx, p in TARGETS if rx.match(path)), None)
        if prefix is None:
            continue
        old = {t for l in removed if l.startswith(prefix) for t in line_times(l)}
        for l in added:
            if not l.startswith(prefix):
                continue
            for d, hm in line_times(l):
                if (d, hm) in old or (d, hm) in injected:
                    continue
                out.append((path, d, hm, l))
    return out


def main(argv):
    if argv[1:] != ["--staged"]:
        print("사용법: check-timestamps.py --staged", file=sys.stderr)
        return 2
    if os.environ.get("ALLOW_UNGROUNDED_TIME") == "1":
        print(f"[time guard] bypassed: {os.environ.get('ALLOW_UNGROUNDED_TIME_REASON', 'no reason provided')}")
        return 0
    diff = subprocess.run(
        ["git", "diff", "--cached", "-U0", "--no-color", "--", "output/apply-ledger.md", "docs/plan/plans/"],
        capture_output=True, text=True, check=True,
    ).stdout
    injected = load_log(open(LOG, encoding="utf-8").read()) if os.path.exists(LOG) else set()
    bad = violations(diff, injected)
    if not bad:
        return 0
    print("[time guard] 주입된 적 없는 시각이 원장·계획서의 정해진 칸에 새로 들어갔다:")
    for path, d, hm, line in bad:
        print(f"  - {path}: {d or '(날짜 없음)'} {hm}  ← {line.strip()[:100]}")
    print(f"  대조 기록: {LOG} ({'없음' if not os.path.exists(LOG) else f'{len(injected)}개 값'})")
    print("  고치는 법: 그 턴의 «현재 시각(KST)» 훅 값을 쓰거나 «<훅 값> 이후» 로 적는다.")
    print('  의도한 경우: ALLOW_UNGROUNDED_TIME=1 ALLOW_UNGROUNDED_TIME_REASON="<사유>" git commit ...')
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
