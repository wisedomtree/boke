# 变更记录：安全 P0 修复（写接口鉴权 + 上传校验 + 登录限流）

- **日期**：2026-09-04
- **类型**：安全修复 / 工程化完备
- **触发源**：现状梳理与审计文档（`../boke-current-state-and-engineering-audit_v1.0.html`）P0 批落地。

## 背景
审计发现三处写命中面存在匿名/伪校验缺口：`about.py` PUT、`showcase.py` 全部写接口未配置鉴权，匿名可写入；`upload.py` 仅凭扩展名与整体读入判断类型，可"改名伪装"落脚本，且整文件读入内存。

## 改动摘要
| 文件 | 改动 |
|------|------|
| `server/app/routers/about.py` | PUT 接口加 `Depends(require_author)`，仅作者可更新 `about.md`（此前匿名可写）。读接口 GET 保持公开。 |
| `server/app/routers/showcase.py` | 全部写接口（POST 增改项目 / DELETE / 上传 HTML / 上传下载包 / 删除下载包）加 `Depends(require_author)`。展示/服务读接口保持公开（同源 iframe 展示不破坏）。 |
| `server/app/routers/upload.py` | 扩展名白名单 + **魔数内容嗅探**双重校验（PNG/JPEG/WebP/GIF 字节头，SVG 按 `<svg` 识别）；`.jpg`/`.jpeg` 归为 JPEG 组；类型与扩展名不符一律 415；SVG 落地前剥离 `<script>`、`on*` 事件、`javascript:` URI 防存储型 XSS；**分块流式读取**并按 8MB 上限截断，避免整文件读入内存。并同步收紧为 `require_author`。 |
| `server/app/auth.py` | 新增内存滑动窗口限流 `check_login_throttle(request)`（单 IP 60s 内登录+注册总尝试 ≤10 次，超出抛 429，防口令爆破/枚举）。 |
| `server/app/routers/auth.py` | 登录、注册接口入口调用限流。 |
| `server/tests/test_security_p0.py` | 新增 5 个 P0 回归用例（匿名写被拒 / 作者可写读者 403 / 伪内容 415 / 合法图通过且 SVG 被消毒 / 限流 429）。 |

## 关键决策（ADR）
- **写接口用 `require_author` 而非 `require_auth`**：读数公开、写作仅作者，符合"首注册作者可写、读者只读"的既有权限模型；图片上传同步从 `require_auth` 收紧到 `require_author`（编辑器本就只面向作者）。
- **魔数以"拒绝不可识别"为原则**：无法嗅探的内容（非白名单魔数）直接 415，不静默放行，规避伪造后缀绕过。
- **限流统计登录 + 注册**：两者共用同一计数窗口，防借注册接口做枚举/占用户名攻击。
- **无新增第三方依赖**：SVG 消毒用聚焦正则（本项目后端未引入 bleach/DOMPurify，前端已走 DOMPurify）；本地个人工具场景下足够收敛，联网对外部署时建议升级为完整 HTML 解析器白名单消毒。

## 自检报告
- 原有用例 `test_resilience.py`：4 passed（无回归）
- 新增 `test_security_p0.py`：5 passed（401/403/415/消毒/429 全验证）
- 全量 `pytest tests`：**9 passed**；`py_compile` 各改动文件通过。

## 后续建议
P1 批：TraceId 贯通、向量索引原子化与文件/DB 一致性对账、并发限流、SSE 取消传播、超大文档分批治理；P2 批：CLI 备份/导出/校验、测试金字塔补齐、依赖锁定、Electron 打包加固。详见审计文档路线图。