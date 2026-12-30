"""动态流第三阶段测试：状态判定、飙升榜、关注名单与 feed 输出"""

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from github_hot.database import Database
from github_hot.events import detect_state_events, detect_trend_events
from github_hot.writer import DocumentWriter


def seed_project(db, github_id=1, full_name="a/demo", stars=900,
                 archived=False, license_name="MIT"):
    owner, name = full_name.split("/")
    project_id = db.upsert_project({
        "github_id": github_id, "full_name": full_name, "owner": owner,
        "name": name, "description": "", "html_url": "https://x",
        "language": "Python", "stars": stars, "forks": 1, "watchers": 1,
        "open_issues": 0, "created_at": "", "updated_at": "",
        "pushed_at": "2026-12-20T00:00:00Z", "topics": [],
        "license": license_name, "homepage": "", "size": 0,
        "archived": archived, "fork": False, "hotness_score": stars,
        "hotness_level": "", "is_hot": True,
    })
    return db.get_project_by_name(full_name)


class EventFeedTest(unittest.TestCase):
    def test_state_events_seed_then_detect_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Database(str(Path(tmp) / "test.db"))
            project = seed_project(db, stars=900)
            # 首次观测只建基线
            self.assertEqual(detect_state_events(db, [project]), 0)
            self.assertEqual(db.list_events(), [])

            changed = seed_project(db, stars=1200, archived=True,
                                   license_name="Apache-2.0")
            created = detect_state_events(db, [changed])
            self.assertEqual(created, 3)
            kinds = {e["kind"] for e in db.list_events()}
            self.assertEqual(
                kinds, {"star_milestone", "archived_change", "license_change"})
            # 重复判定不重复入库
            self.assertEqual(detect_state_events(db, [changed]), 0)

            event = db.list_events(status="candidate")[0]
            self.assertTrue(db.set_event_status(event["id"], "verified"))
            self.assertEqual(len(db.list_events(status="verified")), 1)
            db.close()

    def test_trend_events_latest_period_only_and_dedupe(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Database(str(Path(tmp) / "test.db"))
            db.save_trend_rankings([
                {"full_name": "a/old", "period": "weekly", "rank": 1,
                 "growth": 10, "total_stars": 100,
                 "ranking_date": "2026-12-01"},
                {"full_name": "a/new", "period": "weekly", "rank": 1,
                 "growth": 500, "total_stars": 2000,
                 "ranking_date": "2026-12-22"},
            ])
            self.assertEqual(detect_trend_events(db), 1)
            self.assertEqual(detect_trend_events(db), 0)
            self.assertEqual(db.list_events()[0]["full_name"], "a/new")
            db.close()

    def test_watchlist_and_feed_writer(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Database(str(Path(tmp) / "test.db"))
            seed_project(db, github_id=1, full_name="a/watched", stars=100)
            seed_project(db, github_id=2, full_name="b/popular", stars=99999)
            db.add_watch("a/watched", "重点关注")
            names = {p["full_name"] for p in db.get_watch_projects(top_n=1)}
            self.assertEqual(names, {"a/watched", "b/popular"})
            self.assertTrue(db.remove_watch("a/watched"))
            self.assertEqual(db.list_watchlist(), [])

            db.upsert_event({
                "full_name": "b/popular", "owner": "b", "kind": "release",
                "title": "b/popular 发布 v1.0", "summary_zh": "首个版本",
                "source_url": "https://github.com/b/popular/releases/v1.0",
                "occurred_at": "2026-12-30T00:00:00Z",
            })
            writer = DocumentWriter(output_dir=tmp)
            writer.write_feed(db.list_events())
            feed_md = (Path(tmp) / "feed" / "README.md").read_text(
                encoding="utf-8")
            self.assertIn("[新版本]", feed_md)
            self.assertIn("候选动态未经人工核实", feed_md)
            payload = json.loads((Path(tmp) / "feed" / "feed.json")
                                 .read_text(encoding="utf-8"))
            self.assertEqual(payload["events"][0]["kind"], "release")
            self.assertEqual(payload["events"][0]["status"], "candidate")
            db.close()


if __name__ == "__main__":
    unittest.main()
