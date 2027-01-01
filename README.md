# agy-proxy

AntiGravity CLI 专用代理启动器。

一个用于 Linux 和 Windows 的本地启动工具：先启动独立的 Mihomo 订阅代理，确认 Google 连通，再运行官方 AntiGravity CLI。默认只在 AGY 子进程中使用本地代理，不影响其他业务。

本项目是非官方辅助脚本，不是 AntiGravity 本体，也不包含 Google 或 Mihomo 的程序发行包。官方程序安装在本机 `bin/` 中，由 Git 忽略。

## 功能与范围

- 用 `agy` 或 `antigravity` 启动官方 CLI，原样传递命令参数。
- 自动启动或复用专用代理；连通检查失败时不启动 CLI。
- 仅在 CLI 的进程环境中注入代理变量，不开启 TUN、不修改系统路由或系统代理。
- 通过 Mihomo 的 provider 读取 Clash/Mihomo YAML 订阅；运行期间每天更新订阅，每 10 分钟检测节点。
- 提供代理启动、状态、连通检查和停止命令。
- 从官方来源下载固定版本，校验完整安装包后才安装可执行文件。

这是应用级代理配置，不是网络隔离或防泄漏工具。只有遵循代理环境变量的 CLI 网络组件和子进程会使用代理；CLI 自身的沙箱可能另行管理子命令网络。

## 环境与版本

Linux 使用 Python 3.10 或以上、`curl`、有效的系统 CA 证书和可用的 Clash/Mihomo YAML 订阅。Windows 使用 Python 3.10 或以上、PowerShell 5.1 或更高版本和有效的系统 CA 证书。Windows 入口使用 `.cmd` 文件，不要求符号链接或 bash。

Linux x86_64 使用仓库中的固定版本下载器。Windows x64 使用 [windows/install.ps1](windows/install.ps1) 安装并校验 Mihomo，再调用 Google 官方 PowerShell 脚本安装 AGY CLI。首次下载需要能访问 Google 官方存储、GitHub 和订阅地址。本项目不提供代理节点或订阅服务。

| 组件 | 固定安装版本 | 校验算法 |
| --- | --- | --- |
| AntiGravity CLI | 1.5.20 | SHA-512 |
| Mihomo | v1.19.34 | SHA-256 |

以上是 2026-11-29 安装时验证的版本，不代表最新版本。具体 URL、大小和摘要保存在 `releases.json`。CLI 后续自行更新后，本机版本可能与此清单不同。

## 在新机器安装

克隆仓库后，进入仓库根目录执行：

```bash
git clone https://github.com/scsagentclub/agy-proxy.git
cd agy-proxy
python3 download_official.py
python3 install_downloads.py
python3 setup_local.py
```

下载器默认使用 8 个连接，可通过 `--workers 2` 降低并发。中断后重新运行会保留完整分段并续传未完成分段。安装器会保留已有 `bin/agy` 和 `bin/mihomo`，不会覆盖它们。

若已有可用的 HTTP 代理，可以仅为下载指定代理地址；这不会设置系统代理：

```bash
python3 download_official.py --proxy http://127.0.0.1:7890
```

初始化脚本在终端隐藏输入订阅链接，为管理 API 生成随机密钥，将配置写入用户私有目录。已有配置会保留，不会覆盖。订阅需要返回 Clash/Mihomo 支持的节点 YAML；不包含通用订阅格式转换服务。

如果已有一条经过验证的第二跳代理，可以在初始化时指定 AGY 使用它：

```bash
python3 setup_local.py --proxy-url http://127.0.0.1:17990
```

省略 `--proxy-url` 时，AGY 使用本项目管理的 `127.0.0.1:17890`。也可以只为一次启动覆盖目标：

```bash
AGY_PROXY_URL=http://127.0.0.1:17990 agy
```

完整配置说明见 [docs/AGY_CONFIGURATION.md](docs/AGY_CONFIGURATION.md)。

## Windows 配置

在 PowerShell 中执行：

```powershell
git clone https://github.com/scsagentclub/agy-proxy.git
cd agy-proxy
Set-ExecutionPolicy -Scope Process Bypass
.\windows\install.ps1
py -3 .\setup_local.py
```

`install.ps1` 会下载固定版本的 Mihomo Windows x64 压缩包并校验 SHA-256，然后使用 Google 官方安装脚本安装 `agy.exe`。初始化脚本会在 `%LOCALAPPDATA%\antigravity-proxy` 保存配置和运行状态，并在同一目录的 `bin` 下创建 `agy.cmd`、`antigravity.cmd` 和 `agy-proxy.cmd`。

当前 PowerShell 会话加入入口目录：

```powershell
$env:Path += ";$env:LOCALAPPDATA\antigravity-proxy\bin"
```

长期加入用户 PATH：

```powershell
$p = [Environment]::GetEnvironmentVariable("Path", "User")
if (($p -split ";") -notcontains "$env:LOCALAPPDATA\antigravity-proxy\bin") {
  [Environment]::SetEnvironmentVariable(
    "Path",
    $p.TrimEnd(";") + ";$env:LOCALAPPDATA\antigravity-proxy\bin",
    "User"
  )
}
```

重新打开 PowerShell 后即可运行：

```powershell
agy-proxy check
agy
```

Windows 下也可以直接设置 `AGY_CLI_PATH` 指向其他位置的 `agy.exe`。代理变量仍只传给 AGY 子进程，不会写入 Windows 系统代理设置。

初始化还会创建以下符号链接，指向当前仓库的 `launcher.py`：

```text
~/.local/bin/agy
~/.local/bin/antigravity
~/.local/bin/agy-proxy
```

如果同名命令已经指向其他程序，脚本会停止而不覆盖。请确保 `~/.local/bin` 在 `PATH` 中；也可直接运行 `~/.local/bin/agy`。安装后应保留仓库目录位置，移动或删除仓库会使这些入口失效。

## 使用与登录

在需要工作的项目目录中运行：

```bash
agy
```

启动过程依次为：检查或启动专用代理、确认当前选中的是订阅内的非直连节点、通过该代理请求 Google 连通测试地址、收到 HTTP 204 后启动 CLI。代理检查最多尝试 3 次，每次网络请求最多 15 秒；失败时返回非零退出码。

首次使用需按 CLI 提示完成 Google 账号登录。无图形桌面的 SSH 环境，请按 CLI 显示的授权流程在自己的浏览器完成登录。不要把授权码、Google 凭据或 GitHub Token 写入项目文件。

以下信息命令无需启动专用代理：

```bash
agy --version
agy --help
```

项目不会自动登录、申请付费套餐或调用模型。Google 账号的可用性、额度和地区要求仍由上游服务决定；代理连通成功不等于账号或模型调用已验证。

## 代理管理

| 命令 | 用途 |
| --- | --- |
| `agy-proxy start` | 启动或复用代理，并验证 Google 连通性 |
| `agy-proxy status` | 查看专用进程、监听地址和当前节点 |
| `agy-proxy check` | 验证连通性；代理未运行时会先启动 |
| `agy-proxy stop` | 停止本项目启动的专用代理 |

CLI 退出后代理继续运行，后续启动复用。停止代理会影响所有正在使用它的 CLI 会话。本项目没有注册开机启动服务；重启机器后第一次运行 `agy` 时会启动代理。

## 配置与文件位置

| 项目 | 默认位置或值 |
| --- | --- |
| 本项目管理的 HTTP/SOCKS 混合代理 | `127.0.0.1:17890` |
| 管理 API | `127.0.0.1:17891`，随机密钥认证 |
| AGY 代理目标 | `http://127.0.0.1:17890`，可在 `launcher.json` 中改为第二跳 |
| Mihomo 实际配置 | Linux `~/.config/antigravity-proxy/config.json`，Windows `%LOCALAPPDATA%\antigravity-proxy\config.json` |
| 启动器配置 | Linux `~/.config/antigravity-proxy/launcher.json`，Windows `%LOCALAPPDATA%\antigravity-proxy\launcher.json` |
| 订阅缓存 | 配置目录下的 `providers/subscription.yaml` |
| 代理日志与 PID | Linux `~/.local/state/antigravity-proxy/`，Windows `%LOCALAPPDATA%\antigravity-proxy\state\` |
| 官方程序 | 当前仓库下的 `bin/`，不纳入 Git |
| 下载分段 | 当前仓库下的 `downloads/`，不纳入 Git |

`config.example.json` 只有占位订阅链接和占位密钥，不可直接作为生产配置使用。`setup_local.py` 会生成实际配置，目录权限为 `0700`，新建配置文件权限为 `0600`。

CLI 收到大写和小写的 `HTTP_PROXY`、`HTTPS_PROXY`、`ALL_PROXY`；`NO_PROXY` 设置为 `localhost,127.0.0.1,::1`。代理进程本身不继承这些代理变量，避免循环代理。

代理和管理 API 均只监听回环地址，但同一台机器上的其他进程仍可能主动使用混合代理端口。它不是按用户或进程强制隔离的代理。

本项目管理的第一跳端口固定在配置中的 `17890` 和管理 API `17891`。AGY 实际使用的代理目标单独保存在 `~/.config/antigravity-proxy/launcher.json`，不需要修改代码。更换订阅时，先执行 `agy-proxy stop`，在本地配置的 `proxy-providers.subscription.url` 中修改链接，再运行 `agy-proxy start`。需要立即移除旧节点时，在停止后删除旧订阅缓存；下载新订阅失败时将无法使用旧缓存回退。

## 故障排查

- **端口占用**：检查 `17890`、`17891` 是否被其他程序使用。启动器会报错，不会接管未知服务。
- **Google 连通失败**：执行 `agy-proxy check`，检查本地日志、订阅有效性和节点可用性。不会自动回退到直连启动 CLI。
- **首次代理启动失败**：确认订阅能被当前网络访问，返回有效 YAML 节点配置，而不是登录页或其他格式。
- **下载失败**：重新运行下载器续传，或为下载器指定已有代理。校验失败时应重新下载对应组件的分段，不要跳过哈希校验。
- **程序提示未安装**：先完成下载和安装，再执行初始化脚本。
- **登录或模型调用失败**：先确认代理检查通过，再依据 CLI 提示处理账户授权、地区或额度问题。
- **准备分享日志**：先检查其中是否含订阅 URL、节点地址、凭据或用户数据，脱敏后再分享。

## 更新与卸载

CLI 支持其官方 `agy update` 命令，该命令通过本项目入口运行时也先检查代理。官方程序位于 `bin/agy`，本项目启动器单独保存。新版本行为需要重新验证；没有承诺所有后续版本兼容。

项目的安装器使用固定清单，且不会覆盖已有二进制。维护者更新固定版本时，需要从上游重新核对 URL、文件大小和完整哈希。更换 Mihomo 前先停止专用代理，避免旧进程与新文件的状态识别不一致。

卸载时先运行 `agy-proxy stop`，确认三个命令入口仍指向本仓库后删除这些符号链接，再删除仓库目录。专用配置和日志目录可按需要单独删除。Google CLI 的账号及会话数据由官方 CLI 管理，不随本项目自动删除。

## 仓库结构与验证

```text
launcher.py             CLI 与代理管理入口
artifacts.py            固定版本清单与下载分段生成
releases.json           官方地址、大小、版本和哈希
download_official.py    可断点续传的官方下载器
install_downloads.py    校验并安装本机程序
setup_local.py          私有配置和命令入口初始化
windows/install.ps1     Windows x64 二进制安装和校验
config.example.json     脱敏配置示例
launcher.example.json   AGY 代理目标示例
docs/AGY_CONFIGURATION.md  AGY 配置、第二跳接入和排错说明
tests/test_workflow.py   启动顺序、失败处理及安装校验测试
docs/CLEANUP_REPORT.md   本次整理范围、验证结果与发布说明
```

运行自动检查：

```bash
python3 -m unittest discover -s tests -v
```

已完成过真实 Google 代理连通检查和 CLI 登录界面启动验证。测试不登录真实账户、不调用付费模型，也不替代新环境下的完整下载和网络验证。

## GitHub 提交与项目注意事项

只提交脚本、脱敏模板、固定版本清单、测试和文档。`.gitignore` 排除程序、下载目录、编译缓存、本地验证记录、日志、环境文件及常见凭据文件。忽略规则不能代替提交前的人工检查，也不会保护被强制添加的文件。

真实订阅、节点凭据、管理密钥、Google 登录数据、GitHub Token 都不得提交。GitHub Token 只用于 GitHub 认证，不配置到代理、README 或 Git remote URL 中。

本仓库公开可见，但尚未指定开源许可证；公开可见不代表自动授予开源许可。Google AntiGravity 与 Mihomo 的程序、商标和许可分别归各自上游，本仓库不包含其二进制发行文件。

## 上游来源

- [Google AntiGravity 官方下载](https://antigravity.google/download)
- [Mihomo 官方 releases](https://github.com/MetaCubeX/mihomo/releases)
- [Mihomo provider 文档](https://wiki.metacubex.one/en/config/proxy-providers/)
