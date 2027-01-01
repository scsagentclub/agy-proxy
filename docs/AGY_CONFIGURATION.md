# AGY 配置方法

本仓库将 `agy` 的代理设置限制在 AGY 启动的子进程环境中。它不会设置系统代理、开启 TUN、修改系统路由，也不会改变其他业务进程的网络出口。

## 工作方式

默认链路如下：

```text
agy
  └─ HTTP_PROXY / HTTPS_PROXY / ALL_PROXY
       └─ 127.0.0.1:17890  本项目管理的 Mihomo 混合端口
            └─ 订阅节点
```

本项目管理的第一跳配置位于 `~/.config/antigravity-proxy/config.json`，管理 API 位于 `127.0.0.1:17891`。启动器只会向 AGY 子进程注入代理变量，代理进程本身会清除继承来的代理变量，避免形成循环代理。

Windows 使用 `%LOCALAPPDATA%\antigravity-proxy\config.json`、`launcher.json` 和 `state\` 保存相同内容。Windows 启动入口是该目录下的 `.cmd` 文件，代理环境的作用范围保持不变。

如果本机已经有一条经过验证的第二跳代理，也可以把 AGY 单独指向第二跳：

```text
agy
  └─ 127.0.0.1:17990  外部第二跳代理
       └─ 现有代理链
```

第二跳只是本项目的一个可选目标。仓库不假定它由哪个程序提供，也不写入任何本机专属目录。

## 新机器配置

在 Linux x86_64、Python 3.10 或更高版本环境中执行：

```bash
git clone https://github.com/scsagentclub/agy-proxy.git
cd agy-proxy
python3 download_official.py
python3 install_downloads.py
python3 setup_local.py
```

初始化脚本会：

1. 让你输入 HTTPS Clash/Mihomo 订阅地址，输入内容不会回显。
2. 生成随机管理 API 密钥。
3. 生成私有的 `config.json` 和 `launcher.json`。
4. 创建 `agy`、`antigravity`、`agy-proxy` 三个本地入口。

默认生成的 `launcher.json` 内容等价于：

```json
{
  "proxy_url": "http://127.0.0.1:17890"
}
```

`launcher.example.json` 只是公开模板，不能直接当作真实配置使用。真实订阅地址、管理密钥和节点信息都保存在用户目录，不应提交到 Git。

## 接入现有第二跳代理

假设现有第二跳代理已经监听 `127.0.0.1:17990`，执行：

```bash
python3 setup_local.py --proxy-url http://127.0.0.1:17990
agy-proxy check
agy
```

该命令只会更新 `~/.config/antigravity-proxy/launcher.json`，不会修改其他服务的配置。之后可以在本机配置中确认：

```bash
cat ~/.config/antigravity-proxy/launcher.json
```

也可以只为一次启动覆盖目标，不写入配置文件：

```bash
AGY_PROXY_URL=http://127.0.0.1:17990 agy
```

环境变量优先级高于 `launcher.json`，`launcher.json` 高于默认值 `http://127.0.0.1:17890`。

## Windows 配置

Windows x64 先在 PowerShell 执行：

```powershell
git clone https://github.com/scsagentclub/agy-proxy.git
cd agy-proxy
Set-ExecutionPolicy -Scope Process Bypass
.\windows\install.ps1
py -3 .\setup_local.py
$env:Path += ";$env:LOCALAPPDATA\antigravity-proxy\bin"
```

`windows/install.ps1` 会校验 Mihomo 压缩包的 SHA-256，并通过 Google 官方安装脚本获取 `agy.exe`。`setup_local.py` 不会创建符号链接，它会写入三个 `.cmd` 入口。Windows 没有安装 `py` 启动器时，可把命令中的 `py -3` 换成 `python`。

如果官方 CLI 安装到了自定义目录：

```powershell
$env:AGY_CLI_PATH = "C:\Tools\agy\agy.exe"
py -3 .\setup_local.py
```

Windows 下的入口目录只包含本项目的三个命令文件。`HTTP_PROXY`、`HTTPS_PROXY`、`ALL_PROXY` 和 `NO_PROXY` 只在启动 AGY 的子进程环境中设置，不会调用 `netsh winhttp`，也不会修改 Windows 系统代理。

## 常用命令

```bash
agy-proxy start    # 启动代理并检查 Google 连通性
agy-proxy check    # 只做连通检查
agy-proxy status   # 查看进程、代理地址和当前节点
agy-proxy stop     # 停止本项目启动的第一跳代理
agy --version      # 不启动代理，直接调用官方 CLI
```

启动器会先确认订阅中存在当前选中的非直连节点，再通过目标代理请求 `https://www.gstatic.com/generate_204`。只有收到 HTTP 204 才会启动 AGY。连通检查失败时，启动器不会退回直连启动 CLI。

## 端口和文件

| 内容 | 默认值 |
| --- | --- |
| 本项目第一跳混合端口 | `127.0.0.1:17890` |
| 本项目管理 API | `127.0.0.1:17891` |
| AGY 代理目标 | `http://127.0.0.1:17890` |
| 启动器配置 | `~/.config/antigravity-proxy/launcher.json` |
| Mihomo 配置 | `~/.config/antigravity-proxy/config.json` |
| 订阅缓存 | `~/.config/antigravity-proxy/providers/subscription.yaml` |
| 日志和 PID | `~/.local/state/antigravity-proxy/` |

## 地区或登录异常的排查顺序

代理返回 204 只说明测试地址可达，不能证明 Google 账号、节点出口地区和 AGY 登录状态都满足上游要求。遇到“异常地点”或登录失败时，按下面顺序排查：

1. 执行 `agy-proxy status`，确认当前选中的节点不是 `DIRECT`。
2. 执行 `agy-proxy check`，确认检查使用的是预期的代理目标。
3. 检查代理服务实际出口地区和 IP 是否稳定，避免同一账号在短时间内跨多个国家或地区切换。
4. 确认浏览器登录和 AGY 进程使用的是同一条代理链，避免登录页直连而 CLI 走代理。
5. 如果节点出口被上游标记或账号本身受限，更换合规的稳定出口并重新按官方流程登录。

不要把 Google 凭据、授权码、订阅地址、节点密码或管理密钥写入仓库，也不要把它们粘贴到公开 issue 或日志中。
