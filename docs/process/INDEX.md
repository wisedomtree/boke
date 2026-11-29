# 过程文档索引（INDEX）

维护：正式/迭代模式过程文档索引 + 活跃豁免清单。
更新：新增文档时追加；豁免变动时同步。
整理记录：2026-11-27 删除明确过期/重复文档；已落地设计稿移入 `docs/archive/`，历史过程记录移入 `docs/process/archive/`。

## 现行文档

| 日期 | 类型 | 文档 | 状态 |
|------|------|------|------|
| 2026-11-27 | 系统架构 | `../design/2-architecture/system-architecture_v2.0.md` | **V2.0 现行（唯一权威）**：分层架构 / 模块职责边界 / 五类数据流 / 开发与生产部署 / 技术栈实测清单 / 选型评估 / 前端工具链升级计划 |
| 2026-11-24 | 架构设计 | `../design/2-architecture/project-comprehension-framework_v1.0.md` | v1.0 现行（跨系统理解框架：知识库 / AI / 工作台 / 组件 / 个性化 + 设置）；2026-11-27 新增 §1.1 目录结构地图（按职责找文件夹、新文件归属、生成物清单） |
| 2026-11-23 | 需求基线 | `../../requirements-boke-v2.0.md` | V2.3 现行：V2.0 以实现为基线重写；V2.1 补全 Agent 运维 §A6.5–A6.10；V2.2 同步实现状态；V2.3 差距收口（掩码/回收站/错误码/rerank/边界文档），基线 281/84 |
| 2026-11-23 | 验收清单 | `acceptance-checklist_v1.0.md` | v1.9：A–E 五组逐项判定 + F 整改清单；差距收口后 A 9/0、B 8/1（B-3 阶段 B 条件未触发）、C 10/0、D 6/1、E 12/0（基线 283 / 84） |
| 2026-11-23 | 阶段任务卡 | `stage-20261123-p0-launch-plan.md` | v1.0：P0 上线可用开发计划（单机 SQLite + 单 worker） |
| 2026-11-23 | 阶段验收 | `stage-20261123-p0-acceptance.md` | P0 验收记录：README/.env.example、缓存分级、health、索引、nginx/systemd/备份 |
| 2026-11-23 | 阶段任务卡 | `stage-20261123-p1-plan.md` | v1.0：P1 计划与实施记录（工作台、外部获取、目录级导出、首屏分包） |
| 2026-11-23 | 阶段任务卡 | `stage-20261123-p2-plan.md` | v1.2：P2 开发计划；**P2-1 ～ P2-7 全部实施**（P2-4 随 P0、P2-7 仅阶段 A）；基线见 §3 |
| 2026-11-27 | 阶段任务卡 | `stage-20261127-gap-plan.md` | v1.0：差距收口计划；A-8 / B-4 / B-9 / C-4 / C-7 / C-8 / C-10 / D-1 / D-4 / D-7 已实施（Docker 本机未实测） |
| 2026-11-24 | 阶段任务卡 | `stage-20261124-workbench-plan.md` | **v2.3 现行**：M0–M8 全部完成（M6 趋势/网页/简报于 2026-11-27 补齐；M8 Agent 观测面板 + 架构视图 + P1/P2 采集于 2026-11-30 补齐；当前基线 pytest 283 / vitest 84） |
| 2026-08-31 | AI Agent 设计 | `../design/5-backend/ai-agent-design_v1.0.md` | V1.3 现行；§12 Agent 运维 M1–M5 已实施 |
| 2026-11-27 | Agent 系统架构 | `../design/5-backend/agent-system-architecture_v2.0.md` | **V2.2 现行**：七层 + 全生命周期、模块职责、接口/SSE/工具/技能契约、异常/性能/扩展、P0–P3；P0 已实施；P1 最小闭环已实施（ContextAssembler / 只读工具单飞复用 / 评测门禁），Planner 与检查点暂缓 |
| 2026-08-29 | 页面设计 | `../design/1-product/pages-design-v1.0.md` | V1.3 已定稿 |
| 2026-10-09 | 架构设计 | `../design/6-improvement/multi-user-and-polish-design_v0.3.md` | 批次 A/B 均已实施（2026-11-27 按代码复核） |
| 2026-11-19 | 前端设计 | `../design/4-frontend/knowledge-base-design_v1.1.md` | v1.1 现行（知识库定位 / 信息架构 / 三条流水线 / Agent 能力矩阵） |
| 2026-11-22 | 前端设计 | `../design/4-frontend/sidebar-widget-framework_v1.0.md` | v1.0 现行（侧栏组件框架与详情态） |
| 2026-11-24 | 前端设计 | `../design/4-frontend/workbench-platform_v0.1.md` | v0.3 现行（工作台平台化） |
| 2026-11-30 | 前端设计 | `../design/4-frontend/agent-observability-panel_v1.0.md` | v1.0 现行（Agent 观测面板：七层内容/呈现/数据契约；P0–P2 均已实施） |
| 2026-11-30 | 主题系统 | `../design/4-frontend/theme-system_v1.0.md` | v1.0 现行（五层模型 / 变量清单 / surface 层级 / 扩展与防回流；第104轮） |
| 2026-11-02 | 动效规范 | `../design/4-frontend/motion-design.md` | v2.0 现行（曲线、时长、动画清单、中区铁律） |
| 2026-11-02 | 页面结构 | `../design/4-frontend/page-structure-and-effects_v1.0.md` | v1.0 现行 |
| 2026-11-01 | 外观设计 | `../design/4-frontend/appearance-overhaul_v1.0.md` | v1.0 现行 |
| 2026-10-10 | 个性化 | `../design/4-frontend/personalization-system_v1.0.md` | v1.0 现行（外观令牌唯一入口） |
| 2026-09-04 | 展示页规范 | `../design/4-frontend/showcase-framework.md` | v1 现行（数据驱动展示页） |
| 2026-09-05 | 知识框架 | `../design/2-architecture/kb-framework-okf-git_v0.1.md` | v0.2 现行；M1/M2/M3/M5 已实施，M4 sqlite-vec 未落地 |
| 2026-11-20 | 知识演进 | `../design/2-architecture/knowledge-evolution-plan_v1.0.md` | v1.0 现行；P1 记忆 v1 已实施，P0 部分，P2–P4 未启动 |
| 2026-11-23 | 知识信息架构 | `../design/2-architecture/knowledge-base-ia-design_v0.2.md` | v0.2 现行（信息架构细节） |
| 2026-10-12 | 知识蓝图 | `../design/2-architecture/knowledge-system-blueprint_v1.0.md` | v1.0 现行（六层知识系统蓝图） |
| 2026-11-01 | 后端设计 | `../design/5-backend/music-account-binding_v0.1.md` | v0.1 现行（音乐账号绑定） |
| 2026-11-27 | 部署与性能 | `../design/2-architecture/deployment-and-performance-roadmap_v1.0.md` | 历史路线图（部分已实施；部署拓扑以 `system-architecture_v2.0.md` §5 为准） |
| 2026-10-09 | 项目导览 | `../guide/boke-project-guide.html` | 可视化导览（随代码演进，引用前先核对） |
| 2026-08-28 | 流水日志 | `work-log.md` | 进行中 |

## 归档（不再维护，仅追溯）

| 文档 | 原因 |
|------|------|
| `../archive/requirements-knowledge-plugin-v1.md` | 被 `requirements-boke-v2.0.md` 取代 |
| `../archive/design/knowledge-dual-track-pipeline_v0.1.md` | v0.3 已实施 |
| `../archive/design/music-visual-effects-design_v0.5.md` | ADR-36 ~ ADR-45 已实施 |
| `../archive/design/agent-engineering-architecture_v1.0.md` | 被 `agent-system-architecture_v2.0.md` 取代 |
| `archive/req-alignment-2026-08-28-kb-blog.md` | 早期需求对齐，被 V2.0 需求基线取代 |
| `archive/change-*.md`（6 份） | 一次性变更记录 |
| `archive/review-*.md`（2 份） | 历史评审报告 |
| `archive/stage-20261012-*.md`（2 份） | 历史阶段实施报告 |

## 设计文档结构

`docs/design/`
- `1-product/` — 需求/页面设计
- `2-architecture/` — 系统架构、知识系统、部署与性能
- `4-frontend/` — 前端交互、动效、外观、工作台、组件
- `5-backend/` — 后端与 Agent 设计
- `6-improvement/` — 多用户与体验改进

`docs/guide/` — 项目可视化导览
`docs/archive/` — 已落地/被取代的设计稿（不再维护）
`docs/process/archive/` — 历史过程记录（不再维护）

## 活跃豁免清单

| 内容 | 原因 | 影响范围 | 有效期 |
|------|------|----------|--------|
| （暂无） | | | |
