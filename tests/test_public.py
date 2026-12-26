"""离线验证公开目录、读者入口、出处和发布范围。"""

import posixpath
import re
import shutil
import struct
import subprocess
import unittest
import zlib
from pathlib import Path
from urllib.parse import unquote, urlsplit


ROOT = Path(__file__).resolve().parents[1]
PUBLIC = ROOT / "公开版"
DOCS = {"README.md", "CONTRIBUTING.md", "CHANGELOG.md", "LICENSE", "LICENSE-MIT"}
TESTS = {"tests/" + p.name for p in (ROOT / "tests").glob("test_*.py")}
# 公开版用行内 Markdown 链接和 ATX 标题。忽略示例代码里的 Markdown。
LINK = re.compile(r"(!?)\[[^\]\n]*\]\(([^)\n]+)\)")
FENCE = re.compile(r"^```[^\n]*\n.*?^```[ \t]*$", re.M | re.S)


def inventory():
    return {
        path.relative_to(ROOT).as_posix()
        for pattern in ("*.md", "images/*.png", "models/*.cir")
        for path in PUBLIC.glob(pattern)
        if not path.name.startswith(".")
    }


def anchors(text):
    for title in re.findall(r"^#{1,6} (.+)$", text, re.M):
        yield re.sub(r"[^\w -]", "", title.lower().strip()).replace(" ", "-")


class PublicEdition(unittest.TestCase):
    def test_tracked_files(self):
        if not (ROOT / ".git").exists() or not shutil.which("git"):
            self.skipTest("需要 Git 工作副本才能检查跟踪范围")
        raw = subprocess.check_output(["git", "ls-files", "--stage", "-z"], cwd=ROOT)
        tracked = set()
        for entry in raw.decode("utf-8").split("\0"):
            if entry:
                meta, path = entry.split("\t", 1)
                self.assertEqual(meta.split()[0], "100644", path)
                tracked.add(path)
        allowed = DOCS | TESTS | {".gitignore", ".gitattributes"} | inventory()
        self.assertEqual(len(tracked - allowed), 0, "存在超出发布范围的跟踪文件，请在本地核对 git ls-files")
        self.assertEqual(allowed - tracked, set(), "有文件未加入 Git")

    def test_links_and_reachability(self):
        files = inventory() | DOCS | TESTS
        pages = {p: FENCE.sub("", (ROOT / p).read_text(encoding="utf-8"))
                 for p in files if p.endswith(".md")}
        graph = {p: set() for p in files}
        for page, body in pages.items():
            self.assertNotIn("[[", body, page)
            for match in LINK.finditer(body):
                image, target = match.groups()
                label = f"{page} → {target}"
                parts = urlsplit(target)
                if parts.scheme == "https" and parts.hostname and not image:
                    continue
                self.assertFalse(parts.scheme or parts.netloc, label)
                path = unquote(parts.path)
                self.assertNotIn("\\", path, label)
                dest = posixpath.join(posixpath.dirname(page), path) if path else page
                dest = posixpath.normpath(dest)
                self.assertTrue(dest in files, label)
                self.assertEqual(bool(image), dest.endswith(".png"), label)
                if parts.fragment:
                    self.assertIn(unquote(parts.fragment), set(anchors(pages.get(dest, ""))), label)
                graph[page].add(dest)

        for start, required in [("README.md", files), ("公开版/README.md", inventory())]:
            seen = set()
            todo = [start]
            while todo:
                page = todo.pop()
                if page not in seen:
                    seen.add(page)
                    todo.extend(graph[page])
            self.assertEqual(seen, required, start)

    def test_article_sources_and_backlinks(self):
        for path in PUBLIC.glob("*.md"):
            if path.name == "README.md" or path.name.startswith("."):
                continue
            text = path.read_text(encoding="utf-8")
            self.assertRegex(text, r"\n## 资料与依据\n\n[^\s#\[]", path.name)
            self.assertIn("[返回目录](README.md)", text, path.name)

    def test_readme_counts(self):
        files = inventory()
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        articles = sum(p.endswith(".md") for p in files) - 1
        images = sum(p.endswith(".png") for p in files)
        models = sum(p.endswith(".cir") for p in files)
        self.assertIn(f"公开版共 **{articles} 篇**", readme)
        self.assertIn(f"{images} 张图和 {models} 份网表", readme)

    def test_png_integrity(self):
        for path in (PUBLIC / "images").glob("*.png"):
            with self.subTest(image=path.name):
                data = path.read_bytes()
                self.assertTrue(data.startswith(b"\x89PNG\r\n\x1a\n"))
                offset = 8
                chunks = []
                while offset < len(data):
                    length, kind = struct.unpack_from(">I4s", data, offset)
                    end = offset + 8 + length
                    self.assertLessEqual(end + 4, len(data))
                    expected, = struct.unpack_from(">I", data, end)
                    self.assertEqual(zlib.crc32(data[offset + 4:end]), expected)
                    chunks.append(kind)
                    offset = end + 4
                self.assertEqual(chunks[:1], [b"IHDR"])
                self.assertIn(b"IDAT", chunks)
                self.assertEqual(chunks[-1:], [b"IEND"])
