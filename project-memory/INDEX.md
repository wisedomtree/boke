# 项目记忆索引

> 依据 AGENTS.md「项目记忆协议 v1.0」。常规任务只读本摘要；结构级任务按需读对应文档章节。
> 记忆库位置：`project-memory/`（区别于 `docs/process/` 过程文档、`docs/design/` 设计文档）。

| 文档 | 类型 | 核心摘要 | 状态 |
| :--- | :--- | :--- | :--- |
| 01-功能设计.md | 功能 | 本地优先个人知识博客：前台公开博客（Hero 初始页/博客首页/三栏 widget）+ 后台知识库（记录/收集/LLM Wiki/设置）；MD 文件为事实源，SQLite(boke.db) 为可重建派生索引；检索走混合检索 + RAG + LangGraph Agent；**§5 五大核心子系统设计**（知识库可替换 RAG 管线/widget 组件系统/Agent 三层/评测闭环/博客个性化）+ §6 模块化与标准化规范 | 草稿 |
| 02-代码结构.md | 结构 | 前后端分离：web/（Vue3+Pinia+Vite，106 文件/939KB）+ server/（FastAPI+SQLite，81 文件/336KB）+ electron/ 壳；前端按 api/blog/components/composables/kb/router/stores/styles/theme/utils/views 分层；后端按 ai/cli/db/knowledge/models/routers 分层；knowledge/ 含 protocols.py 可替换契约 + evaluator 评测模块 | 草稿 |
| 03-决策记录.md | 决策 | 已记录 22 条关键决策：事实源=MD 文件、单桌面+就地切换、注册表 widget、三桶偏好、音画联动、混合检索+RRF、两阶段 LLM Wiki、LangGraph 门面、编辑器 Milkdown、音乐库外链音源适配、设计体系化、知识库可替换框架、UI 体系收敛、初始页底色独立通透 + 视图切换分区编排、玻璃模糊收窄、初始页透明度独立维度、ADR-18 全站玻璃去 blur；ADR-19 Hero 退场分段编排 + 首页↔展示同时过渡；ADR-20 退场提速三段式 + 银河疏密分层；ADR-21 视图切换 enter/leave 时长对齐 900ms（根治「切断+闪烁」）+ 首页↔展示纯位移（去 opacity）+ Hero 退场去白屏（银河可见至整层淡出、粒子不消隐）与文字/播放器去渐隐；**最新 ADR-22：视图切换改「两段式严格顺序」（退出段 .4s + 进入段 .9s，入场 transition 延迟 .4s；左栏/展示左区统一「左入左出」，中区淡出→淡入）+ 彻底移除 .bh-band 光斑图层 + 顶栏层级修复（heroOn 复位延后至 Hero 卸载）+ 地球→银河变形 1.1s 与银河旋转 ~8s/圈 + 退场总时长 1.6s** | 草稿 |

## 关键入口速查

- 前端入口：[web/src/main.ts](file:///g:/.A-progect-File/traecode/project/boke0.1/web/src/main.ts)、[web/index.html](file:///g:/.A-progect-File/traecode/project/boke0.1/web/index.html)（仅 12 行 Vite 入口）
- 后端入口：[server/app/main.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/main.py)
- 全局配置：[server/app/config.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/config.py)（`BOKE_DATA_ROOT` 覆盖数据根）
- 前端依赖：[web/package.json](file:///g:/.A-progect-File/traecode/project/boke0.1/web/package.json)
- 架构总览：[project-architecture-snapshot_v1.0.md](file:///g:/.A-progect-File/traecode/project/boke0.1/project-architecture-snapshot_v1.0.md)（根目录，2026-09-09 生成）
- 设计参考模板：[cankao.md](file:///g:/.A-progect-File/traecode/project/boke0.1/cankao.md)
- 动效与间距规范：[motion-design.md](file:///g:/.A-progect-File/traecode/project/boke0.1/docs/design/4-frontend/motion-design.md)（v1.2：两大曲线 + 三档时长 + 页级过渡清单 + 间距 token 表 + 主区间距 `--mgap` 0.4~1.9 + 视图切换分区编排）

## 未纳入记忆（不编造）

- BOKE_DATA_ROOT 真实数据根（生产/沙箱切换细节）— 见 docs/process/work-log
- 编辑器迁移（Milkdown）尚未实施 — 见 docs/design/4-frontend/editor-milkdown-migration_v0.9.md
