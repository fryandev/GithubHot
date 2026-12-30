"""纠错与安全拦截第四阶段测试"""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from github_hot.database import Database
from github_hot.writer import DocumentWriter
from test_catalog_methodology import make_project


class SafetyTest(unittest.TestCase):
    def test_block_unblock_keeps_record_and_alias(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Database(str(Path(tmp) / "test.db"))
            db.block_project("a/bad", "含恶意代码", "https://example.com/report")
            self.assertEqual(db.get_blocked_reasons(),
                             {"a/bad": "含恶意代码"})
            self.assertTrue(db.unblock_project("a/bad", "上游已修复并复核"))
            self.assertEqual(db.get_blocked_reasons(), {})
            rows = db.list_safety_blocks(include_lifted=True)
            self.assertEqual(rows[0]["lift_reason"], "上游已修复并复核")
            self.assertIsNotNone(rows[0]["lifted_at"])

            db.add_alias("old/name", "new/name")
            self.assertEqual(db.resolve_alias("old/name"), "new/name")
            self.assertEqual(db.resolve_alias("other/x"), "other/x")
            db.close()

    def test_blocked_project_bottom_with_warning(self):
        with tempfile.TemporaryDirectory() as tmp:
            writer = DocumentWriter(
                output_dir=tmp,
                blocked_reasons={"a/bad": "含恶意代码"})
            writer.write_by_category("tools", "工具", [
                make_project("a/bad", owner="a", name="bad", stars=99999),
                make_project("b/good", owner="b", name="good", stars=100),
            ])
            content = (Path(tmp) / "by-category" / "tools.md").read_text(
                encoding="utf-8")
            self.assertLess(content.index("b/good"), content.index("a/bad"))
            self.assertIn("⚠️ 安全拦截：含恶意代码", content)

            writer.write_project_page(
                make_project("a/bad", owner="a", name="bad", stars=99999),
                tags=[], related=[], history=[], owner_has_page=False)
            page = (Path(tmp) / "projects" / "a" / "bad.md").read_text(
                encoding="utf-8")
            self.assertIn("请勿下载或运行", page)


if __name__ == "__main__":
    unittest.main()
