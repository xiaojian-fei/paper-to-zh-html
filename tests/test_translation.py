"""End-to-end checks for the local, model-independent parts of translation."""
import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

import pymupdf

from scripts.build_html import build_html_from_json
from scripts.inspect_pdf import inspect_pdf
from scripts.source_notes import translation_flags


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


class DraftTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)
        self.pdf = self.work / "paper.pdf"
        self.spec = self.work / "edition.json"
        self.out = self.work / "paper.html"
        self.a = self.work / "sections/s001.json"
        self.b = self.work / "sections/s002.json"
        with pymupdf.open() as doc:
            page = doc.new_page()
            page.insert_text((36, 50), "Abstract")
            page.insert_text((36, 100), "The agent may save 8.9% [1].")
            page = doc.new_page()
            page.insert_text((36, 50), "1 Results")
            page.insert_text((36, 110), "Table 1 | Cost")
            page.insert_text((36, 145), "Baseline 50")
            doc.set_toc([[1, "Results", 2]])
            doc.save(self.pdf)

    def start(self, mode="full", **kwargs):
        with contextlib.redirect_stdout(io.StringIO()):
            return inspect_pdf(self.pdf, self.work, draft=mode, **kwargs)

    def intro(self):
        fragment = read(self.a)
        fragment["translations"] = {"p0001": "摘要", "p0002": {"text": "智能体可能节省 8.9% [1]。", "note": "示例 <注>"}}
        write(self.a, fragment)

    def build(self, **kwargs):
        return build_html_from_json({"spec_path": self.spec, "out_html": self.out, "review_out": "review.json", **kwargs})

    def test_resume_and_build(self):
        res = self.start(skip_render=True)
        self.assertTrue(res["draft"]["created"])
        self.assertFalse((self.work / "pages").exists())
        self.assertEqual(res["tables_count"], 1)
        self.intro()
        glossary = self.work / "glossary.json"
        write(glossary, {"terms": {"agent": "智能体"}})
        before = [f.read_bytes() for f in (self.a, glossary)]
        resumed = self.start(render_pages="2", dpi=72)
        self.assertFalse(resumed["draft"]["created"])
        self.assertEqual([f.read_bytes() for f in (self.a, glossary)], before)
        self.assertEqual([Path(f).name for f in resumed["rendered_pages"]], ["page_002.png"])
        preview = self.build(preview=True)
        self.assertEqual(preview["translation"]["sections"][1]["pending"], ["p0003", "p0004", "p0005"])
        self.assertIn("翻译预览", self.out.read_text())
        previous = self.out.read_bytes()
        with self.assertRaisesRegex(ValueError, "untranslated"):
            self.build()
        self.assertEqual(previous, self.out.read_bytes())
        fragment = read(self.b)
        fragment["translations"] = {
            "p0003": "1 结果",
            "p0004": {"blocks": [{"type": "table", "id": "tab1", "caption": "表 1　成本",
                                  "table_inner_html": "<tr><th>基线</th><td>50</td></tr>"}]},
            "p0005": {"covered_by": "tab1"},
        }
        write(self.b, fragment)
        spec = read(self.spec)
        spec.update(refs_json="refs.json", source={"pdf_url": "https://example.org/paper.pdf"})
        write(self.spec, spec)
        write(self.work / "refs.json", [{"text": "A reference"}])
        report = self.build()
        self.assertEqual(report["translation"]["pending"], 0)
        self.assertEqual(report["audit"]["result"], "PASS")
        self.assertEqual(report["translation_flags"], {})
        html = self.out.read_text()
        for expected in ("示例 &lt;注&gt;", "双语对照", 'href="#ref-1"', "paper.pdf#page=1", "表 1", "The agent"):
            self.assertIn(expected, html)
        self.assertNotIn("翻译预览", html)
        self.assertEqual(report["audit"]["orig_toggles"], 0)
        review = read(self.work / "review.json")["items"][0]
        self.assertEqual(review["status"], "pending")
        self.assertEqual(review["anchor"], "p0002")
        self.assertEqual(review["source"]["page"], 1)
        fragment["translations"]["p0005"]["covered_by"] = "missing"
        write(self.b, fragment)
        with self.assertRaisesRegex(ValueError, "covered_by"):
            self.build()

    def test_quick_needs_content_and_label(self):
        self.start("quick", skip_render=True)
        with self.assertRaisesRegex(ValueError, "no translated content"):
            self.build()
        self.intro()
        self.assertGreater(self.build()["translation"]["pending"], 0)
        self.assertIn("速读节选", self.out.read_text())

    def test_guard_source_and_edition(self):
        self.start("deep", skip_render=True)
        self.intro()
        with self.assertRaisesRegex(ValueError, "untranslated"):
            self.build()
        with self.assertRaisesRegex(ValueError, "mode"):
            self.start("quick", skip_render=True)
        with self.assertRaisesRegex(ValueError, "language"):
            self.start("deep", target_lang="ja", skip_render=True)
        before = (self.work / "summary.json").read_bytes()
        self.pdf.write_bytes(self.pdf.read_bytes() + b"\n")
        with self.assertRaisesRegex(ValueError, "different edition"):
            self.start("deep", skip_render=True)
        self.assertEqual(before, (self.work / "summary.json").read_bytes())
        orig = self.work / "original/s001.json"
        for path in (orig, self.work / "glossary.json", self.a):
            with self.assertRaisesRegex(ValueError, "collides"):
                self.build(preview=True, review_out=str(path))
        orig.write_text("{}")
        with self.assertRaisesRegex(ValueError, "Original changed"):
            self.build(preview=True)

    def test_missing_section_or_translation_id(self):
        self.start(skip_render=True)
        spec = read(self.spec)
        removed = spec["sections"].pop()
        write(self.spec, spec)
        with self.assertRaisesRegex(ValueError, "inventory"):
            self.build(preview=True)
        spec["sections"].append(removed)
        write(self.spec, spec)
        fragment = read(self.a)
        fragment["translations"].pop("p0002")
        write(self.a, fragment)
        with self.assertRaisesRegex(ValueError, "translation IDs"):
            self.build(preview=True)

    def test_manual_and_legacy(self):
        section = {"id": "sec", "title": "__MAIN__", "html": "<p>旧版</p>"}
        write(self.spec, {"sections": [section]})
        self.assertNotIn("translation", self.build())
        self.assertNotIn('id="toggle-parallel"', self.out.read_text())
        section["blocks"] = [{"type": "paragraph", "id": "p1", "translation": "译文 <think>",
                              "original": "__JS__ <action> {{original}}", "source": {"page": 2}}]
        write(self.spec, {"sections": [section]})
        self.assertEqual(self.build()["audit"]["result"], "PASS")
        self.assertIn("__JS__ &lt;action&gt; {{original}}", self.out.read_text())
        self.assertIn("译文 &lt;think&gt;", self.out.read_text())

    def test_cross_page_comparison(self):
        self.start(skip_render=True)
        self.intro()
        fragment = read(self.b)
        fragment["translations"]["p0005"] = {"covered_by": "p0002"}
        write(self.b, fragment)
        report = self.build(preview=True)
        self.assertIn("numbers", report["translation_flags"]["p0002"])
        self.assertIn("pp. 1–2", self.out.read_text())
        self.assertIn("Baseline 50", read(self.work / "review.json")["items"][0]["original"])

    def test_checks_are_hints(self):
        flags = translation_flags("The agent may not gain 2.98 percentage points in Figure 2 [3] for x_i.",
                                  "见图 1，代理提高 2.97% [2]。", {"agent": "智能体"}, "zh-CN")
        self.assertTrue({"numbers", "units", "figure_refs", "citations", "variables", "term:agent",
                         "negation", "claim_strength"}.issubset(flags))
        self.assertEqual(translation_flags("Table 1: 2.98 percentage points [2, 3].",
                                           "表 1：2.98 个百分点 [2,3]。", {}, "zh-CN"), [])


if __name__ == "__main__":
    unittest.main()
