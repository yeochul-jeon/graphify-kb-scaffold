#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""scripts/ingest-fetch.sh 회귀 시험 (원장 A73, OT-10 ①).

jina reader 는 대상 사이트가 403·405·520 을 내거나 CAPTCHA 를 요구해도 http 200 으로
오류 페이지를 마크다운으로 준다. 머리(첫 «Markdown Content:» 줄 앞)에 Warning 줄이 있으면
tier 1 실패로 보고 tier 2 로 넘어가야 한다.
계획서: docs/plan/plans/2026-12-06-ingest-fetch-block-page.md

Substack tier 0 사례는 uv 로 markdownify 를 부른다(처음 한 번은 내려받기가 필요하다).

그 밖에는 네트워크 없이 돈다: PATH 앞에 가짜 curl 을 두고, URL 이 https://r.jina.ai/ 로 시작하면
tier 1, 아니면 tier 2 응답을 -o 파일에 쓴다. 호출 순서는 기록 파일에 남긴다.

실행: python3 scripts/test_ingest_fetch.py   (exit 0 = 통과)
"""
import json
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "ingest-fetch.sh")
URL = "https://example.test/post/1"

FAKE_CURL = r'''#!%s
import os, sys
args = sys.argv[1:]
out = fmt = ua = url = None
i = 0
while i < len(args):
    a = args[i]
    if a in ("-o", "-w", "-A", "--max-time"):
        v = args[i + 1]
        if a == "-o": out = v
        elif a == "-w": fmt = v
        elif a == "-A": ua = v
        i += 2
        continue
    if a.startswith("http"):
        url = a
    i += 1
tier = "0" if "/api/v1/posts/" in url else "1" if url.startswith("https://r.jina.ai/") else "2"
with open(os.environ["FAKE_LOG"], "a") as f:
    f.write("%%s\t%%s\t%%s\n" %% (tier, url, ua or ""))
body = open(os.environ["FAKE_T%%s_BODY" %% tier], "rb").read()
with open(out, "wb") as f:
    f.write(body)
code = os.environ["FAKE_T%%s_CODE" %% tier]
ctype = os.environ.get("FAKE_T%%s_CTYPE" %% tier, "text/plain; charset=utf-8")
sys.stdout.write(fmt.replace("%%{http_code}", code).replace("%%{content_type}", ctype))
''' % sys.executable

PAD = "본문 자리 채움 문장입니다. " * 20  # MIN_LEN(200바이트)을 넘기기 위한 본문

# --- 실측 머리 4종 (리더 실측 2026-12-06, 원본 응답에서 옮김) ---
WOOWAHAN_403 = ("Title: 보안 위배 접근 제한 페이지 1\n\nURL Source: https://techblog.woowahan.com/\n\n"
                "Warning: Target URL returned error 403: Forbidden\n\nMarkdown Content:\n")
YOZM_405 = ("Title: Let's confirm you are human\n\nURL Source: https://yozm.wishket.com/magazine/detail/4072/\n\n"
            "Warning: Target URL returned error 405: Method Not Allowed\n"
            "Warning: This page maybe requiring CAPTCHA, please make sure you are authorized to access this page.\n\n"
            "Markdown Content:\n")
SAMSUNG_520 = ("Title: 520: Web server is returning an unknown error\n\n"
               "URL Source: https://techblog.samsung.com/blog/article/97\n\n"
               "Warning: Target URL returned error 520: Unknown\n\nMarkdown Content:\n")
CLOUDFLARE_CAPTCHA = ("Title: Just a moment...\n\n"
                      "URL Source: https://netflixtechblog.com/genrec-towards-llm-native-recommendation-at-netflix-f20be6f643e3\n\n"
                      "Final URL: https://medium.com/m/global-identity-2?redirectUrl=https%3A%2F%2Fnetflixtechblog.com%2Fgenrec-towards-llm-native-recommendation-at-netflix-f20be6f643e3\n\n"
                      "Warning: This page maybe requiring CAPTCHA, please make sure you are authorized to access this page.\n\n"
                      "Markdown Content:\n")
NORMAL_HEAD = ("Title: RFC 8693: OAuth 2.0 Token Exchange\n\n"
               "URL Source: https://www.rfc-editor.org/rfc/rfc8693.html\n\nMarkdown Content:\n")


# --- 합성 머리 (실측 아님: 코드 경계·캐시 안내 문구는 계획서 설계 2·3 에서 만든 것) ---
def synth(warning):
    return "Title: t\n\nURL Source: %s\n\n%s\n\nMarkdown Content:\n" % (URL, warning)


TIER2_HTML = ("<!DOCTYPE html><html><head><title>t</title></head><body>"
              + "<p>raw html 본문입니다.</p>" * 20 + "</body></html>\n").encode()

# (이름, tier1 응답 바이트, 기대, 기대 stderr 조각, 사례별 가짜 curl 설정)
# 기대: "fallback"(차단 판정 → tier 2 성공) | "t1fail"(차단 아닌 tier 1 실패 → tier 2 성공)
#       | "tier1"(tier 1 성공) | "fail"(차단 판정 뒤 tier 2 도 실패 → exit 1)
FF = b"\xff"  # UTF-8 로 해석할 수 없는 바이트 — BSD awk 가 UTF-8 로캘에서 towc 오류로 죽던 사례
CASES = [
    ("실측 우아한 403", (WOOWAHAN_403 + PAD).encode(), "fallback",
     "Warning: Target URL returned error 403: Forbidden", {}),
    ("실측 yozm 405+CAPTCHA", (YOZM_405 + PAD).encode(), "fallback",
     "Warning: Target URL returned error 405: Method Not Allowed", {}),
    ("실측 삼성 520", (SAMSUNG_520 + PAD).encode(), "fallback",
     "Warning: Target URL returned error 520: Unknown", {}),
    ("실측 Cloudflare CAPTCHA 단독", (CLOUDFLARE_CAPTCHA + PAD).encode(), "fallback",
     "Warning: This page maybe requiring CAPTCHA, please make sure you are authorized to access this page.", {}),
    ("합성 404 머리", (synth("Warning: Target URL returned error 404: Not Found") + PAD).encode(), "fallback",
     "Warning: Target URL returned error 404: Not Found", {}),
    ("합성 503 줄 끝", (synth("Warning: Target URL returned error 503") + PAD).encode(), "fallback",
     "Warning: Target URL returned error 503", {}),
    ("실측 삼성 520 CRLF", (SAMSUNG_520 + PAD).replace("\n", "\r\n").encode(), "fallback",
     "Warning: Target URL returned error 520: Unknown", {}),
    ("합성 503 줄 끝 CRLF", (synth("Warning: Target URL returned error 503") + PAD).replace("\n", "\r\n").encode(),
     "fallback", "Warning: Target URL returned error 503", {}),
    ("(a) 머리 0xff 차단", (WOOWAHAN_403 + PAD).encode().replace(b"Title: ", b"Title: " + FF, 1), "fallback",
     "Warning: Target URL returned error 403: Forbidden", {}),
    ("(e) 캐시 안내 다음 403", (synth("Warning: This is a cached snapshot of the original page, consider retry with caching opt-out.\n"
                                    "Warning: Target URL returned error 403: Forbidden") + PAD).encode(), "fallback",
     "Warning: Target URL returned error 403: Forbidden", {}),
    ("(f) tier 1 http 500", (NORMAL_HEAD + PAD).encode(), "t1fail", "tier1 실패 (http=500", {"t1_code": "500"}),
    ("합성 302 머리", (synth("Warning: Target URL returned error 302: Found") + PAD).encode(), "tier1", None, {}),
    ("합성 4030 머리", (synth("Warning: Target URL returned error 4030: X") + PAD).encode(), "tier1", None, {}),
    ("합성 캐시 안내 Warning 단독(문구 실측 아님)",
     (synth("Warning: This is a cached snapshot of the original page, consider retry with caching opt-out.")
      + PAD).encode(), "tier1", None, {}),
    ("(c) CAPTCHA-free Warning", (synth("Warning: This page maybe requiring CAPTCHA-free access") + PAD).encode(),
     "tier1", None, {}),
    ("정상", (NORMAL_HEAD + PAD).encode(), "tier1", None, {}),
    ("(b) 머리 0xff 정상", (NORMAL_HEAD + PAD).encode().replace(b"Title: ", b"Title: " + FF, 1), "tier1", None, {}),
    ("본문 인용 정상", (NORMAL_HEAD + PAD + "\nWarning: Target URL returned error 403: Forbidden\n"
                     "Warning: This page maybe requiring CAPTCHA, please make sure you are authorized to access this page.\n"
                     ).encode(), "tier1", None, {}),
    ("(d) 본문 인용 뒤 Markdown Content: 한 번 더", (NORMAL_HEAD + PAD + "\nWarning: Target URL returned error 403: Forbidden\n\n"
                                                 "Markdown Content:\n" + PAD).encode(), "tier1", None, {}),
    ("(h) 구분자 끝 공백", (synth("Warning: Target URL returned error 403: Forbidden").replace(
        "Markdown Content:\n", "Markdown Content: \n") + PAD).encode(), "tier1", None, {}),
    ("구분자 없음 첫머리 Warning", ("Warning: Target URL returned error 403: Forbidden\n\n" + PAD).encode(),
     "tier1", None, {}),
    ("64KB 넘는 정상", (NORMAL_HEAD + ("긴 본문 줄입니다. " * 10 + "\n") * 600).encode(), "tier1", None, {}),
    ("tier 2 까지 실패", (WOOWAHAN_403 + PAD).encode(), "fail",
     "Warning: Target URL returned error 403: Forbidden", {"t2_code": "403"}),
    ("(g) 차단 + tier 2 PDF", (WOOWAHAN_403 + PAD).encode(), "fail",
     "Warning: Target URL returned error 403: Forbidden", {"t2_ctype": "application/pdf"}),
]

fails = []


def run(name, t1_body, expect, needle, opts, tmp):
    case_dir = tempfile.mkdtemp(dir=tmp)
    log = os.path.join(case_dir, "calls.log")
    t1 = os.path.join(case_dir, "t1")
    t2 = os.path.join(case_dir, "t2")
    with open(t1, "wb") as f:
        f.write(t1_body)
    with open(t2, "wb") as f:
        f.write(TIER2_HTML)
    env = {k: v for k, v in os.environ.items() if not k.startswith("LC_")}
    env.update(LANG="C.UTF-8",  # UTF-8 로캘 고정 — 0xff 사례가 로캘에 따라 달라지지 않게
               PATH=os.path.join(tmp, "bin") + os.pathsep + os.environ["PATH"],
               FAKE_LOG=log, FAKE_T1_BODY=t1, FAKE_T1_CODE=opts.get("t1_code", "200"),
               FAKE_T2_BODY=t2, FAKE_T2_CODE=opts.get("t2_code", "200"),
               FAKE_T2_CTYPE=opts.get("t2_ctype", "text/html; charset=utf-8"))
    p = subprocess.run([SCRIPT, URL], env=env, capture_output=True)
    err = p.stderr.decode("utf-8", "replace")
    calls = open(log).read().splitlines() if os.path.exists(log) else []
    tiers = [c.split("\t")[0] for c in calls]

    def bad(msg):
        fails.append("%s: %s (exit=%d calls=%s stderr=%r)" % (name, msg, p.returncode, tiers, err.strip()))

    if not calls:
        return bad("가짜 curl 이 불리지 않음")
    if calls[0].split("\t")[1] != "https://r.jina.ai/" + URL:
        return bad("첫 호출이 jina 가 아님")
    if expect == "tier1":
        if p.returncode != 0 or tiers != ["1"] or p.stdout != t1_body:
            return bad("tier 1 성공이어야 함")
        if not re.search(r"^tier=1 ", err, re.M):
            return bad("^tier=1 성공 줄 없음")
        return
    if tiers != ["1", "2"]:
        return bad("jina → 원 URL 순서로 두 번 불려야 함")
    orig = calls[1].split("\t")
    if orig[1] != URL or not orig[2].startswith("Mozilla/5.0"):
        return bad("tier 2 호출의 URL·-A 가 다름")
    if expect in ("fallback", "fail"):
        if "tier1 차단 페이지 (" + needle + ")" not in err:
            return bad("stderr 에 «tier1 차단 페이지 (%s)» 없음" % needle)
        if "tier1 실패" in err:
            return bad("차단 판정인데 «tier1 실패» 줄도 나옴(설계 7)")
    else:  # t1fail
        if needle not in err or "tier1 차단 페이지" in err:
            return bad("stderr 에 «%s» 만 있어야 함" % needle)
    if expect in ("fallback", "t1fail"):
        if p.returncode != 0 or p.stdout != TIER2_HTML or not re.search(r"^tier=2 ", err, re.M):
            return bad("tier 2 성공(exit 0·본문 바이트 동일·^tier=2)이어야 함")
    else:  # fail
        if p.returncode != 1 or p.stdout != b"" or "ERROR:" not in err:
            return bad("exit 1·빈 stdout·ERROR: 이어야 함")


# --- Tier 0: Substack (URL, API 코드, API 본문, 기대 tier 순서, stderr 조각, stdout 조각) ---
SUB = "https://addyo.substack.com/p/some-post"
IMG = "https://substackcdn.com/image/fetch/$s_!x!,f_auto/https%3A%2F%2Fsubstack-post-media.s3.amazonaws.com%2Fa.png"


def post(html, wordcount, audience="everyone"):
    return json.dumps({"title": "T", "subtitle": "S", "post_date": "2026-12-27", "canonical_url": SUB,
                       "audience": audience, "wordcount": wordcount, "body_html": html}).encode()


FULL = post("<h2>소제목</h2><p>one two three four</p><img src=\"%s\" alt=\"a\">" % IMG, 5)
SUBSTACK_CASES = [
    ("substack 정상", SUB, "200", FULL, ["0"], "truncated=no images=1", "## 소제목"),
    ("substack 그림 CDN 주소 유지", SUB, "200", FULL, ["0"], "substackcdn.com", IMG),
    ("substack 쿼리스트링", SUB + "?utm_source=x", "200", FULL, ["0"], "tier=0 ", "Title: T"),
    ("substack 잘린 본문", SUB, "200", post("<p>one two</p>", 900, "only_paid"), ["0"],
     "audience=only_paid words=2 wordcount=900 truncated=yes", "one two"),
    ("substack API 404", SUB, "404", b"{}", ["0", "1"], "tier0 실패 (substack-api http=404)", PAD.strip()),
    ("substack 본문 없음", SUB, "200", post("", 900, "only_paid"), ["0", "1"], "tier0: body_html 없음", PAD.strip()),
    ("substack 글이 아닌 주소", "https://addyo.substack.com/archive", "200", FULL, ["1"], "tier=1 ", PAD.strip()),
]


def run_substack(name, url, code, body, tiers_want, err_want, out_want, tmp):
    case_dir = tempfile.mkdtemp(dir=tmp)
    log, t0, t1 = (os.path.join(case_dir, n) for n in ("calls.log", "t0", "t1"))
    for path, data in ((t0, body), (t1, (NORMAL_HEAD + PAD).encode())):
        with open(path, "wb") as f:
            f.write(data)
    env = dict(os.environ, PATH=os.path.join(tmp, "bin") + os.pathsep + os.environ["PATH"], FAKE_LOG=log,
               FAKE_T0_BODY=t0, FAKE_T0_CODE=code, FAKE_T1_BODY=t1, FAKE_T1_CODE="200")
    p = subprocess.run([SCRIPT, url], env=env, capture_output=True)
    out, err = p.stdout.decode(), p.stderr.decode()
    tiers = [c.split("\t")[0] for c in open(log).read().splitlines()]
    if p.returncode != 0 or tiers != tiers_want or err_want not in err or out_want not in out:
        fails.append("%s: exit=%d calls=%s stderr=%r stdout=%r" % (name, p.returncode, tiers, err, out[:200]))


def main():
    with tempfile.TemporaryDirectory() as tmp:
        os.mkdir(os.path.join(tmp, "bin"))
        curl = os.path.join(tmp, "bin", "curl")
        with open(curl, "w") as f:
            f.write(FAKE_CURL)
        os.chmod(curl, 0o755)
        for name, body, expect, needle, opts in CASES:
            run(name, body, expect, needle, opts, tmp)
        for case in SUBSTACK_CASES:
            run_substack(*case, tmp)
    for f in fails:
        print("FAIL " + f)
    total = len(CASES) + len(SUBSTACK_CASES)
    print("%d/%d 통과" % (total - len(fails), total))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
