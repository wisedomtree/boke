# 阶段任务卡：精选入库模型 + 首页跳转（2026-09-04）

## 阶段目标
按探讨稿 v0.3 落地「人工精选入库模型」（两阶段编译 + 用户确认触发 + 表格直切 + FTS 兜底），
并完成博客首页项目跳转与数据源统一（现状文档 §9.4）。

## 批次划分

| 批次 | 内容 | 产出物 |
|------|------|--------|
| B1 后端核心 | DB 迁移、table_util、llmwiki_service 两阶段、LLM schema 编译、路由端点 | `table_util.py` 新建；`llmwiki_service.py`/`database.py`/`routers/llmwiki.py` 改造 |
| B2 检索 | search_service 双类召回 + RRF + FTS 兜底 + source_file | `search_service.py` 改造 |
| B3 前端 LLMwiki | kind 徽标 / 待编译状态 / 确认编译按钮 / 入库选择 | `web/src/kb/*` 面板改造 |
| B4 首页跳转 | 数据源统一 + 点击跳转定位 | `BlogMain.vue`/`SettingsPanel.vue`/`stores/*` 改造 |
| B5 验证 | 测试 + 完备性检查 + 文档同步 | `test_*` 新增；探讨稿/现状文档/变更记录更新 |

## 关键决策（ADR）
- **词条 schema**（调研 structured output 后）：LLM 以 JSON Schema 约束生成词条
  `{title, summary, sections[{heading,content}], key_points[], tags[], links[{text,url}], source_note}`，
  DeepSeek 用 `response_format={"type":"json_object"}` + prompt 内嵌 schema；解析失败容错降级为纯文本编译。
- **kind 语义**：`compiled`（编译产物块）/ `raw_cut`（直切块，含待编译 md 直切与表格直切）；`llmwiki_docs.status` 新增 `pending_compile`/`superseded`。
- **编译触发**：摄入只做阶段1（零 token 转 md + 直切入库），`status=pending_compile`；用户确认后阶段2 编译，成功后同源 raw_cut 标记 superseded。
- **表格直切**：xlsx（openpyxl 可选）/ csv / md 表格 → 结构化块（表名/表头/行组，每批重复表头）。
- **首页跳转**：featured 改用后端 showcase 清单；点击 `blogView='showcase'` + store 定位项目；设置面板候选同源。

## 非功能校验
- 编译失败不得阻塞摄入（降级 raw_cut 可用）；
- 检索防重复：compiled 命中时同源 superseded 块剔除；
- 向后兼容：旧 `kind='llmwiki'` 数据迁移为 `compiled`。

## 完成检验标准
- `pytest tests` 全绿（含新增：表格抽取、两阶段状态机、RRF 去重、编译容错）；
- 前端类型检查通过（`vue-tsc`/`vite build`）；
- 探讨稿 v0.4 + 现状文档 §9.1/§9.4 同步实施结果。

---

## 阶段完成报告（2026-09-04）

### 交付物清单
- **后端核心**：`server/app/knowledge/llmwiki_service.py`（两阶段摄入 + 编译 + 词条渲染 + FTS 索引）、`table_util.py`（表格结构化抽取）、`database.py`（fts5_wiki_raw + 迁移）、`routers/llmwiki.py`（ingest track / compile / compile-docs / 删除同步）；
- **检索**：`search_service.py`（compiled 优先 + raw_cut 兜底 + RRF 融合 + FTS 原文兜底 + superseded 剔除）；
- **前端**：`KbLeft.vue`（kind 徽标 + 确认/批量编译按钮 + 导入 track 选择）、`BlogMain.vue`/`SettingsPanel.vue`（首页精选数据源统一 + 点击定位）；
- **测试**：`tests/test_dual_track.py` 11 用例（两阶段状态机、表格直切、编译容错、RRF 去重、FTS 兜底、删除同步、schema 归一、frontmatter 安全）；
- **文档**：`knowledge-dual-track-pipeline_v0.1.md` 新增 §4.1 词条 Schema（调研落地）。

### 关键决策增补（ADR）
- **schema 调研再落地**：LLM Wiki 生态共识（title/type/sources/related/created/updated/confidence 必含 + summary 入 frontmatter）→ 已含 type/aliases/confidence，本次补 `summary` 入 frontmatter；`related` 词条互链与 type 前缀命名列为 P2 未启用（避免破坏既有链接）；
- **frontmatter 安全化**：LLM 输出不可信 → `_yaml_scalar` 单行化+引号包裹、`_yaml_list` 过滤 YAML 敏感项、`_safe_filename` 剔除 Windows 非法字符（测试抓出标题含 `"`/换行导致写盘崩溃的真实缺陷并修复）。

### 非功能校验结果
- 编译失败/未配置 LLM → 降级 raw_cut 可用（不抛异常）：✅ 通过
- 检索防重复（superseded 剔除 + compiled 优先）：✅ 通过
- 向后兼容（旧 kind='llmwiki' → compiled 迁移）：✅ 迁移逻辑在 database.py
- **测试全绿**：`20 passed in 7.58s`（11 双轨 + 5 安全 + 4 基础）
- 前端构建：未在本次会话执行（`vue-tsc`/`vite build` 需运行 IDE/终端，见检验标准）

### 待确认 / 遗留
- 前端编译按钮交互（单条/批量/force 重编译）需真机联调确认；
- P1 建议（TraceId、向量索引一致性、并发限制）与 P2（related wikilink、超大表列级摘要）未在本阶段实施，见安全审计文档。
