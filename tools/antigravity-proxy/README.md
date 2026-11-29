# Antigravity 代理启动器

解决 Antigravity 登录时报错：

```
There was an unexpected issue setting up your account.
Post "https://oauth2.googleapis.com/token": dial tcp 64.233.189.95:443: connectex: ...
```

## 为什么普通开代理没用

Antigravity 是 Electron 外壳 + Go 后端 `resources\bin\language_server.exe`：

| 部分 | 走什么代理 |
| --- | --- |
| Electron 界面（网页登录页） | 读 Windows 系统代理，正常 |
| Go 后端 `language_server.exe`（换 token 的请求） | **只认 `HTTP_PROXY` / `HTTPS_PROXY` 环境变量**，完全不看系统代理设置 |

所以界面上能打开 Google 登录页，但后端去 `oauth2.googleapis.com/token` 换 token 时是直连，
于是超时 → 报上面那个错。解决办法：启动时把代理写进环境变量，让它被子进程继承。

## 用法

双击 **`Antigravity-Proxy.cmd`** 即可（或在 `Antigravity (代理)` 快捷方式上双击）。

脚本做的事：

1. 自动找 `Antigravity.exe`；
2. 自动取代理：`-Proxy` 参数 → `$env:HTTPS_PROXY` → Windows 系统代理 → 探测常见本地端口（7890/7897/10809/1080…）；
3. 检测代理端口是否在监听，并经代理访问一次 `oauth2.googleapis.com/token` 验证连通性；
4. 关闭正在运行的 Antigravity（旧进程拿不到新环境变量）；
5. 写入 `HTTP_PROXY / HTTPS_PROXY / ALL_PROXY / NO_PROXY`（含小写形式），再启动 Antigravity。

启动后看窗口输出，四行都是绿色/正常就说明代理已就位，直接重新登录即可。
日志：`%LOCALAPPDATA%\AntigravityProxy\launcher.log`

## 参数

```powershell
# 手动指定代理（socks 也支持）
.\Antigravity-Proxy.ps1 -Proxy socks5://127.0.0.1:7891

# 只检测代理是否可用，不启动应用
.\Antigravity-Proxy.ps1 -VerifyOnly

# 不关闭已有实例（注意：旧实例拿不到代理变量）
.\Antigravity-Proxy.ps1 -NoRestart

# 强制给 Electron 也加 --proxy-server（系统代理没开时用）
.\Antigravity-Proxy.ps1 -ChromiumProxy

# 在桌面创建 "Antigravity (代理)" 快捷方式
.\Antigravity-Proxy.ps1 -InstallShortcut

# 指定安装路径 / 静默
.\Antigravity-Proxy.ps1 -AppPath "D:\Apps\Antigravity\Antigravity.exe" -Quiet
```

## 备注

- **每次都要用它启动**（至少在有网络请求的场景），不要用原来的快捷方式。想把原来的
  `Antigravity.lnk` 也换掉：右键原快捷方式 → 属性，把"目标"改成
  `powershell -NoProfile -ExecutionPolicy Bypass -File "…\Antigravity-Proxy.ps1"`。
- 如果 `-VerifyOnly` 报"经代理仍无法访问 oauth2.googleapis.com"，说明是代理节点/分流规则问题，
  不是脚本问题：确保 `oauth2.googleapis.com`、`*.googleapis.com`、`accounts.google.com` 走代理。
- 脚本不改系统代理、不改注册表、不改 Antigravity 安装目录，只注入本次进程的环境变量。