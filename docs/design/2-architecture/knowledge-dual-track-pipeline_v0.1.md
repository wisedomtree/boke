# 知识摄入精选模型设计（探讨稿 v0.3 · 定稿）

> 版本：v0.3 定稿 · 状态：**已定稿，待实施**
> v0.1 的"raw+wiki 双轨都进库"经用户探讨后演化为 **人工精选入库模型**：库内只保留「编译产物 + 直切块」两类，可编译原文不进向量库、仅保留文件并建轻量全文索引（FTS）作兜底。
> 用户已确认全部方向：① 原文 FTS 全文兜底 ② 编译失败自动降级直切 ③ 编译/直切按类型自动判定+可覆盖 ④ 检索兜底仅链接（不附原文片段）⑤ **两阶段编译：先零 token 转 Markdown，再 LLM 编译** ⑥ **编译由用户确认触发**（省 token，数据量不大）⑦ 表格支持常见格式（xlsx/csv/md 表格）。
> 本文是 `docs/boke-current-state-and-engineering-audit_v1.1.html` §9.1 的详细设计载体。

***

## 1. 目标与原则（用户确认版）

| #   | 原则                                                          | 用户原话 / 确认               |
| --- | ----------------------------------------------------------- | ----------------------- |
| G1  | **人工隔离**：哪些内容进知识库由用户选择                                      | "由我自己选择"                |
| G2  | **双路处理**：文字类 → 转 Markdown → 编译；不方便编译（表格等）→ 直接切分             | "文档文字类变 md 后编译…表格等直接切分" |
| G3  | **库内只两类**：编译产物 + 直切块；可编译原文不进向量库                             | "进入数据库的只有编译后的和不方便编译的"   |
| G4  | **编译产物链接兜底**：命中编译内容可回原文验证                                   | "编译的文件提供链接来兜底"          |
| G5  | 原文加 **FTS 全文兜底**（编译摘要未覆盖的细节仍可全文搜到）                          | ✅ 已确认                   |
| G6  | 编译失败/质量差 → **自动降级直切**（内容永远可用）                               | ✅ 已确认                   |
| G7  | 编译 vs 直切 → **按类型自动判定 + 用户可覆盖**                              | ✅ 已确认                   |
| G8  | 检索兜底呈现 → **仅链接**（引用编译产物 + 打开原文链接，不附原文片段）                    | ✅ 已确认                   |
| G9  | **两阶段编译**：先无 token 转 Markdown（docx/pdf→md 或原文即 md），再 LLM 编译 | ✅ 已确认（2026-09-04）       |
| G10 | **编译由用户确认触发**（摄入只转 md 入库，编译手动/批量确认，避免摄入即烧 token）            | ✅ 已确认（2026-09-04）       |
| G11 | 表格支持**常见格式**：xlsx / csv / md 表格                             | ✅ 已确认（2026-09-04）       |

***

## 2. 模型总览

```
                    ┌───────────────── 隔离：用户选择入库内容 ─────────────────┐
                    │  （在「收集/上传」处勾选，或对已收集文件批量入库）        │
                    └────────────────────────┬────────────────────────────────┘
                                             │ 自动判定类型（可覆盖）
                          ┌──────────────────┴──────────────────┐
                    文字类（md/docx/txt/pdf文本）          不方便编译（xlsx/csv/代码/扫描件…）
                          │                                    │
                  ┌───────┴────────┐                     ┌─────┴─────┐
                  │ 转 Markdown     │                     │ 结构化切分 │ ← 表格见 §5 专项方案
                  │ → LLM 编译整理  │                     │ (表格块/块)│
                  └───────┬────────┘                     └─────┬─────┘
                          │                                    │
                  编译失败 → 自动降级直切 ──────────► ──────────┤
                          │                                    │
                          ▼                                    ▼
               ┌────────────────────────────────────────────────────┐
               │   向量库（仅两类 chunk）                            │
               │   kind=compiled（编译产物） │ kind=raw_cut（直切块） │
               └────────────────────────────────────────────────────┘
                          │
              ┌───────────┴───────────┐
              │ 原文文件（保留，含 FTS 全文索引）│ ← 兜底链接目标
              └────────────────────────┘

检索：向量命中 compiled/raw_cut → 引用 → 附带「打开原文」链接；
      compiled 未覆盖的细节 → FTS 全文兜底召回原文片段。
```

***

## 3. 数据模型（v0.2）

### 3.1 `chunks` 表 `kind` 语义（对比 v0.1）

| kind           | v0.1（已废弃） | v0.2（现行）         | 说明               |
| -------------- | --------- | ---------------- | ---------------- |
| `llmwiki_raw`  | 未编译原文块    | —（废弃）            | 可编译原文不再进向量库      |
| `llmwiki_wiki` | 编译词条块     | → `compiled`     | 编译产物块，主检索对象      |
| `raw_cut`      | —（新增）     | 直切块（表格/结构化/降级内容） | 不方便编译的内容，或编译失败降级 |
| `personal`     | 个人层（规划）   | 个人层（规划，独立迭代）     | 与精选模型解耦          |

> 迁移：现有 `kind='llmwiki'` 数据 → 一次性更新为 `compiled`（视为已编译产物）；原 raw 全文块如需保留可整体降级为 `raw_cut`（用户可选，默认删除以瘦身）。

### 3.2 chunk `meta` 扩展

```json
{
  "kind": "compiled",
  "source_doc_id": "<raw_doc_id>",
  "source_file": "llmwiki/raw/xxx.md",      // 兜底链接目标（打开原文）
  "compiled": 1,
  "title": "...",
  "seq": 0
}
```

- `compiled` 块的 `source_file` 即"打开原文"链接指向（G4/G8）；

- `raw_cut` 块同样带 `source_file` 与 `source_doc_id`；

- `llmwiki_docs` 表增加 `status`（`pending_compile` 待用户确认 / `compiled` 已编译 / `failed` 编译失败 / `superseded` 已被编译产物取代）与 `compiled_hash`（编译产物指纹，增量重建用）。

### 3.3 原文 FTS（G5）

原文（含可编译的 md 与表格原始文件）统一进 `documents` 表的 FTS5 索引（现状已有），**不进向量库**。检索时作为 compiled/raw\_cut 命中不足时的全文兜底召回；命中后同样返回 `source_file` 链接。

***

## 4. 编译轨（文字类，两阶段 + 用户确认触发）

```
阶段 1（零 token）：格式转换
  docx/pdf文本/txt → 提取文本 → 转 Markdown（docx 用 pandoc 或 python-docx；原文即 md 则跳过）
  → 写入 llmwiki/raw/<id>.md → 直接切分向量化入库（kind=raw_cut，立即可检索）
  → llmwiki_docs.status = pending_compile（等待用户确认）

阶段 2（消耗 token，用户确认后触发）：LLM 编译
  用户对 pending_compile 文档点击「确认编译」（可单个或批量）
  → LLM 编译：整理为结构化词条（分节/要点/结论），受 agent_allow_write 门控
  → 写 llmwiki/wiki/<id>.md（frontmatter: id / title / type / summary / aliases / confidence / source_doc_id / compiled_at）
  → chunker 切分 → embedder 向量化 → chunks(kind=compiled)
  → 同一文档的 raw_cut 块标记 superseded（编译成功后不再参与主召回，防重复）
失败/超时 → 自动降级：维持 raw_cut 可用，llmwiki_docs.status = failed（G6）
```

要点：

- **零 token 先行（G9）**：摄入只做格式转换 + 切分向量化，不调用 LLM，内容立即可用；

- **用户确认编译（G10）**：编译只在用户确认后发生，摄入流程不烧 token；数据量不大，手动/批量确认可控；

- **编译产物即知识库主体**（G3）：LLM 整理后内容更精炼、结构更清晰，直接进 LLM 上下文省 token；

- **降级不丢内容**（G6）：编译失败只损失"整理质量"，原文内容以 raw\_cut 形式照常可用；

- **防重复（G3 配套）**：编译成功后将同源 raw\_cut 标记 superseded，主召回只取 compiled，避免同一内容两份；

- 编译成本控制：`compile_schema` 约束摘要长度（现有 `summary_len=160`），`compiled_hash` 增量重建，避免重复编译。

### 4.1 词条 Schema（LLM Wiki 生态调研落地，2026-09）

**调研结论**：Karpathy LLM Wiki 系生态（llm-wiki-compiler / llm-wiki-bootstrap / Karpathy-LLM-Wiki-Stack 等）对词条页 frontmatter 有收敛共识——必含 `title / type / sources / related / created / updated / confidence`，`aliases` 用于多名称检索，`summary` 一语句要入 frontmatter，文件名按 `type-` 前缀 kebab-case 命名；structured output 工程最佳实践为「扁平 Schema + 至少一个必填字段 + description 引导 + 解析失败回退」。

**落地映射（两来源）**：

| 字段                                                                        | 生成方                   | 对应生态约定                                    |
| ------------------------------------------------------------------------- | --------------------- | ----------------------------------------- |
| `title` / `summary`（必填）                                                   | LLM                   | title + summary 一语句                       |
| `type`（concept/howto/reference/entity/summary）                            | LLM                   | type 分型（生态另有 comparison/overview，本项目暂不启用） |
| `aliases`（≤4 个）                                                           | LLM                   | 多名称检索增强                                   |
| `confidence`（high/medium/low）                                             | LLM                   | 质量信号，供词条详情展示分                             |
| `category` / `tags` / `sections` / `key_points` / `links` / `source_note` | LLM                   | 正文结构 + 溯源                                 |
| `id` / `kind` / `source_doc_id` / `compiled_at`                           | 系统代码填充（不进 LLM prompt） | 对应 sources / created / updated            |

**工程约束**：

- **结构化输出**：DeepSeek `json_object` + prompt 内 Schema 描述与示例，不硬套 OpenAI strict JSON Schema；解析失败三层容错（fence/截断提取 → 带错误回传重试一次 → 降级 raw\_cut 直切）；

- **代码层宽松校验**（`_sanitize_entry`）：非法 type/confidence 归一默认，字段做长度/数量截断，非法链接（非 http(s)）过滤，不依赖前端或 LLM 保证字段质量；

- **frontmatter 安全化**：标量单行化 + 双引号包裹（`_yaml_scalar`），数组过滤逗号/方括号/换行项（`_yaml_list`），文件名剔除 Windows 非法字符（`_safe_filename`），防 LLM 输出注入破坏 YAML 或写盘崩溃；

- **未落地（P2 候选）**：`related` 词条互链（wikilink）与 type 前缀命名——当前 `{title}-{id前6位}.md` 已保证唯一，避免改名破坏已有链接，列为后续增强。

## 5. 直切轨（表格等不方便编译内容）

### 5.1 业界方案调研（2026-09 检索）

| 方案                               | 做法                                                 | 适用           | 对本项目的适配度                              |
| -------------------------------- | -------------------------------------------------- | ------------ | ------------------------------------- |
| **A. 表头绑定行级切分**                  | 大表按 token 分批，**每批重复表头**；单元格过长截断、全文存 metadata       | 中小表通用        | ★★★ 简单、通用，官方建议"绝不让块失去表头"              |
| **B. 结构化表格对象**                   | 表抽象为 表名/表头/行数据/列数据/单位/来源页码/前后注释 的结构化块              | 需要定向检索       | ★★★ 保结构，适合入库单元                        |
| **C. TableRAG（Schema+值摘要双路检索）**  | 编码只索引 Schema（列名/类型/约束）+ 单元格值摘要；检索先定位列/单元格再喂 LLM 推理 | 百万级 token 大表 | ★ 精度最高但实现重，个人项目不优先                    |
| **D. 表格→自然语言/数据库 + Text-to-SQL** | 每行转一句话，或导入 SQLite 用 text-to-SQL 精确查询               | 需要精确计算       | ★★ 行转句 token 大；text-to-SQL 依赖模型、有误差风险 |

> 来源：TableRAG（arXiv 2410.04739）[TableRAG: Million-Token Table Understanding with Language Models](https://arxiv.org/pdf/2410.04739)；结构化切分 STC 框架（[Structure-Aware Chunking for Tabular Data in RAG](https://arxiv.org/html/2605.00318v1)）；表格切分实战规则（[How to Chunk Code, Tables, and Markdown](https://ai-tldr.dev/learn/rag/chunking-and-ingestion/chunk-code-tables-markdown/)）；表格作为独立文档对象与表头绑定行级切分（[RAG 进阶：当文本遇上表格](https://blog.csdn.net/qq_73472828/article/details/160245730)）。

### 5.2 本项目推荐（B 为主 + A 规则，支持常见格式 G11）

- **支持格式（G11）**：`xlsx` / `csv` / Markdown 表格 三种常见格式为首批；其他（如 html 表格、docx 内嵌表格）随转换链路顺带支持；

- **入库单元 = 结构化表格块（方案 B）**：表格不是普通文本，入库前抽象为 `表名 + 表头 + 行组 + 单位/来源/注释`，块内**始终保留表头**（A 的核心规则）；

- **块切分规则（A）**：整表 token 预算内 → 整表一块；超出 → 按行分批、**每批顶部重复表头**；单元格过长 → 截断，全文存 metadata 供检索后展开；

- **兜底**：表格原始文件保留 + 进 FTS，命中后「打开原文」链接直接看到完整表（与 G4/G8 一致）；

- **超大表（> 万行）可选增强**：为表单独建"列级摘要块"（列名+类型+样例值），检索命中摘要块提示"该表 N 列 M 行"，需要精确数值时用户点开原文或走 text-to-SQL（P2 探索，不默认启用）。

### 5.3 其他"不方便编译"类型

| 类型      | 处理                                               |
| ------- | ------------------------------------------------ |
| 代码文件    | 按语法结构切分（函数/类为块，复用 chunker 的代码分支），直切入库            |
| PDF 扫描件 | 标记 `ocr_pending`，可后续接 OCR 后再入库；未 OCR 前不进检索（防垃圾块） |
| 图片      | 不进向量库；作为 markdown 内嵌引用（现状 images/ 机制）            |
| 音频/视频   | 记录元数据与本地路径，不默认入库                                 |

***

## 6. 检索流程（v0.2：编译优先 + FTS 兜底）

```
query ─→ 分词 + query 向量
  ├── 主召回：compiled + raw_cut 双路 BM25+向量 → RRF 融合 → min_score 过滤
  │      （compiled 质量高优先，raw_cut 覆盖降级/表格内容；同源去重：compiled 命中
  │        则其 source_doc_id 的 raw_cut 若覆盖同一区域则剔除）
  ├── FTS 兜底：主召回不足或用户开"全文检索"时，documents FTS5 召回原文片段
  └── 结果组装：每条命中带 source_file（打开原文链接）
       引用内容 = compiled 块 / raw_cut 块 / FTS 片段，一律附「原文」链接（G8）
```

- `retrieval_mode` 映射：`fast`=只主召回收紧 k；`balanced`=主召回+轻 FTS；`quality`=主召回全量+FTS 兜底+阈值更严。

***

## 7. 与 v0.1 的关键差异（决策记录 ADR）

| 维度   | v0.1 双轨    | v0.2 精选模型            | 取舍                                   |
| ---- | ---------- | -------------------- | ------------------------------------ |
| 原文去向 | raw 全量进向量库 | 原文不进向量，保留文件 + FTS    | 库更干净、token 省；代价是编译摘要未覆盖的细节只能靠 FTS/人眼 |
| 检索主体 | raw 兜底     | compiled 优先 + FTS 兜底 | 检索命中都是精炼内容，答案质量更高                    |
| 用户控制 | 自动全摄入      | 人工选择 + 类型覆盖          | 更可控，符合"由我自己选择"                       |
| 复杂度  | 中          | 中（新增类型判定 + 表格结构化）    | 新增"选择/覆盖"交互与表格抽取器                    |

***

## 8. 迁移路径（确认实施后）

1. `chunks.kind`：`llmwiki` → `compiled`；原 raw 块默认清理（用户可选降级 `raw_cut`）；
2. `llmwiki_docs` 增加 `kind`/`compiled_hash`，旧词条文件补 frontmatter（`source_doc_id`）；
3. 入库选择交互：上传/收集处增加"入库"勾选 + 类型覆盖（默认按扩展名判定）；
4. 表格结构化抽取器（xlsx/csv/md 表格 → 结构化块）落地；
5. search\_service 升级：主召回（compiled/raw\_cut + RRF）+ FTS 兜底 + source\_file 链接；
6. 前端：知识库列表展示 kind 徽标（已编译/直切/失败），命中结果带"打开原文"。

## 9. 相关代码定位

| 位置                                          | 作用                                                           |
| ------------------------------------------- | ------------------------------------------------------------ |
| `server/app/knowledge/llmwiki_service.py`   | ingest\_item / \_write\_wiki\_entry / list\_wiki\_docs（改造主体） |
| `server/app/knowledge/search_service.py`    | 主召回 + FTS 兜底 + source\_file 组装                               |
| `server/app/knowledge/vector_store.py`      | kind 过滤（compiled/raw\_cut）                                   |
| `server/app/knowledge/table_util.py`（新建）    | 表格结构化抽取：xlsx/csv/md → 结构化块                                   |
| `server/app/db/database.py`                 | kind 迁移 + compiled\_hash 列                                   |
| `web/src/components/Ui/SettingsPreview.vue` | 知识编译流水线预览（前端展示精选模型）                                          |
| 前端入库选择交互                                    | 上传/收集处"入库勾选 + 类型覆盖"                                          |

