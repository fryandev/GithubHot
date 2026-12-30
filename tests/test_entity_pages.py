"""实体页第二阶段测试：项目详情页与作者页"""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from github_hot.database import Database
from github_hot.writer import DocumentWriter
from test_catalog_methodology import make_project


class EntityPageTest(unittest.TestCase):
    def test_project_and_owner_pages_link_each_other(self):
        with tempfile.TemporaryDirectory() as tmp:
            writer = DocumentWriter(output_dir=tmp,
                                    project_page_min_stars=20000)
            project = make_project(
                "microsoft/vscode", owner="microsoft", name="vscode",
                stars=180000, stars_7d_ago=179000, hotness_score=190000)
            writer.write_project_page(
                project,
                tags=[{"name": "tools", "category": "domain",
                       "confidence": 0.9}],
                related=[make_project("microsoft/typescript",
                                      owner="microsoft", name="typescript",
                                      stars=100000)],
                history=[{"stars": 180000, "forks": 30000,
                          "open_issues": 5000,
                          "fetched_at": "2026-12-22T19:14:20"}],
                owner_has_page=True,
            )
            page = (Path(tmp) / "projects" / "microsoft" / "vscode.md")
            content = page.read_text(encoding="utf-8")
            self.assertIn("[microsoft](../../owners/microsoft.md)", content)
            self.assertIn("Stars 新增（自首次收录） | +1000", content)
            self.assertIn("同领域相关项目", content)
            self.assertIn("抓取历史", content)

            writer.write_owner_page(
                "microsoft",
                [project,
                 make_project("microsoft/small", owner="microsoft",
                              name="small", stars=100, archived=1)],
                {"project_count": 2, "total_stars": 180100,
                 "archived_count": 1,
                 "latest_pushed": "2026-12-20T00:00:00Z",
                 "languages": [{"language": "TypeScript", "count": 2}]},
            )
            owner = (Path(tmp) / "owners" / "microsoft.md").read_text(
                encoding="utf-8")
            self.assertIn(
                "[microsoft/vscode](../projects/microsoft/vscode.md)", owner)
            self.assertIn("https://github.com/microsoft/small", owner)
            self.assertLess(owner.index("microsoft/vscode"),
                            owner.index("microsoft/small"))

    def test_category_links_only_projects_with_pages(self):
        with tempfile.TemporaryDirectory() as tmp:
            writer = DocumentWriter(output_dir=tmp,
                                    project_page_min_stars=20000)
            writer.write_by_category("tools", "工具", [
                make_project("a/big", owner="a", name="big", stars=30000),
                make_project("b/small", owner="b", name="small", stars=100),
            ])
            content = (Path(tmp) / "by-category" / "tools.md").read_text(
                encoding="utf-8")
            self.assertIn("[a/big](../projects/a/big.md)", content)
            self.assertNotIn("projects/b/small.md", content)


class EntityQueryTest(unittest.TestCase):
    def test_owner_stats_related_and_history(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Database(str(Path(tmp) / "test.db"))
            base = {
                "description": "", "html_url": "https://x",
                "language": "Python", "forks": 1, "watchers": 1,
                "open_issues": 0, "created_at": "", "updated_at": "",
                "pushed_at": "2026-12-20T00:00:00Z", "topics": [],
                "license": "MIT", "homepage": "", "size": 0,
                "archived": False, "fork": False, "hotness_score": 1,
                "hotness_level": "", "is_hot": True,
            }
            tag_id = db.get_or_create_tag("tools", "domain")
            ids = {}
            for github_id, full_name, stars in [
                    (1, "microsoft/a", 30000), (2, "microsoft/b", 20000),
                    (3, "microsoft/c", 100), (4, "other/d", 500)]:
                owner, name = full_name.split("/")
                ids[full_name] = db.upsert_project({
                    **base, "github_id": github_id, "full_name": full_name,
                    "owner": owner, "name": name, "stars": stars,
                })
                db.add_project_tag(ids[full_name], tag_id)
            db.record_fetch_history("microsoft/a", 30000, 1, 0)

            owners = db.get_owner_stats(min_projects=3)
            self.assertEqual([o["owner"] for o in owners], ["microsoft"])
            self.assertEqual(owners[0]["project_count"], 3)
            self.assertEqual(owners[0]["total_stars"], 50100)

            related = db.get_related_projects(ids["microsoft/a"])
            self.assertEqual(
                {p["full_name"] for p in related},
                {"microsoft/b", "microsoft/c", "other/d"})

            history = db.get_project_history("microsoft/a")
            self.assertEqual(history[0]["stars"], 30000)
            db.close()


if __name__ == "__main__":
    unittest.main()
