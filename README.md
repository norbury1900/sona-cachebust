# Sona（本地改动版）

基于 [WJZ-P/sona](https://github.com/WJZ-P/sona) v1.13.2 的本地定制版本，用于 Pengu Loader。核心改动是把出装与海克斯推荐数据源换成 ARAMZS 的海斗实测数据，并解决客户端 CEF 的 CORS 与热更新覆盖问题。

> 本仓库保存的是本地补丁结果和配套脚本。上游代码版权归原作者所有，原作者署名与 `@link` 保留在 `index.js` 头部。非官方项目，仅供个人使用。

## 使用教程

### 1. 安装

前提：已安装 Pengu Loader，且能正常加载第三方插件。

1. 下载本仓库（右上角 Code → Download ZIP，或 `git clone`）。
2. 完全退出英雄联盟客户端和 Pengu Loader。
3. 把仓库里的文件复制到 Pengu Loader 安装目录下的 `plugins/sona_cachebust/`，目录名保持一致。
4. 如果之前装过上游 Sona，先移除，避免两个插件同时注册。
5. 启动 Pengu Loader，在插件列表里启用 Sona，按 `Ctrl+Enter` 重启客户端。

`index.js` 已包含全部补丁，直接可用；`apply-*.py` 是补丁生成脚本，保留用于复现、回滚和审计，正常运行插件不需要执行。

### 2. 验证是否生效

1. 进一局海克斯大乱斗，或开自定义嚎哭深渊（地图 ID 12）。
2. 点开任意英雄的配装面板。
3. 正常表现：核心装三件合并成一块、总共显示 9 件方案、出门装和鞋子按职业自动注入；海克斯区块显示实测胜率推荐。
4. 异常表现：面板空白或底部报 `OP.GG 请求失败`。这说明补丁没生效，通常是热更新壳从 DataStore 加载了上游远程核心覆盖了本地文件。检查 `index.js` 里 `checkForCoreUpdate()` 开头是否有 `if (true) return "disabled"`。

### 3. 日常使用

- 插件优先读本地 `azdata/` 镜像，不需要开代理；直连 aramzs.cn 只在镜像缺失时兜底。
- 数据按英雄实时读取，没有需要手改的配置文件。
- 海克斯大乱斗、自定义嚎哭深渊、经典大乱斗走同一套 ARAMZS 数据。

### 4. 更新数据

`azdata/` 是静态快照，超过 3 天会被标记 stale。在仓库目录执行（需 Python 3）：

```bash
python sync-az-mirror.py            # 增量：generation 相同则跳过已下载英雄
python sync-az-mirror.py --force    # 强制全量重下
```

同步后重启客户端。

### 5. 回滚

- 单个补丁：`python apply-xxx-patch.py --revert`（不是所有脚本都支持，先看脚本头部说明）。
- 整机回滚：用打补丁前留下的 `index.js.bak-*` 覆盖 `index.js`。这些快照只在本地，不纳入本仓库。

## 已应用的补丁

按应用时间排序，均已写入当前 `index.js`：

| 脚本 | 作用 |
|---|---|
| `apply-haidou-patch.py` | 出装源从 ARAM.GG 切到海斗实验室，修正残疫(3118)被误排首件、电刀新旧 ID 口径分裂问题 |
| `apply-aramzs-patch.py` | 出装源切到 ARAMZS routes JSON，按胜率筛选 3 件核心装 |
| `apply-aram-robust-patch.py` | `average_stats` / `meta` 为 null 时的防崩保护，修复「OP.GG 请求失败」空面板 |
| `apply-aram-fallback-patch.py` | ARAM 分支补 try/catch，避免单个数据源抛错拖垮整个面板 |
| `apply-aram-mode-patch.py` | 自定义嚎哭深渊 / 经典大乱斗也走 ARAMZS，不再走已坏的 OP.GG 分支 |
| `apply-shell-disable-patch.py` | 禁用 Sona 热更新壳，防止 DataStore 里的远程 core.js 覆盖本地补丁 |
| `apply-az-mirror-patch.py` | 数据读取改为「本地镜像优先 + aramzs.cn 直连兜底」，绕开 CEF 的 CORS 限制 |
| `apply-az-augments-patch.py` | 海克斯单件推荐改用 ARAMZS 实测数据（按胜率/选取率，样本 ≥ 5000） |
| `apply-az-normalize-patch.py` | 核心装合并为一块三件一行、总件数扩到 9 件、按职业注入出门装与鞋子 |

每个脚本支持 `--revert` 回滚到打补丁前的状态（具体参数以脚本内说明为准）。`index.js.bak-*` 是回滚快照，仅存在于本地，不纳入本仓库。

## 数据镜像

`azdata/` 是 aramzs.cn 的本地快照，通过 Pengu 的插件同源静态服务读取（客户端内直连会被 CORS 拦截）。

- `manifest.json`：版本与同步状态
- `meta.json`：职业标签与装备白名单
- `16.23-*/high/champions/*.json`：按英雄的出装/海克斯实测数据

更新方式：

```bash
python sync-az-mirror.py            # generation 相同则跳过已下载英雄
python sync-az-mirror.py --force    # 强制全量重下
```

镜像超过 3 天会在插件里标记为 stale，建议定期同步。
