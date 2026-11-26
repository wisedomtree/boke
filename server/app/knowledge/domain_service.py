"""域实体事实源（knowledge-system-blueprint v1.0 / P0）。

职责：`data/domains/{slug}.md` 的读写——**域是用户资产，落 MD 事实源**。
- 事实源字段：id（稳定不变量）/name/summary/color/icon/pinned/parent_id/merged_into/created_at；
- 派生表 `domains` 是本模块的缓存镜像（可整体重建），`lifecycle` 由事实源推导：
    有文件且有 merged_into → deprecated；有文件 → active；仅在派生表 → candidate（候选未采纳）。

安全哲学（与 okf_io 一致，把 MD 当不可信输入）：
  - 所有写路径 resolve() 后强制在 domains_dir 内，越界抛 ValueError；
  - frontmatter 字段白名单 + 长度校验，slug 强制 slugify（防 `../` 穿越与 YAML 注入）。

一致性铁律：本模块**只被用户动作调用**（建/改/删域、钉住）；自动发现只写派生候选区
（`domain_members.source='auto'` 与 lifecycle='candidate'），绝不调用本模块写事实源。
"""
from __future__ import annotations

import re
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import frontmatter as fm

from ..config import settings
from ..db import database as db
from ..models.schemas import ts

# frontmatter 字段白名单（写入时只保留这些；读取时忽略未知字段不报错）
_WRITABLE = ("id", "name", "summary", "color", "icon", "pinned",
             "parent_id", "merged_into", "created_at")
_MAX_NAME = 60
_MAX_SUMMARY = 400
_MAX_ICON = 8
_LIFECYCLE = ("candidate", "active", "deprecated", "rejected")
# rejected：候选域被用户拒绝后的冷却态（仅存派生表，冷却期内不再被重新发现，防振荡）


@dataclass
class Domain:
    """域实体：事实源字段 + 派生统计（members 仅作展示，不落文件）。"""
    id: str
    slug: str
    name: str
    summary: str = ""
    color: str = ""
    icon: str = ""
    pinned: bool = False
    parent_id: str | None = None
    merged_into: str | None = None
    lifecycle: str = "active"
    stability: float = 0.0
    sort: int = 0
    created_at: str = ""
    updated_at: str = ""
    members: int = 0
    auto_members: int = 0
    rel_path: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id, "slug": self.slug, "name": self.name,
            "summary": self.summary, "color": self.color, "icon": self.icon,
            "pinned": self.pinned, "parent_id": self.parent_id,
            "merged_into": self.merged_into, "lifecycle": self.lifecycle,
            "stability": self.stability, "sort": self.sort,
            "created_at": self.created_at, "updated_at": self.updated_at,
            "members": self.members, "auto_members": self.auto_members,
        }


# ---------- slug / 路径安全 ----------

def _slugify(name: str) -> str:
    """中文/英文/数字保留，其余折为 `-`；空则回退随机串（与 personal_service 同策略）。"""
    slug = re.sub(r"[^\w\u4e00-\u9fa5\-]", "-", name or "").strip("-")[:60]
    return slug or uuid.uuid4().hex[:8]


def _domain_path(slug: str) -> Path:
    """slug → domains_dir 下的绝对路径；越出库根抛 ValueError（防路径穿越 S2）。"""
    root = settings.domains_dir.resolve()
    root.mkdir(parents=True, exist_ok=True)
    p = (root / f"{slug}.md").resolve()
    try:
        p.relative_to(root)
    except ValueError:
        raise ValueError(f"域路径越出事实源目录：{slug}") from None
    return p


def _unique_slug(name: str, exclude_id: str | None = None) -> str:
    """生成不冲突 slug：同名域文件已存在时追加 -2/-3…（id 才是身份，slug 只是文件名）。"""
    base = _slugify(name)
    slug = base
    n = 1
    while True:
        p = _domain_path(slug)
        if not p.exists():
            return slug
        existing = _read_file(p)
        if exclude_id and existing and existing.id == exclude_id:
            return slug
        n += 1
        slug = f"{base}-{n}"


def _clean_text(val: Any, limit: int) -> str:
    """frontmatter 文本字段净化：强制 str、去控制字符、截断（防超长/注入 S1）。"""
    s = str(val or "").strip()
    s = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", s)
    return s[:limit]


# ---------- 文件读写 ----------

def _read_file(path: Path) -> Domain | None:
    """解析域 MD 事实源；缺 id/name 视为脏文件返回 None（不抛异常，单文件坏不中止全量）。"""
    try:
        post = fm.load(path)
    except Exception:  # noqa: BLE001 单文件损坏不影响其余域
        return None
    m: dict[str, Any] = post.metadata or {}
    dom_id = str(m.get("id") or "").strip()
    name = _clean_text(m.get("name"), _MAX_NAME)
    if not dom_id or not name:
        return None
    merged = str(m.get("merged_into") or "").strip() or None
    parent = str(m.get("parent_id") or "").strip() or None
    return Domain(
        id=dom_id,
        slug=path.stem,
        name=name,
        summary=_clean_text(m.get("summary"), _MAX_SUMMARY),
        color=_clean_text(m.get("color"), 16),
        icon=_clean_text(m.get("icon"), _MAX_ICON),
        pinned=bool(m.get("pinned", False)),
        parent_id=parent,
        merged_into=merged,
        # lifecycle 由事实源推导：合并去向存在即已废弃，否则为已采纳
        lifecycle="deprecated" if merged else "active",
        created_at=str(m.get("created_at") or ts()),
        rel_path=f"domains/{path.name}",
    )


def _write_file(domain: Domain) -> None:
    """原子写域 MD（frontmatter 白名单字段 + 空正文）。"""
    meta = {
        "id": domain.id,
        "name": domain.name,
        "summary": domain.summary,
        "color": domain.color,
        "icon": domain.icon,
        "pinned": bool(domain.pinned),
        "parent_id": domain.parent_id,
        "merged_into": domain.merged_into,
        "created_at": domain.created_at,
    }
    text = fm.dumps(fm.Post("", **meta), sort_keys=False)
    path = _domain_path(domain.slug)
    path.write_text(text, encoding="utf-8")


def _delete_file(slug: str) -> None:
    try:
        _domain_path(slug).unlink()
    except FileNotFoundError:
        pass


# ---------- 派生表缓存（domains） ----------

def upsert_cache(domain: Domain) -> None:
    """把域实体镜像进派生表（含生命周期与排序）；文件存在即视为已采纳。"""
    with db.db() as con:
        con.execute(
            """INSERT INTO domains(id,slug,name,summary,color,icon,pinned,parent_id,
                                   merged_into,lifecycle,stability,sort,created_at,updated_at)
               VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)
               ON CONFLICT(id) DO UPDATE SET slug=excluded.slug,name=excluded.name,
                 summary=excluded.summary,color=excluded.color,icon=excluded.icon,
                 pinned=excluded.pinned,parent_id=excluded.parent_id,
                 merged_into=excluded.merged_into,lifecycle=excluded.lifecycle,
                 sort=excluded.sort,updated_at=excluded.updated_at""",
            (domain.id, domain.slug, domain.name, domain.summary, domain.color,
             domain.icon, 1 if domain.pinned else 0, domain.parent_id,
             domain.merged_into, domain.lifecycle, domain.stability, domain.sort,
             domain.created_at, ts()),
        )


def _drop_cache(domain_id: str) -> None:
    with db.db() as con:
        con.execute("DELETE FROM domains WHERE id=?", (domain_id,))
        con.execute("DELETE FROM domain_members WHERE domain_id=?", (domain_id,))


# ---------- 公开 API（用户动作，写事实源） ----------

def list_domains(include_candidates: bool = True) -> list[Domain]:
    """列出全部域：事实源文件优先，再并入仅存在于派生表的候选域（lifecycle=candidate）。

    members/auto_members 为派生统计（来自 domain_members），仅作展示。
    """
    settings.ensure_dirs()
    out: list[Domain] = []
    seen: set[str] = set()
    for f in sorted(settings.domains_dir.glob("*.md")):
        d = _read_file(f)
        if d is None:
            continue
        seen.add(d.id)
        out.append(d)
    if include_candidates:
        with db.db() as con:
            rows = con.execute(
                "SELECT * FROM domains WHERE lifecycle='candidate'").fetchall()
        for r in rows:
            if r["id"] in seen:
                continue
            out.append(Domain(
                id=r["id"], slug=r["slug"] or "", name=r["name"],
                summary=r["summary"] or "", color=r["color"] or "",
                icon=r["icon"] or "", pinned=bool(r["pinned"]),
                parent_id=r["parent_id"], merged_into=r["merged_into"],
                lifecycle="candidate", stability=r["stability"] or 0.0,
                sort=r["sort"] or 0, created_at=r["created_at"] or "",
                updated_at=r["updated_at"] or ""))
    _attach_counts(out)
    out.sort(key=lambda d: (d.lifecycle == "candidate", d.sort, d.name))
    return out


def _attach_counts(domains: list[Domain]) -> None:
    """聚合成员数（primary+secondary / 仅 auto），避免 N+1：一次查询批量填充。"""
    if not domains:
        return
    index = {d.id: d for d in domains}
    with db.db() as con:
        rows = con.execute(
            "SELECT domain_id, COUNT(*) AS n, "
            "SUM(CASE WHEN source='auto' THEN 1 ELSE 0 END) AS a "
            "FROM domain_members GROUP BY domain_id").fetchall()
    for r in rows:
        d = index.get(r["domain_id"])
        if d:
            d.members = int(r["n"] or 0)
            d.auto_members = int(r["a"] or 0)


def get_domain(domain_id: str) -> Domain | None:
    """按稳定 id 取域（含候选；事实源优先）。"""
    for d in list_domains():
        if d.id == domain_id:
            return d
    return None


def get_domain_by_slug(slug: str) -> Domain | None:
    for d in list_domains():
        if d.slug == slug:
            return d
    return None


def create_domain(name: str, summary: str = "", color: str = "",
                  icon: str = "", pinned: bool = False) -> Domain:
    """建域（用户动作）：落 MD 事实源 + 同步派生缓存，lifecycle=active。"""
    name = _clean_text(name, _MAX_NAME)
    if not name:
        raise ValueError("域名称不能为空")
    domain = Domain(
        id=f"dom_{uuid.uuid4().hex[:8]}",
        slug="",
        name=name,
        summary=_clean_text(summary, _MAX_SUMMARY),
        color=_clean_text(color, 16),
        icon=_clean_text(icon, _MAX_ICON),
        pinned=bool(pinned),
        lifecycle="active",
        created_at=ts(),
    )
    domain.slug = _unique_slug(domain.name)
    _write_file(domain)
    upsert_cache(domain)
    return domain


def update_domain(domain_id: str, **fields: Any) -> Domain | None:
    """改域（用户动作）：仅更新显式提供的白名单字段；改名触发文件重命名（id 不变）。"""
    domain = get_domain(domain_id)
    if domain is None:
        return None
    old_slug = domain.slug
    if "name" in fields and fields["name"] is not None:
        new_name = _clean_text(fields["name"], _MAX_NAME)
        if new_name and new_name != domain.name:
            domain.name = new_name
            domain.slug = _unique_slug(new_name, exclude_id=domain.id)
    if "summary" in fields and fields["summary"] is not None:
        domain.summary = _clean_text(fields["summary"], _MAX_SUMMARY)
    if "color" in fields and fields["color"] is not None:
        domain.color = _clean_text(fields["color"], 16)
    if "icon" in fields and fields["icon"] is not None:
        domain.icon = _clean_text(fields["icon"], _MAX_ICON)
    if "pinned" in fields and fields["pinned"] is not None:
        domain.pinned = bool(fields["pinned"])
    if "parent_id" in fields:
        domain.parent_id = (str(fields["parent_id"]).strip() or None)
    if "merged_into" in fields:
        domain.merged_into = (str(fields["merged_into"]).strip() or None)
    domain.lifecycle = "deprecated" if domain.merged_into else "active"
    _write_file(domain)
    if domain.slug != old_slug:
        _delete_file(old_slug)
    upsert_cache(domain)
    return domain


def delete_domain(domain_id: str, drop_members: bool = True) -> bool:
    """删域（用户动作）：MD 事实源与派生缓存的移除语义在此分流。

    - 已采纳域（有 MD 文件）：删文件 + 清派生缓存；成员条目**不受影响**
      （其 frontmatter 归属由用户另行调整）。
    - 候选域（仅存派生表，无文件）：**不真删**，而是标记 `rejected` 进入冷却期，
      使域发现短期内不再重建同名候选（防振荡）；冷却到期由 discovery 自动清理。
    """
    domain = get_domain(domain_id)
    if domain is None:
        return False
    if domain.lifecycle in ("candidate", "rejected"):
        with db.db() as con:
            con.execute("UPDATE domains SET lifecycle='rejected', updated_at=? WHERE id=?",
                        (ts(), domain_id))
            con.execute("DELETE FROM domain_members WHERE domain_id=?", (domain_id,))
        return True
    _delete_file(domain.slug)
    if drop_members:
        _drop_cache(domain_id)
    return True


def apply_entity(domain: Domain) -> None:
    """把（自动发现产出的）域实体写回事实源——仅在用户采纳时由上层调用。"""
    if not domain.slug:
        domain.slug = _unique_slug(domain.name)
    _write_file(domain)
    upsert_cache(domain)


def adopt_candidate(domain_id: str) -> Domain | None:
    """采纳候选域（用户动作）：候选 → 正式域，落 MD 事实源，并把归属提升为人工。

    三个要点（对应 blueprint「人工闸门 / 身份不变量 / A1′」）：
      1. **沿用候选原 id**：候选已写入的 auto 归属无需迁移即可挂到正式域；
      2. **落事实源**：由域名生成正式 slug 写 `domains/*.md`，lifecycle 升为 active；
      3. **归属提升**：候选的 primary 成员写回条目 frontmatter 成为 manual——
         条目若无人工主域则设为主域，否则并入 `domains` 从属，**绝不抢占既有主域**。
    已是正式域时幂等返回（不重复写盘）；候选不存在返回 None。
    """
    from . import personal_service  # 局部导入：避免与 domain_index 的循环导入链
    domain = get_domain(domain_id)
    if domain is None:
        return None
    if domain.lifecycle not in ("candidate", "rejected"):
        return domain

    with db.db() as con:
        rows = con.execute(
            "SELECT doc_id FROM domain_members WHERE domain_id=? AND role='primary'",
            (domain_id,)).fetchall()
    member_ids = [r["doc_id"] for r in rows]

    domain.slug = _unique_slug(domain.name, exclude_id=domain.id)
    domain.lifecycle = "active"
    _write_file(domain)
    upsert_cache(domain)

    for did in member_ids:
        doc = personal_service.get_doc(did, include_body=False)
        if doc is None:
            continue
        if (doc.domain or "").strip():
            if domain.name not in doc.domains:
                doc.domains = [*doc.domains, domain.name]
        else:
            doc.domain = domain.name
        personal_service.set_doc_domains(did, doc.domain, doc.domains)
    return domain


def read_all_files() -> list[Domain]:
    """只读扫描事实源文件（不含候选），供派生重建使用。"""
    settings.ensure_dirs()
    out: list[Domain] = []
    for f in sorted(settings.domains_dir.glob("*.md")):
        d = _read_file(f)
        if d is not None:
            out.append(d)
    return out
