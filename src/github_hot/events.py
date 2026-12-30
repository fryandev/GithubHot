"""动态流事件采集：本地状态判定、趋势榜与 Release 检查"""

from datetime import datetime, timedelta, timezone
from typing import Dict, List

MILESTONES = [1000, 5000, 10000, 20000, 50000, 100000, 200000, 500000]


def _event(project: Dict, kind: str, title: str, source_url: str,
           occurred_at: str, summary_zh: str = "") -> Dict:
    return {
        "full_name": project["full_name"],
        "owner": project["owner"],
        "kind": kind,
        "title": title,
        "summary_zh": summary_zh,
        "source_url": source_url,
        "occurred_at": occurred_at,
    }


def detect_state_events(db, projects: List[Dict]) -> int:
    """对比上次观测状态，判定里程碑、归档与许可证变化。

    首次观测只保存基线，不产生事件，避免历史状态一次性涌入动态流。
    """
    created = 0
    now = datetime.now(timezone.utc).isoformat()
    for project in projects:
        state = db.get_project_state(project["full_name"])
        if state is not None:
            url = f"https://github.com/{project['full_name']}"
            for milestone in MILESTONES:
                if state["stars"] < milestone <= project["stars"]:
                    if db.upsert_event(_event(
                            project, "star_milestone",
                            f"{project['full_name']} Stars 突破 {milestone:,}",
                            f"{url}#stars-{milestone}", now)):
                        created += 1
            if bool(state["archived"]) != bool(project.get("archived")):
                action = "已归档" if project.get("archived") else "已取消归档"
                if db.upsert_event(_event(
                        project, "archived_change",
                        f"{project['full_name']} {action}",
                        f"{url}#archived-{now[:10]}", now)):
                    created += 1
            old_license = state["license"] or ""
            new_license = project.get("license") or ""
            if old_license != new_license:
                if db.upsert_event(_event(
                        project, "license_change",
                        f"{project['full_name']} 许可证变更："
                        f"{old_license or '未声明'} → {new_license or '未声明'}",
                        f"{url}#license-{now[:10]}", now)):
                    created += 1
        db.save_project_state(project)
    return created


def detect_trend_events(db) -> int:
    """最新一期 OpenGithubs 飙升榜条目转为候选事件"""
    created = 0
    for period, label in [("daily", "日"), ("weekly", "周"), ("monthly", "月")]:
        rankings = db.get_trend_rankings(period)
        if not rankings:
            continue
        latest_date = max(r["ranking_date"] for r in rankings)
        for ranking in [r for r in rankings
                        if r["ranking_date"] == latest_date]:
            full_name = ranking["full_name"]
            owner = full_name.split("/")[0]
            event = {
                "full_name": full_name,
                "owner": owner,
                "kind": "trend_entry",
                "title": f"{full_name} 进入 OpenGithubs {label}飙升榜"
                         f"第 {ranking['rank']} 名（+{ranking['growth']}）",
                "summary_zh": "",
                "source_url": f"https://github.com/{full_name}"
                              f"#trend-{period}-{ranking['ranking_date']}",
                "occurred_at": ranking["ranking_date"],
            }
            if db.upsert_event(event):
                created += 1
    return created


def fetch_release_events(db, fetcher, projects: List[Dict],
                         within_days: int = 14) -> int:
    """检查关注项目的最新 Release，只收窗口内的新版本"""
    created = 0
    cutoff = datetime.now(timezone.utc) - timedelta(days=within_days)
    for project in projects:
        try:
            release = fetcher._request(
                f"/repos/{project['full_name']}/releases/latest")
        except Exception:
            # 无 Release 的仓库返回 404，跳过；其余错误同样不阻断整批
            continue
        published = release.get("published_at") or ""
        try:
            published_at = datetime.fromisoformat(
                published.replace("Z", "+00:00"))
        except ValueError:
            continue
        if published_at < cutoff:
            continue
        tag = release.get("tag_name", "")
        name = release.get("name") or tag
        body = (release.get("body") or "").strip()
        summary = body.split("\n")[0][:200] if body else ""
        if db.upsert_event(_event(
                project, "release",
                f"{project['full_name']} 发布 {name}",
                release.get("html_url")
                or f"https://github.com/{project['full_name']}/releases",
                published, summary)):
            created += 1
    return created
