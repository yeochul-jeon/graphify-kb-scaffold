#!/usr/bin/env python3
"""check-wikilinks.py 회귀 시험. 실행: python3 scripts/test_check_wikilinks.py

tempfile 로 가짜 저장소를 만들고 --root 로 실행한다(실제 wiki 를 읽지 않음).
wiki_scan 은 가짜 저장소에 실제 scripts/wiki_scan.py 를 복사해서 쓴다.
"""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))

PAGE = """# page
정상 [[good]] 과 별칭 [[good|좋음]] 과 절 [[good#개요]] 과 주제 [[t]]
없는 [[missing-one]]
짝 없는 [[ 여기서 끝
다음 줄 [[good]]
같은 줄 짝 없는 [[ 뒤 [[good]] 와 [[gone]]
인라인 코드 `[[inline-none]]` 는 무시
```
[[fence-none]]
```
PLACEHOLDER [[개념명]]
있는 [[raw/a.md]] 와 [[raw/한글 폴더/a b.md]]
없는 [[raw/b.md]] 와 [[output/c.md]] 와 디렉터리 [[raw/dir]]
"""
EXPECTED_BROKEN = [
    "wiki/concepts/page.md:3: [[missing-one]]",
    "wiki/concepts/page.md:6: [[gone]]",
    "wiki/concepts/page.md:13: [[raw/b.md]]",
    "wiki/concepts/page.md:13: [[output/c.md]]",
    "wiki/concepts/page.md:13: [[raw/dir]]",
]


def write(root, rel, text=""):
    p = os.path.join(root, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        f.write(text)


class TestCheckWikilinks(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.root, "scripts"))
        for name in ("check-wikilinks.py", "wiki_scan.py"):
            shutil.copy(os.path.join(HERE, name), os.path.join(self.root, "scripts", name))
        write(self.root, "wiki/concepts/good.md", "# good\n[[t]]\n")
        write(self.root, "wiki/concepts/page.md", PAGE)
        write(self.root, "wiki/topics/t.md", "# t\n")
        write(self.root, "wiki/index.md", "# index\n[[good]]\n")
        write(self.root, "wiki/backlinks.md", "[[bl-missing]]\n")
        write(self.root, "wiki/_meta/m.md", "[[meta-missing]]\n")
        write(self.root, "raw/a.md", "a\n")
        write(self.root, "raw/한글 폴더/a b.md", "x\n")
        os.makedirs(os.path.join(self.root, "raw", "dir"))
        os.makedirs(os.path.join(self.root, "output"))
        os.makedirs(os.path.join(self.root, "wiki", "sub"))

    def tearDown(self):
        shutil.rmtree(self.root)

    def run_check(self, *args, cwd=None):
        p = subprocess.run([sys.executable, os.path.join(self.root, "scripts", "check-wikilinks.py"),
                            "--root", self.root, *args],
                           capture_output=True, text=True, cwd=cwd or self.root)
        return p.returncode, p.stdout.splitlines(), p.stderr.splitlines()

    def test_full(self):
        code, out, err = self.run_check()
        self.assertEqual(code, 1)
        self.assertEqual(out, EXPECTED_BROKEN)  # backlinks.md·_meta/* 는 보지 않음
        # 범주별 수 줄 형식과 값. 슬러그 수 — page: good·good|좋음·good#개요·t·missing-one·good(다음 줄) = 6, good.md: t = 1, index: good = 1 → 8
        self.assertEqual(err[-1], "검사 4파일 · 링크 슬러그 10 · raw 4 · output 1 · PLACEHOLDER 건너뜀 1 · 깨진 링크 5")

    def test_same_result_from_subdir(self):
        self.assertEqual(self.run_check(), self.run_check(cwd=os.path.join(self.root, "wiki", "sub")))

    def test_args_ok_file(self):
        code, out, err = self.run_check("wiki/concepts/good.md")
        self.assertEqual((code, out), (0, []))
        self.assertEqual(err[-1], "검사 1파일 · 링크 슬러그 1 · raw 0 · output 0 · PLACEHOLDER 건너뜀 0 · 깨진 링크 0")

    def test_args_broken_file(self):
        code, out, _ = self.run_check("wiki/concepts/page.md")
        self.assertEqual((code, out), (1, EXPECTED_BROKEN))

    def test_args_skip_excluded(self):
        code, out, err = self.run_check("wiki/concepts/good.md", "wiki/backlinks.md", "wiki/_meta/m.md")
        self.assertEqual((code, out), (0, []))
        self.assertIn("건너뜀: wiki/backlinks.md (측정 정의 제외)", err)
        self.assertIn("건너뜀: wiki/_meta/m.md (측정 정의 제외)", err)

    def test_args_missing_file(self):
        code, _, err = self.run_check("wiki/concepts/nope.md")
        self.assertEqual(code, 2)
        self.assertIn("오류: 파일 없음: wiki/concepts/nope.md", err)


if __name__ == "__main__":
    unittest.main(verbosity=1)
