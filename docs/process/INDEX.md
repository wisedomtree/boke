# 过程文档索引（INDEX）

维护：正式/迭代模式过程文档索引 + 活跃豁免清单。
更新：新增文档时追加；豁免变动时同步。

## 文档索引
| 日期 | 类型 | 文档 | 状态 |
|------|------|------|------|
| 2026-08-28 | 需求对齐 | `req-alignment-2026-08-28-kb-blog.md` | 已归档（被 `requirements-boke-v2.0.md` 取代，仅存追溯） |
| 2026-08-28 | 系统架构 | `../design/2-architecture/system-architecture_v1.0.md` | 已归档（被 `system-architecture_v2.0.md` 取代，仅存选型追溯；LanceDB/TipTap 未落地） |
| 2026-08-29 | 页面设计 | `../design/1-product/pages-design-v1.0.md` | V1.3 已定稿 |
| 2026-08-31 | AI Agent 设计 | `../design/5-backend/ai-agent-design_v1.0.md` | V1.3 现行（V1.1/V1.2 已实施；§12 新增 Agent 运维层：权限 / 异常 / 可信度 / 记忆 / 上下文压缩 / 活动日志 / 管理任务 / 设置页签，待实施） |
| 2026-09-01 | 变更记录 | `change-20260901-langchain-agent-and-audit-fixes.md` | 定稿 |
| 2026-09-02 | 知识库改进设计 | `../design/cankao-integration-layout_v1.2.md` | V1.2 全部落地 |
| 2026-09-02 | 变更记录 | `change-20260902-record-ai-panel-and-settings-nav.md` | 定稿 |
| 2026-09-02 | AI 内嵌规划 | `../design/ai-embed-ai-settings-plan_v2.0.md` | 批 A/B/C 全部落地 |
| 2026-09-03 | 现状梳理 | `../design/2-architecture/current-architecture_v1.0.md` | 历史快照（停止维护，2026-09-03 状态；现行见 `system-architecture_v2.0.md`） |
| 2026-09-03 | 变更记录 | `change-20260903-auth-gate-and-min-score.md` | 定稿 |
| 2026-09-04 | 变更记录 | `change-20260904-security-p0-fixes.md` | 定稿 |
| 2026-09-04 | 探讨稿 | `../design/2-architecture/knowledge-dual-track-pipeline_v0.1.md` | v0.3 已实施（B1-B5 完成，§4.1 schema 调研落地） |
| 2026-09-05 | 探讨稿 | `../design/2-architecture/kb-framework-okf-git_v0.1.md` | v0.2 重审版已定稿（OKF/Git 存储 + 可替换框架 + 可观测）；**M1（09-05）、M2/M3（09-06）、M5（09-06）已实施** |
| 2026-09-06 | 评审报告 | `review-20260906-kb-framework-m1-m5.md` | M1–M5 全量验收；2 项中风险改进 + 若干 P2 |
| 2026-09-06 | 评审报告 | `review-20260906-project-full.md` | 全项目评审（安全/架构/交互/文件结构/测试覆盖）；后端覆盖 64%，graph 重建鉴权已修复 |
| 2026-09-12 | 部署与性能 | `../design/deployment-and-performance-roadmap_v1.0.md` | 历史路线图（部分已实施：缓存分级、`set_many()`、health 扩展、nginx/systemd/备份；部署拓扑以 `system-architecture_v2.0.md` §5 为准） |
| 2026-11-23 | 前端设计 | `../design/4-frontend/workbench-platform_v0.1.md` | v0.3 现行（工作台平台化：应用趋势/网页 + 预置对话/记录；记录=便签编辑面、保存即进「未发布」；对话=一套能力两处挂载（知识库右栏/工作台槽位）；检索并入对话，三引擎与 Agent 能力模型） |
| 2026-09-09 | 前端设计 | `../design/4-frontend/editor-milkdown-migration_v0.9.md` | v0.9 草稿待确认（编辑器 Vditor→Milkdown） |
| 2026-10-09 | 架构设计 | `../design/6-improvement/multi-user-and-polish-design_v0.3.md` | 批次 A 已实施（ADR-24）；批次 B（多用户评论/点赞/看板）v0.3 设计定稿待评审 |
| 2026-10-12 | 阶段实施报告 | `stage-20261012-knowledge-domains-report.md` | 动态域 P0–P5 实施报告；pytest 141 passed / vue-tsc 通过 |
| 2026-11-23 | 需求基线 | `../../requirements-boke-v2.0.md` | V2.1 现行：V2.0 以实现为基线重写；V2.1 补全 Agent 运维要求 §A6.5–A6.10（权限 / 异常 / 可信度 / 记忆 / 上下文压缩 / 活动日志 / 管理任务 / 设置可见性） |
| 2026-11-23 | 验收清单 | `acceptance-checklist_v1.0.md` | v1.1：A 功能闭环 / B 知识库与 AI / C 工程质量 / D 部署可展示 / **E Agent 运维**（12 项）五组逐项判定 + F 整改清单（基线 pytest 207 / vitest 53） |
| 2026-11-23 | 阶段任务卡 | `stage-20261123-p0-launch-plan.md` | v1.0：P0 上线可用开发计划（单机 SQLite + 单 worker / 只做 P0 / 只增量改表 / author·reader 两角色）；含建表与索引、数据备份、文件落位、W0–M5 任务拆解、性能·安全·稳定专项、验收命令、3 项待确认 |
| 2026-11-23 | 阶段验收 | `stage-20261123-p0-acceptance.md` | P0 验收记录：README/.env.example、缓存分级、health 字段、索引、settings 单次落盘、nginx/systemd/备份脚本；pytest 215 passed；Linux 生产项标注目标机命令 |
| 2026-11-23 | 阶段任务卡 | `stage-20261123-p1-plan.md` | v1.0：P1 计划与实施记录——工作台（A13）、外部获取与信任边界、目录级导出（A11）、首屏分包；含决策、验证数据（227 passed / 53 passed）与不做项 |
| 2026-11-23 | 阶段任务卡 | `stage-20261123-p2-plan.md` | v1.0：P2 开发计划——性能基线与慢日志、列表 SQL 下推、检索热路径、全入口防注入、并发治理、工作台例行简报、条件性向量加速；含 8 条自审发现与 4 项已确认取舍（ADR-71） |
| 2026-11-24 | 架构设计 | `../design/2-architecture/project-comprehension-framework_v1.0.md` | v1.0 现行（跨系统理解框架：知识库 / AI / 工作台 / 组件 / 个性化 + 设置；含数据主干、可替换点、依赖方向、需求落位速查） |
| 2026-11-24 | 阶段任务卡 | `stage-20261124-workbench-plan.md` | **v2.1 现行**：M0 布局收口 ✅；M1 记录便签 ✅；M2 Agent 运维内核 ✅（活动日志表 / 权限矩阵 / 异常与预算 / 可信度 / 记忆接入）；M3 设置「Agent 运维」页签 ✅；M4 对话共享内核 + 两处挂载 ✅（含压缩与可信度展示）；M5 管理任务 ✅；M6 趋势/网页暂缓；M7 回归 ✅（pytest 239 / vitest 84 / vue-tsc / build；浏览器实机走查通过） |
| 2026-11-27 | 系统架构 | `../design/2-architecture/system-architecture_v2.0.md` | **V2.0 现行（唯一权威）**：实现对齐的分层架构 / 模块职责边界 / 五类数据流 / 开发与生产部署 / 技术栈实测版本清单 / 选型评估 / 前端工具链升级计划；取代 v1.0 选型稿与现状快照 |
| 2026-08-28 | 流水日志 | `work-log.md` | 进行中 |

## 设计文档结构
`docs/design/`
- `1-product/` — 需求/原型/设计说明（需求基线见根 `requirements-boke-v2.0.md`；`requirements-knowledge-plugin-v1.md` 已归档）
- `2-architecture/` — 系统架构与技术栈

## 活跃豁免清单
| 内容 | 原因 | 影响范围 | 有效期 |
|------|------|----------|--------|
| （暂无） | | | |