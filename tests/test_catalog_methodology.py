"""目录口径与筛选的第一阶段测试"""

import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from github_hot.database import Database
from github_hot.writer import DocumentWriter


def make_project(full_name, **overrides):
    project = {
        "full_name": full_name,
        "stars": 1000,
        "forks": 100,
        "watchers": 10,
        "open_issues": 1,
        "language": "Python",
        "hotness_level": "hot",
        "created_at": "2024-01-01T00:00:00Z",
        "updated_at": "2026-12-01T00:00:00Z",
        "pushed_at": "2026-12-20T00:00:00Z",
        "license": "MIT",
        "archived": 0,
        "stars_7d_ago": 900,
        "fetch_count": 3,
        "last_fetched_at": "2026-12-22T19:14:20",
        "description": "demo",
        "description_zh": "",
        "topics": [],
    }
    project.update(overrides)
    return project


class WriterMethodologyTest(unittest.TestCase):
    def test_archived_bottom_and_growth_display(self):
        with tempfile.TemporaryDirectory() as tmp:
            writer = DocumentWriter(output_dir=tmp)
            projects = [
                make_project("a/archived-hot", archived=1),
                make_project("b/active", stars=1200),
                make_project("c/first-seen", stars=500, stars_7d_ago=500,
                             fetch_count=1, license="NOASSERTION"),
            ]
            writer.write_by_category("tools", "工具", projects)
            content = (Path(tmp) / "by-category" / "tools.md").read_text(
                encoding="utf-8")

            self.assertLess(content.index("b/active"),
                            content.index("a/archived-hot"))
            self.assertIn("a/archived-hot（已归档）", content)
            self.assertIn("Stars 新增（自首次收录） | +300", content)
            self.assertIn("Stars 新增（自首次收录） | 无数据", content)
            self.assertIn("未声明（待核实）", content)
            self.assertIn("最近推送 | 2026-12-20", content)
            self.assertIn("本页项目最近抓取日期至 2026-12-22", content)
            self.assertIn("不等于质量或安全推荐", content)

    def test_license_page_and_methodology_from_config(self):
        with tempfile.TemporaryDirectory() as tmp:
            writer = DocumentWriter(output_dir=tmp)
            writer.write_by_license("", [make_project("a/no-license",
                                                      license="")])
            self.assertTrue((Path(tmp) / "by-license" / "unknown.md").exists())

            writer.write_methodology({
                "hotness": {
                    "weights": {
                        "stars": 1.0, "forks": 2.0, "watchers": 0.5,
                        "open_issues": 0.1, "recent_growth_7d": 10.0,
                        "recent_growth_30d": 5.0,
                    },
                    "levels": {
                        "legendary": 100000, "very_hot": 20000,
                        "hot": 5000, "rising": 1000,
                    },
                }
            })
            content = (Path(tmp) / "METHODOLOGY.md").read_text(
                encoding="utf-8")
            self.assertIn("stars * 1.0", content)
            self.assertIn("首次收录时的 Stars 基线", content)
            self.assertIn("不填零、不推算", content)


class DatabaseFilterTest(unittest.TestCase):
    def test_license_active_and_archived_filters(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Database(str(Path(tmp) / "test.db"))
            recent = (datetime.now() - timedelta(days=1)).isoformat()
            old = (datetime.now() - timedelta(days=90)).isoformat()
            base = {
                "owner": "a", "description": "", "html_url": "https://x",
                "language": "Python", "stars": 100, "forks": 1,
                "watchers": 1, "open_issues": 0, "created_at": "",
                "updated_at": "", "topics": [], "homepage": "", "size": 0,
                "fork": False, "hotness_score": 1, "hotness_level": "",
                "is_hot": True,
            }
            rows = [
                ("a/keep", 1, "MIT", recent, False),
                ("a/archived", 2, "MIT", recent, True),
                ("a/old", 3, "MIT", old, False),
                ("a/apache", 4, "Apache-2.0", recent, False),
                ("a/unknown", 5, "NOASSERTION", recent, False),
            ]
            tag_id = db.get_or_create_tag("tools", "domain")
            for full_name, github_id, license_name, pushed, archived in rows:
                project_id = db.upsert_project({
                    **base,
                    "github_id": github_id,
                    "full_name": full_name,
                    "name": full_name.split("/")[1],
                    "license": license_name,
                    "pushed_at": pushed,
                    "archived": archived,
                })
                db.add_project_tag(project_id, tag_id)

            filtered = db.get_projects_by_tag(
                "tools", license_name="MIT", active_days=30,
                exclude_archived=True)
            self.assertEqual([p["full_name"] for p in filtered], ["a/keep"])

            unknown = db.get_projects_by_license("")
            self.assertEqual([p["full_name"] for p in unknown], ["a/unknown"])

            stats = db.get_stats()
            licenses = {i["license"]: i["count"]
                        for i in stats["license_distribution"]}
            self.assertEqual(licenses["MIT"], 3)
            self.assertEqual(licenses[""], 1)
            db.close()


if __name__ == "__main__":
    unittest.main()
