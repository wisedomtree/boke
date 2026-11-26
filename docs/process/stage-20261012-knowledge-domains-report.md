# 知识系统「动态域」实施报告（P0–P5）

> 日期：2026-10-12 ｜ 类型：阶段实施报告 ｜ 模式：正式项目 / 迭代模式
> 计划依据：动态域 P0–P5 施工计划（任务卡已归档，实施结论以本文为准）
> 设计依据：[knowledge-system-blueprint_v1.0.md](file:///g:/.A-progect-File/traecode/project/boke0.1/docs/design/2-architecture/knowledge-system-blueprint_v1.0.md)
> 记忆沉淀：`project-memory/`（ADR-35 + 01/02/INDEX 已同步）

## 1. 一句话结论

知识库从「按来源粗分」升级为「**域为纲、关系为脉、动态涌现**」：域实体落事实源、自动机制只产候选、检索可按域/标签作用域、图谱可域折叠、词条可溯血缘。**P0–P5 全部实施完成**，`pytest tests -q` → **141 passed**，`vue-tsc --noEmit` → 通过。

## 2. 设计理念与不可违反约束

- **四条公理**：`A1` MD 是唯一事实源（SQLite 可重建）；`A1′` 域实体/归属/标签/链接是用户意图、落 frontmatter；`A2` 零 token 可观测；`A3` 渐进披露。
- **事实源边界铁律**：自动机制**永不直接写事实源**；`source=auto` 才是可重建派生，`manual` 重算不覆盖；域只写 frontmatter、不改 `rel_path`；**域 id 是不变量**。
- **实现路线**：渐进混合（A 起步零迁移，数据模型对齐 B，将来升 B 无需重构）。

## 3. 分阶段交付

| 阶段 | 交付 | 关键文件 |
| :-- | :--- | :--- |
| P0 数据层 | 域实体 MD 读写 + 派生表 + frontmatter 扩展 + 全量重建 + `/api/domains` | `knowledge/domain_service.py`、`knowledge/domain_index.py`、`db/database.py`、`routers/domains.py` |
| P1 组织层 | 左栏域切换器（全部/未归类/各域/＋建议新域） | `stores/kb.ts`、`api/domains.ts`、`kb/KbLeft.vue` |
| P2 关系层 | `[[标题]]` 按标题解析入库 + backlinks 关联面板 | `domain_index.py`、`kb/KbRight.vue` |
| P3 语义层 | 零依赖域发现 + 代际匹配沿袭 id + 采纳闸门 | `knowledge/domain_discovery.py`、`protocols.py` |
| P4 评估与检索 | 六维质量 + 域/标签作用域过滤 + `hit_via` + 图谱扩散 | `evaluator/quality.py`、`search_service.py`、`Ui/EvalDashboard.vue` |
| P5 血缘与图谱 | 域折叠图谱（上限 240 按度裁剪）+ 血缘派生 + 时间线 | `graph_service.py`、`llmwiki_service.py`、`kb/KnowledgeMap.vue`、`kb/KbMid.vue` |

## 4. 架构与文件结构

- **分层不变**：事实源（MD）→ `knowledge/` 服务层 → `routers/` REST → 前端 `api/` + `kb/` 视图。
- **新增服务模块职责单一**：`domain_service`（域实体读写）、`domain_index`（域派生索引**唯一**重建入口）、`domain_discovery`（发现，软依赖降级）；写回仍收敛到既有 `wiki_ops`/`ledger`，**不复制逻辑**。
- **前端组织**：域切换器（KbLeft）、三子视图（KbMid：阅读/知识地图/时间线）、关联面板（KbRight）、图谱按需**懒加载**（`defineAsyncComponent`）。
- **数据目录新增** `domains/`（一域一 MD 事实源），派生索引仍全在 `boke.db`。

## 5. 代码规范落点

- 每个新增能力配自动化用例（P0–P5 累计新增 30+ 用例），改动后回归全量。
- 只做必要改动、不做无关重构；复用既有 `okf_io`/`manifest`/`protocols` 机制，仅 +2 Protocol。
- 关键逻辑均有「为什么」注释（如代际匹配阈值、六维事后诊断防振荡、`_cap` 按度裁剪）。

## 6. 检查与迭代（本次暴露并修复的真实缺陷）

1. **`evaluator` 同名函数遮蔽子模块**：`__init__.py` re-export 与子模块同名的函数 → `from . import quality` 取到函数。改为**只导出子模块**。
2. **`GraphEdge.weight` 类型缺陷**：域间边为 0~1 相似度浮点，原 `int` 触发响应校验失败。改 `float`（条目级整数权重兼容）。
3. **P3 三处设计缺陷**：auto 覆盖 manual、候选域 slug 冲突、代际匹配误降级正式域。

## 7. 验证证据

- 后端：`server/.venv/Scripts/python.exe -m pytest tests -q` → **141 passed**。
- 前端：`npx vue-tsc --noEmit` → 无错误。
- 关键回归：`test_domains_p0`（删库→重建域与人工归属完好）、`test_domain_discovery_p3`（id 稳定 + 采纳闸门）、`test_quality_p4`/`test_search_scope_p4`（六维 + 域/标签过滤 + 扩散/门禁）、`test_graph_domain_p5`/`test_lineage_p5`（域折叠 + 血缘 + 鉴权）。

## 8. 后续演进（非本期范围）

- 真 embedding 增强域发现（替换哈希向量）+ 域**合并/分裂**操作 + LLM 命名增强。
- 六维质量接入分桶评估与回归基线；域内聚/分离指标进入发现内环（需冷却期防振荡）。
- `sqlite_vec` 向量后端落地（万级知识量）。
