"""Markdown 文档生成模块"""

import json
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Any, Optional

from jinja2 import Template


INDEX_TEMPLATE = """# 🔥 GitHub 热门项目精选

> 文档生成：{{ update_time }}
> 数据口径：[目录口径与评分说明](METHODOLOGY.md)。热度只表达关注度，不等于质量或安全推荐；已归档项目在各列表中置底并标注。

## 📊 数据概览

| 指标 | 数值 |
|---|---|
| 收录项目总数 | {{ stats.total_projects }} |
| 热门项目数 | {{ stats.hot_projects }} |
| 涵盖语言 | {{ stats.languages|length }} 种 |
| 涵盖领域 | {{ stats.domains|length }} 个 |

## 🏷️ 热门标签

### 按语言

{% for lang in stats.languages[:15] %}- [{{ lang.name }}](by-language/{{ lang.link }}) ({{ lang.count }})
{% endfor %}
{% if stats.languages|length > 15 %}... 等共 {{ stats.languages|length }} 种语言
{% endif %}

### 按领域

{% for domain in stats.domains %}- [{{ domain.description }}](by-category/{{ domain.link }}) ({{ domain.count }})
{% endfor %}

### 按热度

{% for level in stats.levels %}- [{{ level.description }}](by-hotness/{{ level.link }}) ({{ level.count }})
{% endfor %}

### 按活跃

{% for activity in stats.activities %}- [{{ activity.description }}](by-activity/{{ activity.link }}) ({{ activity.count }})
{% endfor %}

### 按趋势

{% for trend in stats.trends %}- [{{ trend.description }}](by-trend/{{ trend.link }}) ({{ trend.count }})
{% endfor %}

### 按许可证

{% for license in stats.licenses %}- [{{ license.name }}](by-license/{{ license.link }}) ({{ license.count }})
{% endfor %}

## 📈 热门项目 Top 30

| 排名 | 项目 | ⭐ Stars | 🍴 Forks | 语言 | 许可证 | 最近推送 | 热度 |
|---|---|---|---|---|---|---|---|
{% for p in top_projects %}{{ loop.index }} | [{{ p.full_name }}](https://github.com/{{ p.full_name }}){% if p.archived %}（已归档）{% endif %}{% if p.blocked %}（⚠️ 安全拦截）{% endif %} | {{ p.stars }} | {{ p.forks }} | {{ p.language or '-' }} | {{ p.license_display }} | {{ p.pushed_at[:10] if p.pushed_at else '-' }} | {{ p.hotness_level or '-' }} |
{% endfor %}

---

*本仓库使用 [GithubHot](https://github.com/) 自动生成与维护*
"""

CATEGORY_TEMPLATE = """# {{ title }}

> {{ description }}
> 文档生成：{{ update_time }}{% if data_time %}；本页项目最近抓取日期至 {{ data_time }}{% endif %}
> 排序口径：按综合热度分降序，已归档项目置底。热度只表达关注度，不等于质量或安全推荐。详见[目录口径与评分说明]({{ methodology_link }})。

{% if total_count %}共收录 **{{ total_count }}** 个项目{% endif %}
{% if page_info %}（{{ page_info }}）{% endif %}

## 项目列表

{% for p in projects %}
### {{ global_index + loop.index }}. {% if p.has_page %}[{{ p.full_name }}]({{ project_link_prefix }}{{ p.owner }}/{{ p.name }}.md){% else %}{{ p.full_name }}{% endif %}{% if p.archived %}（已归档）{% endif %}{% if p.blocked %}（⚠️ 安全拦截）{% endif %}
{% if p.blocked %}
> ⚠️ 安全拦截：{{ p.block_reason }}。请勿下载或运行，详情见来源证据。
{% endif %}

| 属性 | 信息 |
|---|---|
| 链接 | [https://github.com/{{ p.full_name }}](https://github.com/{{ p.full_name }}) |
| ⭐ Stars | {{ p.stars }} |
| 🍴 Forks | {{ p.forks }} |
| 👀 Watchers | {{ p.watchers }} |
| 📝 Open Issues | {{ p.open_issues }} |
| 💻 主语言 | {{ p.language or '未知' }} |
| 🔥 热度等级 | {{ p.hotness_level or '-' }} |
| 📅 创建时间 | {{ p.created_at[:10] if p.created_at else '-' }} |
| 🔄 最后更新 | {{ p.updated_at[:10] if p.updated_at else '-' }} |
| 🚀 最近推送 | {{ p.pushed_at[:10] if p.pushed_at else '-' }} |
| 📈 Stars 新增（自首次收录） | {{ p.growth_display }} |
| 📜 License | {{ p.license_display }} |
| 🗄️ 状态 | {{ '已归档' if p.archived else '未归档' }} |

**简介**：
{{ p.description or '暂无描述' }}

{% if p.description_zh and p.description_zh != p.description %}**中文简介**：
{{ p.description_zh }}
{% endif %}

**Topics**：{% if p.topics and p.topics|length > 0 %}{{ p.topics | join(', ') }}{% else %}-{% endif %}

---
{% endfor %}

{% if prev_page or next_page %}
<div align="center">

{% if prev_page %}[← 上一页]({{ prev_page }}){% endif %}
{% if prev_page and next_page %} | {% endif %}
{% if next_page %}[下一页 →]({{ next_page }}){% endif %}

</div>
{% endif %}
"""

PARENT_INDEX_TEMPLATE = """# {{ title }}

> {{ description }}
> 文档生成：{{ update_time }}{% if data_time %}；本页项目最近抓取日期至 {{ data_time }}{% endif %}
> 排序口径：按综合热度分降序，已归档项目置底。详见[目录口径与评分说明](../METHODOLOGY.md)。

共收录 **{{ total_count }}** 个项目，分成 **{{ page_count }}** 页

## 分页索引

{% for page in pages %}| [第 {{ page.num }} 页]({{ page.file }}) | {{ page.start }} - {{ page.end }} |
{% endfor %}

---

*本仓库使用 [GithubHot](https://github.com/) 自动生成与维护*
"""

METHODOLOGY_TEMPLATE = """# 目录口径与评分说明

> 文档生成：{{ update_time }}。本页由 config.yaml 的 hotness 配置生成，权重与等级以配置为准。

## 数据来源与日期

- 项目元数据来自 GitHub API，趋势榜来自 OpenGithubs 社区飙升榜。
- 每个分类页标注文档生成时间与本页项目最近抓取日期；不同项目抓取日期不同，指标不是同一时刻的快照。
- 新项目靠 refresh 抓飙升榜自动补录、update 按星数抓取，不人工维护项目清单。

## 排序与热度分

- 分类列表默认按综合热度分降序，已归档项目置底并标注「已归档」。
- 热度只表达关注度，不等于质量、维护状态或安全推荐；选用前请核对许可证、最近推送与仓库现状。

综合评分公式（权重来自 config.yaml）：

```
score = stars * {{ weights.stars }} + forks * {{ weights.forks }}
        + watchers * {{ weights.watchers }} + open_issues * {{ weights.open_issues }}
        + 日均增速基线 * {{ weights.recent_growth_7d }}（7 日口径）
        + 日均增速基线 * {{ weights.recent_growth_30d }}（30 日口径）
```

热门等级门槛：传奇级 Stars >= {{ levels.legendary }}，非常热门 >= {{ levels.very_hot }}，
热门 >= {{ levels.hot }}；新兴与基础热门还参考增速与 fork 数，见 config.yaml。

## 增速口径（重要）

- 数据库中的 stars_7d_ago / stars_30d_ago 保存的是项目首次收录时的 Stars 基线，
  不是滚动的 7 日前或 30 日前快照。因此列表中的「Stars 新增（自首次收录）」
  是当前 Stars 与首次收录基线的差值，时间跨度因项目而异，不能当作近 7 日新增比较。
- 只抓取过一次、没有可比基线的项目显示「无数据」，不填零、不推算。
- 真实零增长与基线未更新在现有数据中无法完全区分，增速只作参考。

## 许可证口径

- 许可证取 GitHub API 的 license 字段；为空或 NOASSERTION 的项目显示「未声明（待核实）」，
  并归入 by-license/unknown.md，不推断其授权状态。
- 许可证分组只按字段值归类，不构成法律意见；商用前请查仓库原文。

## 已归档项目

- archived 字段来自 GitHub API。已归档项目保留收录、置底展示并标注，
  CLI 查询可用 --exclude-archived 排除。
"""

README_TEMPLATE = """# {{ title }}

> 一个持续更新的 GitHub 热门项目数据库与文档系统

## ✨ 项目特点

- 📊 **量化热门标准**：基于 Stars、Forks、增速等多维度评分，不是凭感觉
- 🏷️ **多维度分类**：按语言、领域、热度等级分门别类
- 🔄 **可持续更新**：支持定期抓取和增量更新
- 🌐 **中文文档**：所有项目信息整理为中文，便于国内开发者查阅
- 🔍 **快速检索**：通过标签和分类快速找到感兴趣的项目

## 📁 目录结构

```
.
├── data/               # SQLite 数据库
│   └── github_hot.db
├── docs/               # 生成的文档
│   ├── README.md       # 总览
│   ├── by-language/    # 按语言分类
│   ├── by-category/    # 按领域分类
│   ├── by-hotness/     # 按热度分类
│   ├── by-activity/    # 按活跃分类
│   ├── by-trend/       # 按趋势分类
│   ├── by-license/     # 按许可证分类
│   ├── projects/       # 项目详情页（Stars 达门槛）
│   ├── owners/         # 作者与组织页
│   ├── feed/           # 动态流
│   └── METHODOLOGY.md  # 目录口径与评分说明
├── src/                # 源代码
│   └── github_hot/
├── config.yaml         # 配置文件
└── README.md           # 本文件
```

## 🚀 快速开始

### 安装依赖

```bash
pip install -r requirements.txt
```

### 配置 GitHub Token（可选但推荐）

```bash
export GITHUB_TOKEN="your_github_personal_access_token"
```

### 运行命令

本项目通过 `PYTHONPATH=src` 方式运行：

```bash
# 抓取热门项目
PYTHONPATH=src python -m github_hot.cli fetch

# 更新热门评分
PYTHONPATH=src python -m github_hot.cli score

# 生成分类标签
PYTHONPATH=src python -m github_hot.cli classify

# 生成文档
PYTHONPATH=src python -m github_hot.cli generate

# 一键执行全部
PYTHONPATH=src python -m github_hot.cli update

# 日常刷新（推荐）
PYTHONPATH=src python -m github_hot.cli refresh
```

### 查询项目

```bash
# 查看热门项目 Top 20
PYTHONPATH=src python -m github_hot.cli list-projects --limit 20

# 按语言筛选
PYTHONPATH=src python -m github_hot.cli list-projects --language python

# 按领域筛选
PYTHONPATH=src python -m github_hot.cli list-projects --tag ai-ml

# 按最低 Stars 筛选
PYTHONPATH=src python -m github_hot.cli list-projects --min-stars 10000

# 按许可证、最近活跃天数筛选，并排除已归档
PYTHONPATH=src python -m github_hot.cli list-projects --license MIT --active-days 30 --exclude-archived

# 查看单个项目详情
PYTHONPATH=src python -m github_hot.cli info owner/repo

# 查看统计
PYTHONPATH=src python -m github_hot.cli stats
```

## 📏 热门判定标准

| 等级 | 条件 |
|---|---|
| ⭐⭐⭐ 传奇级 | Stars >= 100,000 |
| ⭐⭐ 非常热门 | Stars >= 20,000 |
| ⭐ 热门 | Stars >= 5,000 |
| 🚀 新兴 | 7日增速 >= 100 或 30日增速 >= 500 |

综合评分公式与增速口径见 [docs/METHODOLOGY.md](docs/METHODOLOGY.md)，
该页由 config.yaml 生成。注意增速基线是首次收录时的 Stars，
不是滚动的 7 日前快照；热度只表达关注度，不等于质量或安全推荐。

## 📄 文档分类

- [按语言分类](docs/by-language/)
- [按领域分类](docs/by-category/)
- [按热度分类](docs/by-hotness/)
- [按活跃分类](docs/by-activity/)
- [按趋势分类](docs/by-trend/)
- [按许可证分类](docs/by-license/)
- [目录口径与评分说明](docs/METHODOLOGY.md)

## 📝 License

MIT
"""


PROJECT_TEMPLATE = """# {{ p.full_name }}{% if p.archived %}（已归档）{% endif %}{% if p.blocked %}（⚠️ 安全拦截）{% endif %}
{% if p.blocked %}
> ⚠️ 安全拦截：{{ p.block_reason }}。请勿下载或运行，详情见来源证据。
{% endif %}

> 文档生成：{{ update_time }}{% if p.last_fetched_at %}；最近抓取：{{ p.last_fetched_at[:10] }}{% endif %}
> 口径见[目录口径与评分说明](../../METHODOLOGY.md)。热度只表达关注度，不等于质量或安全推荐。

| 属性 | 信息 |
|---|---|
| 链接 | [https://github.com/{{ p.full_name }}](https://github.com/{{ p.full_name }}) |
{% if owner_has_page %}| 作者 / 组织 | [{{ p.owner }}](../../owners/{{ p.owner }}.md) |
{% else %}| 作者 / 组织 | {{ p.owner }} |
{% endif %}| ⭐ Stars | {{ p.stars }} |
| 📈 Stars 新增（自首次收录） | {{ p.growth_display }} |
| 🍴 Forks | {{ p.forks }} |
| 👀 Watchers | {{ p.watchers }} |
| 📝 Open Issues | {{ p.open_issues }} |
| 💻 主语言 | {{ p.language or '未知' }} |
| 🔥 热度等级 | {{ p.hotness_level or '-' }}（分 {{ p.hotness_score }}） |
| 📅 创建时间 | {{ p.created_at[:10] if p.created_at else '-' }} |
| 🚀 最近推送 | {{ p.pushed_at[:10] if p.pushed_at else '-' }} |
| 📜 License | {{ p.license_display }} |
| 🗄️ 状态 | {{ '已归档' if p.archived else '未归档' }} |

**简介**：
{{ p.description or '暂无描述' }}

{% if p.description_zh and p.description_zh != p.description %}**中文简介**：
{{ p.description_zh }}
{% endif %}

**Topics**：{% if p.topics %}{{ p.topics | join(', ') }}{% else %}-{% endif %}

{% if tags %}## 分类标签

| 标签 | 类别 | 置信度 |
|---|---|---|
{% for t in tags %}| {{ t.name }} | {{ t.category }} | {{ t.confidence }} |
{% endfor %}{% endif %}
{% if history %}## 抓取历史（最近 {{ history|length }} 次）

| 抓取时间 | Stars | Forks | Open Issues |
|---|---|---|---|
{% for h in history %}| {{ h.fetched_at[:10] }} | {{ h.stars }} | {{ h.forks }} | {{ h.open_issues }} |
{% endfor %}{% endif %}
{% if related %}## 同领域相关项目

{% for r in related %}- [{{ r.full_name }}](https://github.com/{{ r.full_name }}){% if r.archived %}（已归档）{% endif %}{% if r.blocked %}（⚠️ 安全拦截）{% endif %} ⭐ {{ r.stars }} · {{ r.language or '-' }} · {{ r.license_display }}
{% endfor %}{% endif %}
"""

OWNER_TEMPLATE = """# {{ owner }}

> 文档生成：{{ update_time }}
> 口径见[目录口径与评分说明](../METHODOLOGY.md)。只统计已收录项目，不代表作者全部仓库。

| 指标 | 数值 |
|---|---|
| 收录项目数 | {{ stats.project_count }} |
| 总 Stars | {{ stats.total_stars }} |
| 已归档项目 | {{ stats.archived_count }} |
| 最近推送 | {{ stats.latest_pushed[:10] if stats.latest_pushed else '-' }} |

{% if stats.languages %}## 语言分布

{% for lang in stats.languages %}- {{ lang.language or '未知' }}：{{ lang.count }}
{% endfor %}{% endif %}
## 项目列表

| 项目 | ⭐ Stars | 语言 | 许可证 | 最近推送 | 状态 |
|---|---|---|---|---|---|
{% for p in projects %}| {% if p.has_page %}[{{ p.full_name }}](../projects/{{ p.owner }}/{{ p.name }}.md){% else %}[{{ p.full_name }}](https://github.com/{{ p.full_name }}){% endif %} | {{ p.stars }} | {{ p.language or '-' }} | {{ p.license_display }} | {{ p.pushed_at[:10] if p.pushed_at else '-' }} | {{ '⚠️ 安全拦截' if p.blocked else ('已归档' if p.archived else '未归档') }} |
{% endfor %}
"""


class DocumentWriter:
    """Markdown 文档生成器"""

    PAGE_SIZE = 100  # 每页最多项目数

    def __init__(self, output_dir: str = "docs",
                 project_page_min_stars: int = 20000,
                 blocked_reasons: Dict[str, str] = None):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.project_page_min_stars = project_page_min_stars
        self.blocked_reasons = blocked_reasons or {}

    def _normalize_project(self, project: Dict[str, Any]) -> Dict[str, Any]:
        """规范化项目数据，确保 topics 等字段格式正确"""
        p = dict(project)
        topics = p.get("topics")
        if isinstance(topics, str):
            try:
                p["topics"] = json.loads(topics)
            except (json.JSONDecodeError, TypeError):
                p["topics"] = []
        elif topics is None:
            p["topics"] = []

        p["archived"] = bool(p.get("archived"))
        license_name = (p.get("license") or "").strip()
        p["license_display"] = (
            license_name if license_name and license_name != "NOASSERTION"
            else "未声明（待核实）"
        )

        # stars_7d_ago 是首次收录时的基线，不是滚动 7 日前快照；
        # 只抓取过一次的项目没有可比基线，显示无数据而不是零增长。
        stars = p.get("stars") or 0
        baseline = p.get("stars_7d_ago") or 0
        fetch_count = p.get("fetch_count") or 1
        if fetch_count <= 1 or baseline <= 0:
            p["growth_display"] = "无数据"
        else:
            growth = stars - baseline
            p["growth_display"] = f"+{growth}" if growth > 0 else str(growth)

        p["has_page"] = stars >= self.project_page_min_stars
        p["block_reason"] = self.blocked_reasons.get(p.get("full_name", ""))
        p["blocked"] = bool(p["block_reason"])
        return p

    def _write_paginated(self, out_dir: Path, base_filename: str, title: str,
                         description: str, projects: List[Dict], doc_type: str):
        """写入分页文档，超过PAGE_SIZE则拆分"""
        total = len(projects)
        normalized = [self._normalize_project(p) for p in projects]
        # 已归档置底；稳定排序保留组内原有顺序（热度或趋势名次）
        normalized.sort(key=lambda p: (p["blocked"], p["archived"]))
        update_time = datetime.now().strftime("%Y-%m-%d %H:%M")
        fetch_dates = [
            str(p["last_fetched_at"])[:10]
            for p in normalized if p.get("last_fetched_at")
        ]
        data_time = max(fetch_dates) if fetch_dates else ""

        if total <= self.PAGE_SIZE:
            # 不超页，直接写入单文件
            template = Template(CATEGORY_TEMPLATE)
            content = template.render(
                title=title,
                description=description,
                update_time=update_time,
                data_time=data_time,
                methodology_link="../METHODOLOGY.md",
                project_link_prefix="../projects/",
                total_count=total,
                page_info="",
                projects=normalized,
                global_index=0,
                prev_page=None,
                next_page=None,
            )
            (out_dir / f"{base_filename}.md").write_text(content, encoding="utf-8")
            print(f"  ✅ {doc_type}文档: docs/{out_dir.name}/{base_filename}.md ({total} 个项目)")
            return base_filename + ".md"

        # 需要分页：创建子目录
        sub_dir = out_dir / base_filename
        sub_dir.mkdir(exist_ok=True)

        page_count = (total + self.PAGE_SIZE - 1) // self.PAGE_SIZE
        pages_info = []

        for page_idx in range(page_count):
            start = page_idx * self.PAGE_SIZE
            end = min(start + self.PAGE_SIZE, total)
            page_projects = normalized[start:end]
            page_num = page_idx + 1
            page_file = f"{base_filename}-{page_num:02d}.md"

            # 上下页链接
            prev_page = f"{base_filename}-{page_num - 1:02d}.md" if page_idx > 0 else None
            next_page = f"{base_filename}-{page_num + 1:02d}.md" if page_idx < page_count - 1 else None

            template = Template(CATEGORY_TEMPLATE)
            content = template.render(
                title=f"{title} - 第 {page_num} 页",
                description=description,
                update_time=update_time,
                data_time=data_time,
                methodology_link="../../METHODOLOGY.md",
                project_link_prefix="../../projects/",
                total_count=total,
                page_info=f"第 {page_num}/{page_count} 页",
                projects=page_projects,
                global_index=start,
                prev_page=prev_page,
                next_page=next_page,
            )
            (sub_dir / page_file).write_text(content, encoding="utf-8")

            pages_info.append({
                "num": page_num,
                "file": f"{base_filename}/{page_file}",
                "start": start + 1,
                "end": end,
            })

        # 写入父索引文档
        parent_template = Template(PARENT_INDEX_TEMPLATE)
        parent_content = parent_template.render(
            title=title,
            description=description,
            update_time=update_time,
            data_time=data_time,
            total_count=total,
            page_count=page_count,
            pages=pages_info,
        )
        (out_dir / f"{base_filename}.md").write_text(parent_content, encoding="utf-8")
        print(f"  ✅ {doc_type}文档: docs/{out_dir.name}/{base_filename}.md ({total} 个项目, {page_count} 页)")
        return f"{base_filename}.md"

    def write_index(self, projects: List[Dict], stats: Dict[str, Any]):
        """写入首页索引"""
        # 准备统计数据
        languages = []
        for lang in stats.get("language_distribution", []):
            name = lang["language"]
            count = lang["count"]
            # 判断是否分页
            link = f"{self._slugify(name)}.md"
            languages.append({
                "name": name,
                "count": count,
                "link": link,
            })
        languages.sort(key=lambda x: x["count"], reverse=True)

        # 从 level_distribution 动态构建热度统计
        level_counts = {lv["level"]: lv["count"] for lv in stats.get("level_distribution", [])}
        levels = [
            {"name": "legendary", "description": "⭐⭐⭐ 传奇级", "file": "legendary.md", "count": level_counts.get("legendary", 0)},
            {"name": "very-hot", "description": "⭐⭐ 非常热门", "file": "very-hot.md", "count": level_counts.get("very-hot", 0)},
            {"name": "hot", "description": "⭐ 热门", "file": "hot.md", "count": level_counts.get("hot", 0)},
            {"name": "rising", "description": "🚀 新兴热门", "file": "rising.md", "count": level_counts.get("rising", 0)},
        ]
        # 保留所有热度等级，即使 count=0 也显示链接
        for lv in levels:
            lv["link"] = lv["file"]

        # 活跃统计
        activity_dist = stats.get("activity_distribution", {})
        activity_map = {
            "daily": "🔥 最近7天活跃",
            "weekly": "📅 最近30天活跃",
            "monthly": "📆 最近90天活跃",
        }
        activities = []
        for key, desc in activity_map.items():
            count = activity_dist.get(key, 0)
            if count > 0:
                activities.append({
                    "name": key,
                    "description": desc,
                    "link": f"{key}.md",
                    "count": count,
                })

        # 趋势统计
        trend_stats = stats.get("trend_stats", {})
        trend_map = {
            "daily": "📈 日飙升榜",
            "weekly": "📊 周飙升榜",
            "monthly": "📉 月飙升榜",
        }
        trends = []
        for key, desc in trend_map.items():
            ts = trend_stats.get(key, {})
            count = ts.get("count", 0)
            if count > 0:
                trends.append({
                    "name": key,
                    "description": desc,
                    "link": f"{key}.md",
                    "count": count,
                })

        # 领域统计
        domain_distribution = stats.get("domain_distribution", [])
        domain_map = {
            "ai-ml": "🤖 AI / 机器学习",
            "web-dev": "🌐 Web 开发",
            "devops": "🔧 DevOps",
            "database": "🗄️ 数据库",
            "infrastructure": "🏗️ 基础设施",
            "security": "🔒 安全",
            "tools": "🛠️ 工具",
            "mobile": "📱 移动端",
            "data-science": "📊 数据科学",
            "blockchain": "⛓️ 区块链",
            "game-dev": "🎮 游戏开发",
            "embedded": "🔌 嵌入式 / IoT",
        }
        domains = []
        for d in domain_distribution:
            name = d.get("name", "")
            domains.append({
                "name": name,
                "description": domain_map.get(name, name),
                "link": f"{name}.md",
                "count": d.get("count", 0),
            })
        domains.sort(key=lambda x: x["count"], reverse=True)
        if not domains:
            for name, desc in domain_map.items():
                domains.append({"name": name, "description": desc, "link": f"{name}.md", "count": 0})

        licenses = []
        for item in stats.get("license_distribution", []):
            name = item.get("license") or ""
            display = name if name and name != "NOASSERTION" else "未声明（待核实）"
            licenses.append({
                "name": display,
                "count": item.get("count", 0),
                "link": f"{self._license_slug(name)}.md",
            })

        top_projects = [self._normalize_project(p) for p in projects]
        top_projects.sort(key=lambda p: (p["blocked"], p["archived"]))

        template = Template(INDEX_TEMPLATE)
        content = template.render(
            update_time=datetime.now().strftime("%Y-%m-%d %H:%M"),
            stats={
                "total_projects": stats.get("total_projects", 0),
                "hot_projects": stats.get("hot_projects", 0),
                "languages": languages,
                "domains": domains,
                "levels": levels,
                "activities": activities,
                "trends": trends,
                "licenses": licenses,
            },
            top_projects=top_projects[:30],
        )

        (self.output_dir / "README.md").write_text(content, encoding="utf-8")
        print(f"  ✅ 首页索引: docs/README.md")

    def write_by_language(self, language: str, projects: List[Dict]):
        """按语言写入文档"""
        out_dir = self.output_dir / "by-language"
        out_dir.mkdir(exist_ok=True)
        filename = self._slugify(language)
        self._write_paginated(
            out_dir, filename,
            f"💻 {language} 热门项目",
            f"使用 {language} 开发的热门开源项目",
            projects,
            "语言",
        )

    def write_by_category(self, category: str, description: str, projects: List[Dict]):
        """按领域写入文档"""
        out_dir = self.output_dir / "by-category"
        out_dir.mkdir(exist_ok=True)
        self._write_paginated(
            out_dir, category,
            description,
            f"{description} 相关的热门开源项目",
            projects,
            "领域",
        )

    def write_by_hotness(self, level: str, description: str, projects: List[Dict]):
        """按热度写入文档"""
        out_dir = self.output_dir / "by-hotness"
        out_dir.mkdir(exist_ok=True)
        self._write_paginated(
            out_dir, level,
            description,
            f"{description} 项目列表",
            projects,
            "热度",
        )

    def write_by_trend(self, trend_type: str, description: str, projects: List[Dict]):
        """按趋势写入文档（显示增长量）"""
        out_dir = self.output_dir / "by-trend"
        out_dir.mkdir(exist_ok=True)
        self._write_paginated(
            out_dir, trend_type,
            description,
            f"{description} 项目列表",
            projects,
            "趋势",
        )

    def write_by_activity(self, activity_type: str, description: str, projects: List[Dict]):
        """按活跃写入文档"""
        out_dir = self.output_dir / "by-activity"
        out_dir.mkdir(exist_ok=True)
        self._write_paginated(
            out_dir, activity_type,
            description,
            f"{description} 项目列表",
            projects,
            "活跃",
        )

    def write_by_license(self, license_name: str, projects: List[Dict]):
        """按许可证写入文档；未声明与 NOASSERTION 归入 unknown"""
        out_dir = self.output_dir / "by-license"
        out_dir.mkdir(exist_ok=True)
        display = (
            license_name
            if license_name and license_name != "NOASSERTION"
            else "未声明（待核实）"
        )
        self._write_paginated(
            out_dir, self._license_slug(license_name),
            f"📜 {display} 许可证项目",
            f"许可证字段为 {display} 的热门开源项目",
            projects,
            "许可证",
        )

    def write_methodology(self, config: Dict[str, Any]):
        """按 config.yaml 生成目录口径与评分说明"""
        hotness = config.get("hotness", {})
        template = Template(METHODOLOGY_TEMPLATE)
        content = template.render(
            update_time=datetime.now().strftime("%Y-%m-%d %H:%M"),
            weights=hotness.get("weights", {}),
            levels=hotness.get("levels", {}),
        )
        (self.output_dir / "METHODOLOGY.md").write_text(content, encoding="utf-8")
        print("  ✅ 口径说明: docs/METHODOLOGY.md")

    def write_project_page(self, project: Dict[str, Any],
                           tags: List[Dict], related: List[Dict],
                           history: List[Dict], owner_has_page: bool):
        """写入单个项目详情页 docs/projects/{owner}/{name}.md"""
        p = self._normalize_project(project)
        out_dir = self.output_dir / "projects" / p["owner"]
        out_dir.mkdir(parents=True, exist_ok=True)
        template = Template(PROJECT_TEMPLATE)
        content = template.render(
            p=p,
            tags=tags,
            related=[self._normalize_project(r) for r in related],
            history=history,
            owner_has_page=owner_has_page,
            update_time=datetime.now().strftime("%Y-%m-%d %H:%M"),
        )
        (out_dir / f"{p['name']}.md").write_text(content, encoding="utf-8")

    def write_owner_page(self, owner: str, projects: List[Dict],
                         stats: Dict[str, Any]):
        """写入作者与组织页 docs/owners/{owner}.md"""
        out_dir = self.output_dir / "owners"
        out_dir.mkdir(exist_ok=True)
        normalized = [self._normalize_project(p) for p in projects]
        normalized.sort(key=lambda p: (p["blocked"], p["archived"]))
        template = Template(OWNER_TEMPLATE)
        content = template.render(
            owner=owner,
            projects=normalized,
            stats=stats,
            update_time=datetime.now().strftime("%Y-%m-%d %H:%M"),
        )
        (out_dir / f"{owner}.md").write_text(content, encoding="utf-8")

    def write_feed(self, events: List[Dict]):
        """写入动态流 docs/feed/README.md 与 feed.json"""
        out_dir = self.output_dir / "feed"
        out_dir.mkdir(exist_ok=True)
        kind_labels = {
            "release": "新版本",
            "star_milestone": "星数里程碑",
            "archived_change": "归档状态",
            "license_change": "许可证变更",
            "trend_entry": "飙升榜",
        }
        lines = [
            "# 动态流",
            "",
            f"> 文档生成：{datetime.now().strftime('%Y-%m-%d %H:%M')}",
            "> 候选动态未经人工核实，结论以来源链接原文为准；"
            "已核实与已忽略状态在条目中标注。",
            "",
        ]
        for event in events:
            status = {"candidate": "候选", "verified": "已核实",
                      "ignored": "已忽略"}.get(event["status"], event["status"])
            lines.append(
                f"- {str(event['occurred_at'])[:10]} "
                f"[{kind_labels.get(event['kind'], event['kind'])}] "
                f"[{event['title']}]({event['source_url']})（{status}）"
            )
            if event.get("summary_zh"):
                lines.append(f"  - {event['summary_zh']}")
        if not events:
            lines.append("暂无动态。")
        (out_dir / "README.md").write_text(
            "\n".join(lines) + "\n", encoding="utf-8")

        payload = {
            "generated_at": datetime.now().isoformat(timespec="seconds"),
            "events": [
                {
                    "id": e["id"],
                    "full_name": e["full_name"],
                    "owner": e["owner"],
                    "kind": e["kind"],
                    "title": e["title"],
                    "summary_zh": e.get("summary_zh", ""),
                    "source_url": e["source_url"],
                    "occurred_at": e["occurred_at"],
                    "status": e["status"],
                }
                for e in events
            ],
        }
        (out_dir / "feed.json").write_text(
            json.dumps(payload, ensure_ascii=False, indent=2),
            encoding="utf-8")
        print(f"  ✅ 动态流: docs/feed/ ({len(events)} 条)")

    def write_project_readme(self, title: str = "GithubHot"):
        """写入项目根目录 README"""
        template = Template(README_TEMPLATE)
        content = template.render(title=title)
        Path("README.md").write_text(content, encoding="utf-8")
        print(f"  ✅ 项目 README: README.md")

    @staticmethod
    def _license_slug(license_name: str) -> str:
        """许可证文件名；未声明统一为 unknown"""
        name = (license_name or "").strip()
        if not name or name == "NOASSERTION":
            return "unknown"
        return name.lower().replace(" ", "-").replace("+", "plus").replace("/", "-")

    @staticmethod
    def _slugify(text: str) -> str:
        """将文本转为文件名友好的格式"""
        return text.lower().replace(" ", "-").replace("#", "sharp").replace("+", "plus").replace("/", "-")
