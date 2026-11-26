"""Prompt 注册表（v2.0 P0）：模板 / 版本 / 变量渲染的唯一声明处。

为什么需要：此前系统提示散落在 skills.py，改提示即改代码且无法回溯版本。
本模块只做「注册 + 取用 + 渲染」，不调用模型、不做业务判断。

约定：
- id 采用 `<域>.<名称>`，如 `skill.general_qa`、`agent.base_rules`；
- 版本默认 `v1`；同一 id 可注册多版本，取用默认最新版本；
- 模板变量用 `{name}` 形式，渲染失败直接抛错（提示写错了就该暴露）。
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class PromptTemplate:
    id: str
    version: str
    template: str
    desc: str = ""


@dataclass
class PromptRegistry:
    _items: dict[str, dict[str, PromptTemplate]] = field(default_factory=dict)

    def register(self, prompt_id: str, template: str, *, version: str = "v1",
                 desc: str = "") -> PromptTemplate:
        item = PromptTemplate(id=prompt_id, version=version, template=template, desc=desc)
        self._items.setdefault(prompt_id, {})[version] = item
        return item

    def get(self, prompt_id: str, version: str | None = None) -> PromptTemplate | None:
        versions = self._items.get(prompt_id)
        if not versions:
            return None
        if version:
            return versions.get(version)
        # 未指定版本：取注册顺序最后一个（即最新注册版本）
        return next(reversed(versions.values())) if versions else None

    def render(self, prompt_id: str, *, version: str | None = None, **variables) -> str:
        item = self.get(prompt_id, version)
        if item is None:
            raise KeyError(f"未注册的 Prompt：{prompt_id}@{version or 'latest'}")
        return item.template.format(**variables)

    def list(self) -> list[dict]:
        out = []
        for pid, versions in self._items.items():
            for t in versions.values():
                out.append({"id": pid, "version": t.version, "desc": t.desc})
        return out


registry = PromptRegistry()
