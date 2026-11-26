# 音乐账号集成设计 v0.1（酷狗优先）

版本：V0.1（已实施） | 日期：2026-10-17

> 实施状态（2026-11-27 复核）：后端 `routers/music_account.py`、`knowledge/music_account.py`，前端 `AccountBindModal.vue`、`api/musicAccount.ts` 均已落地；本文设计已按代码实现，后续以代码为准。

定位：承接 `docs/design/4-frontend/music-visual-effects-design_v0.5.md`（音乐组件与视觉特效）与第 34 轮 E2「酷狗公开歌单」，把音乐组件从「本地曲目 / 外链音源」扩展为**可绑定第三方音乐平台账号（酷狗优先）→ 扫码登录 → 读取该账号的歌单与歌曲 → 作为播放来源**。

> 设计原则（对齐用户核心诉求）：
> 1. **效果对齐参考实现**：对标 folia 项目的同等效果（扫码登录 → 账号歌单 → 可播放），不做降级敷衍。
> 2. **零新增运行时依赖**：上游调用与签名用 **Python 标准库**复刻（已实测跑通），不引入 Node 边车、不引入 pip 包。
> 3. **托管在既有架构**：由 FastAPI 承担跨域与鉴权代理（本地个人应用，不做独立 worker）；复用 `require_author`、`music_tracks` 事实源、`music_import.PlaylistEntry`。
> 4. **凭据最小暴露**：登录态仅本机作者可见、加密入库、不进通用后台 CRUD；接口一律作者门禁。

---

## 1. 目标与范围

**在范围**
- 酷狗账号**扫码登录**（二维码 → 轮询 → 换 token → 落库），支持退出登录；
- 读取账号**歌单列表**（自建歌单 / 收藏歌单）与**歌单内歌曲**（元数据：歌名/歌手/专辑/时长/hash/album_audio_id）；
- 账号歌单作为音乐组件「来源」，可**解析播放地址**（非 VIP 曲目可取到直链并播放；VIP 曲目标记为不可播放）；
- 音乐组件配置面板完善：来源选择（本地 / 外链 / 账号歌单）+ 账号绑定入口 + 歌单选择 + 状态展示。

**不在范围（本次）**
- 网易云 / QQ 音乐等其他平台（预留 provider 抽象，后续接入）；
- VIP 曲目破解、加密音源（KRM）解密；
- 歌单写回（收藏/去重）、听歌历史同步；
- 多账号并存（每 provider 仅保留一个绑定账号）。

---

## 2. 背景与可行性结论

参考实现 `folia` 通过 Electron 内置 Node 包 `KuGouMusicApi`（GitHub: MakcRe/KuGouMusicApi）调用酷狗上游。该包是「签名 + 请求封装 + 200 余个子模块」的 Node 服务。

**本项目的技术选型：不引入 Node 边车，改为在 Python 标准库内复刻其签名与请求封装。** 可依据：
- 上游接口本身是普通 HTTP（`login-user.kugou.com` / `gateway.kugou.com`），鉴权靠**参数签名**而非 TLS 指纹；
- 所需签名算法均为 **MD5 拼接盐值**（见 §5），无 AES 参与（AES 仅用于 `register_dev` 设备注册与云歌单加密协议，本项目**不需要**）；
- **已实测验证**：以标准库脚本直连，二维码 key、二维码状态检测、`user_playlist`、`playlist_track_all` 四个请求均 HTTP 200 且签名被服务端接受（返回业务码而非签名错误码），探测脚本见 `F:\appdata\Temp\kugou-probe\probe.py`。

关键探测结论（写入实现约束）：
- 二维码 key 取自响应 `data.qrcode`；同级 `data.qrcode_img` 已是 `data:image/png;base64,...`，**无需二维码渲染库**；
- 响应统一形如 `{"data":{...},"status":int,"error_code":int}`；判定成功 = `status!=0 且 error_code==0`（`status==0` 或 `error_code!=0` 即失败）；
- 未登录访问账号接口返回业务错误码（如 `20010`/`20017`），与 `dfid` 取值无关 → **`dfid='-'` 可用，无需实现 `register_dev`**；
- 二维码检测 `data.status`：`0` 过期 / `1` 等待扫码 / `2` 待确认 / `4` 成功（`data.token`、`data.userid`）。

---

## 3. 分层架构

```
┌───────────────────────────────────────────────────────────────┐
│ 前端：音乐组件配置面板（来源选择/账号绑定/歌单选择）             │
│       + AccountBindModal（扫码） + 歌单浏览 + 播放地址懒解析     │
└──────────────────────────▲────────────────────────────────────┘
                           │ REST（Bearer 作者令牌）
┌──────────────────────────┴────────────────────────────────────┐
│ 路由层 routers/music_account.py                                 │
│   /api/music/account/{provider}/...   ← require_author 门禁     │
│   错误映射：上游不可达 → 502；未登录 → 409；参数非法 → 400       │
└──────────────────────────▲────────────────────────────────────┘
                           │
┌──────────────────────────┴────────────────────────────────────┐
│ 知识层 knowledge/music_account.py   （账号事实源 + 编排）        │
│   · MusicAccountStore：music_accounts 表读写（凭据加密）         │
│   · PROVIDERS：provider → 客户端工厂（酷狗优先）                 │
└──────────────────────────▲────────────────────────────────────┘
                           │
┌──────────────────────────┴────────────────────────────────────┐
│ 上游客户端 knowledge/_kugou.py（provider 实现层）               │
│   设备 cookie · MD5 签名（web/android）· 请求封装 · 5 个接口      │
└───────────────────────────────────────────────────────────────┘
```

约束：`_kugou.py` 不依赖 FastAPI；`music_account.py` 不依赖 FastAPI；只有路由层做 HTTP 语义转换（与 `music_platform.py` 的既有约定一致）。

---

## 4. 数据模型

### 4.1 `music_accounts` 表（新增，运行时业务数据）

```sql
CREATE TABLE IF NOT EXISTS music_accounts (
    provider    TEXT PRIMARY KEY,        -- 'kugou'（后续可扩展）
    userid      TEXT NOT NULL,           -- 平台账号 id
    nickname    TEXT,                    -- 昵称（展示用）
    avatar      TEXT,                    -- 头像 URL
    credential  TEXT NOT NULL,           -- 凭据密文（token 等，见 4.2）
    device      TEXT,                    -- 设备 cookie（JSON，密文，用于保持同一设备指纹）
    status      TEXT NOT NULL DEFAULT 'active',  -- active|invalid
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);
```

- **不登记进 `db/table_registry.py`**：与 `sessions` 同理，凭据表不暴露给通用后台 CRUD，避免越权读取/改写。
- 迁移：`database.py` 的 `_SCHEMA` 增加建表语句（新库直接建；旧库因 `CREATE TABLE IF NOT EXISTS` 自动补齐，无需列级迁移）。

### 4.2 凭据加密（`app/_secret.py`）

- 目标：凭据（`token`/设备 cookie）**加密后入库**，避免明文落盘。
- 实现：Windows 下用 **DPAPI**（`crypt32.dll` 的 `CryptProtectData` / `CryptUnprotectData`，经 `ctypes` 调用），机器+用户绑定，**纯标准库、零依赖**；密文以 `dpapi:` + base64 前缀入库。
- 非 Windows 回退：`plain:` + base64 前缀（仅编码，日志 WARNING 提示），保持功能可用；不因平台差异阻断功能。
- 读写对称：`seal(text) -> str` / `unseal(blob) -> str`，解密失败一律视为无效凭据（触发重新扫码）。

---

## 5. 上游接口与签名规格（酷狗）

**平台参数（标准版）**：`appid=1005`、`clientver=20489`、`srcappid=2919`。

**设备 cookie（本地生成一次并随账号存储复用）**：
`guid=md5(uuid4)`；`KUGOU_API_MID = 十进制(md5(guid))`；`KUGOU_API_DEV = 随机 10 位大写字母数字`；`KUGOU_API_MAC='02:00:00:00:00:00'`；`dfid='-'`。

**请求封装默认行为**（复刻 `util/request.js`）：
- 参数 = `{dfid, mid, uuid:'-', appid, clientver, clienttime}` + （登录后）`{token, userid}` + 模块参数（模块优先）；
- 请求头 = `User-Agent: Android15-1070-11083-46-0-DiscoveryDRADProtocol-wifi`、`dfid`、`clienttime`、`mid`、`kg-rc:1`、`kg-thash:5d816a0`、`kg-rec:1`、`kg-rf:B9EDA08A64250DEFFBCADDEE00F8F25F`；
- 签名：web → `md5(salt + Σ(排序后的"k=v") + body + salt)`，salt=`NVPh5oo715z5DIWAeQlhMDsWXXQV4hwt`；
  android（标准版）→ 同式，salt=`OIlwieks28dk2k092lksi2UIkp`。

**接口清单**：

| 用途 | 方法 | 地址 | 签名 | 关键参数 | 响应关键字段 |
|---|---|---|---|---|---|
| 二维码 key | GET | `login-user.kugou.com/v2/qrcode` | web | `appid=1001, type=1, plat=4, qrcode_txt=https://h5.kugou.com/apps/loginQRCode/html/index.html?appid=1005&, srcappid=2919` | `data.qrcode`（key）、`data.qrcode_img` |
| 二维码状态 | GET | `login-user.kugou.com/v2/get_userinfo_qrcode` | web | `plat=4, appid=1005, srcappid=2919, qrcode=<key>, dev=<DEV>` | `data.status`；`status==4` 时 `data.token`、`data.userid` |
| 账号资料 | POST | `gateway.kugou.com/v3/get_my_info`（`x-router: usercenter.kugou.com`） | android | `data={visit_time, usertype:1, userid}`（`p` 字段需 RSA，见下） | `data.nickname`、`data.pic` |
| 账号歌单 | POST | `gateway.kugou.com/v7/get_all_list`（`x-router: cloudlist.service.kugou.com`） | android | `data={userid, token, total_ver:979, type:2, page, pagesize}` | `data.info[]`（含 `listid`/`listname`/`songcount`/`pic`） |
| 歌单歌曲 | POST | `gateway.kugou.com/v4/get_list_all_file_v3`（`x-router: cloudlist.service.kugou.com`） | android | `data={listid, userid, type, page, pagesize, area_code:1, allplatform:1, show_cover:1, token}` | `data.info[]`（含 `filename`/`hash`/`audio_id`/`album_id`/`duration`） |
| 播放地址 | GET | `gateway.kugou.com/v5/url`（`x-router: trackercdn.kugou.com`） | 免签（仅 `key`） | `hash`、`album_audio_id`、`quality=128`、`pid=2`、`key=signKey(hash,mid,userid,appid)` | `url[]`/`backupUrl[]` |

> **账号资料 `p` 字段的取舍**：`cryptoRSAEncrypt` 为「无填充裸 RSA」，可用标准库以 `pow(int(msg), e, n)` 计算。为控制首版复杂度，**首版不实现 `p`**：资料读取降级为「仅展示 userid + 登录成功状态」，昵称/头像由前端可选地后续补齐；若上游因缺 `p` 拒绝该接口，则**静默跳过资料而非报错**（不影响歌单主链路）。
> **播放地址 `key`**：`signKey = md5(hash + '57ae12eb6890223e355ccfcb74edf70d' + appid + mid + userid)`；该接口 `notSign=true`（不参与 signature）。

---

## 6. 后端接口契约（全部 `require_author`）

| 方法 | 路径 | 说明 | 请求 | 响应 |
|---|---|---|---|---|
| GET | `/api/music/account/providers` | 平台能力与绑定状态 | — | `{providers:[{id:'kugou',name:'酷狗音乐',bound:bool, account:{nickname,avatar,userid}?}]}` |
| POST | `/api/music/account/{provider}/qr` | 生成登录二维码 | — | `{key, image, url, expires_in}` |
| GET | `/api/music/account/{provider}/qr/check?key=` | 轮询扫码状态 | — | `{state:'waiting'|'scanned'|'confirmed'|'expired'}`；confirmed 时附 `account` |
| DELETE | `/api/music/account/{provider}` | 退出登录（清凭据） | — | `{ok:true}` |
| GET | `/api/music/account/{provider}/playlists` | 账号歌单列表 | — | `{playlists:[{id,name,cover,song_count,creator?}]}` |
| GET | `/api/music/account/{provider}/playlists/{id}/songs` | 歌单歌曲 | `?page&pagesize` | `{total, songs:[{name,artist,album,duration,hash,audio_id,playable?}]}` |
| GET | `/api/music/account/{provider}/song-url?hash=&audio_id=` | 解析播放地址（懒加载） | — | `{url:str|null, quality:'standard'|null}` |

**错误语义**：未绑定账号调歌单接口 → `409 {"detail":"请先绑定酷狗账号"}`；上游网络/解析失败 → `502`（沿用 `PlaylistFetchError` 风格）；key 失效 → 上游 `status==0` 时返回 `{state:'expired'}`。

**并发/时效**：二维码 `key` 由前端持有并轮询，后端**不缓存** key；轮询间隔由前端控制（2s），`expired` 后前端重新取码。

---

## 7. 前端交互

1. **配置面板「来源」**（`MusicWidget` 配置）：三选一 `本地曲目 / 外链音源 / 账号歌单`；
   - 选「账号歌单」时展示 `账号状态`（未绑定 → 「绑定账号」按钮；已绑定 → 头像/昵称 + 「解绑」）；
   - 「选择歌单」：拉取 `/playlists` 列表，选中后写入组件 `config.playlistRef = {provider, id, name}`，并可「预览歌曲」。
2. **扫码弹窗**（`AccountBindModal`）：进入即请求 `/qr` 展示 `image`（base64），每 2s 轮询 `/qr/check`；`scanned` 提示「已扫码，请在手机上确认」；`confirmed` 自动关闭并刷新账号状态；`expired` 提供「刷新二维码」。
3. **播放**：组件以所选账号歌单为队列；切歌时按 `hash` 懒请求 `/song-url`；`url==null` → 该曲目标记「不可播放（可能为 VIP 曲目）」并自动跳下一首。
4. **配置持久化**：`config` 存于既有 `WidgetItem.config`（`stores/ui.ts`），随既有组件配置持久化机制保存。

---

## 8. 安全与合规

- **门禁**：所有账号接口 `require_author`；博客/展示等公开路由不涉及。
- **凭据保护**：token 与设备 cookie 经 §4.2 加密后入库；表不进通用后台；接口响应**永不回传 token**。
- **零副作用**：扫码/读取歌单仅读上游，不写 `music_tracks`；写库仍仅走既有「歌单导入（预览/入库）」流程。
- **限流**：`qr` 生成与 `qr/check` 复用 `ratelimit`/`auth.check_login_throttle` 同源窗口限制，防刷。
- **合规提示**：播放地址解析仅用于**本人账号、本机私有播放**；VIP/加密音源不解析、不破解；文档与界面注明「仅非 VIP 曲目可用」。

---

## 9. 文件清单

**新增**
- `server/app/knowledge/_kugou.py`：酷狗上游客户端（设备 cookie / 签名 / 请求 / 5 接口），纯标准库。
- `server/app/knowledge/music_account.py`：`MusicAccountStore` + provider 抽象 + 编排（绑定/歌单/歌曲/播放地址）。
- `server/app/routers/music_account.py`：REST 路由（§6），挂载进 `main.py`。
- `server/app/_secret.py`：DPAPI 加密封装。
- `web/src/components/music/AccountBindModal.vue`：扫码弹窗。
- `web/src/api/musicAccount.ts`（或并入既有 api 模块）：接口封装。
- 前端单测：`web/src/**/__tests__/musicAccount.*.spec.ts`；后端单测：`server/tests/test_music_account*.py`。

**改动**
- `server/app/db/database.py`：`_SCHEMA` 增 `music_accounts` 表。
- `server/app/main.py`：注册 `music_account.router`。
- `web/src/components/widgets/registry.ts`：`music` 组件补 `defaultConfig`（`source` 等）。
- `web/src/stores/ui.ts`：`WidgetItem.config` 类型（如需扩展键）。
- 音乐组件配置面板与播放器：接入来源选择与账号歌单队列。

---

## 10. 验证计划

1. 后端单测：签名向量（对已知输入产出固定 md5）、响应状态解析、store 加解密往返、路由门禁（未登录 401 / reader 403 / 未绑定 409）。
2. 手工联调：真人扫码一次，确认 `confirmed` 能拿到 token 并成功读到歌单与歌曲、能解析到至少一首非 VIP 曲目的可用直链。
3. 前端：`npx vue-tsc --noEmit`、`npx vitest run`。
4. 回归：`server\.venv\Scripts\python.exe -m pytest tests -q`。

---

## 11. 风险与取舍

| 风险 | 影响 | 对策 |
|---|---|---|
| 上游接口/签名随版本变更 | 功能失效 | 签名与端点集中在 `_kugou.py` 单点维护；失败显式报错并可回退「公开歌单」 |
| 多数曲目为 VIP，无法解析直链 | 播放覆盖率低 | 队列内标记不可播放并自动跳过；界面注明；不破解加密音源 |
| 账号资料接口需 RSA `p` | 昵称/头像缺失 | 首版降级为「仅登录态」；缺 `p` 时静默跳过，不影响主链路 |
| 非 Windows 无 DPAPI | 凭据退化为编码 | 回退 `plain:` 并告警；不改功能 |
| 平台 ToS / 版权 | 合规争议 | 仅本人账号本机播放；不下载、不转存、不二次分发 |
