#Requires -Version 5.1
<#
.SYNOPSIS
    Antigravity 代理启动器 —— 解决 "There was an unexpected issue setting up your account"
    （Post "https://oauth2.googleapis.com/token": dial tcp ... 超时）的登录问题。

.DESCRIPTION
    Antigravity 由两部分组成：
      1. Electron 前端（读 Windows 系统代理，一般没问题）
      2. Go 后端 resources\bin\language_server.exe（只认 HTTP_PROXY / HTTPS_PROXY 环境变量，
         完全不看 Windows 的"Internet 选项"代理设置）—— OAuth 换取 token 的请求就是它发的。

    本脚本给 Antigravity（及其子进程 language_server.exe）注入代理环境变量后再启动，
    并可选地给 Electron 加上 --proxy-server 参数。

.PARAMETER Proxy
    代理地址，如 http://127.0.0.1:7890 或 socks5://127.0.0.1:7891。
    不填则依次取：$env:HTTPS_PROXY -> Windows 系统代理 -> 探测常见本地端口。

.PARAMETER AppPath
    Antigravity.exe 路径。不填则自动查找。

.PARAMETER NoRestart
    不关闭已在运行的 Antigravity（注意：已在运行的实例拿不到新的环境变量，改了也没用）。

.PARAMETER ChromiumProxy / NoChromiumProxy
    强制给 Electron 加/不加 --proxy-server 参数。默认只在系统代理未开启时才加。

.PARAMETER SkipVerify
    跳过"经代理访问 oauth2.googleapis.com"的连通性检测。

.PARAMETER VerifyOnly
    只做连通性检测，不启动应用。

.PARAMETER InstallShortcut
    在桌面创建 "Antigravity (代理)" 快捷方式。

.PARAMETER Quiet
    不向控制台输出，只写日志。

.EXAMPLE
    .\Antigravity-Proxy.ps1

.EXAMPLE
    .\Antigravity-Proxy.ps1 -Proxy socks5://127.0.0.1:7891 -VerifyOnly
#>
[CmdletBinding()]
param(
    [string]$Proxy,
    [string]$AppPath,
    [switch]$NoRestart,
    [switch]$ChromiumProxy,
    [switch]$NoChromiumProxy,
    [switch]$SkipVerify,
    [switch]$VerifyOnly,
    [switch]$InstallShortcut,
    [switch]$Quiet
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'

# ---------------------------------------------------------------- 日志
$script:LogDir = Join-Path $env:LOCALAPPDATA 'AntigravityProxy'
$script:LogFile = Join-Path $script:LogDir 'launcher.log'
if (-not (Test-Path -LiteralPath $script:LogDir)) {
    New-Item -ItemType Directory -Path $script:LogDir -Force | Out-Null
}
if ((Test-Path -LiteralPath $script:LogFile) -and (Get-Item -LiteralPath $script:LogFile).Length -gt 1MB) {
    Move-Item -LiteralPath $script:LogFile -Destination ($script:LogFile + '.old') -Force
}

function Write-Log {
    param([string]$Message, [ValidateSet('INFO', 'OK', 'WARN', 'ERROR')][string]$Level = 'INFO')
    $line = '{0} [{1}] {2}' -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $Level, $Message
    try { Add-Content -LiteralPath $script:LogFile -Value $line -Encoding utf8 } catch { }
    if ($Quiet) { return }
    switch ($Level) {
        'ERROR' { Write-Host $Message -ForegroundColor Red }
        'WARN' { Write-Host $Message -ForegroundColor Yellow }
        'OK' { Write-Host $Message -ForegroundColor Green }
        default { Write-Host $Message }
    }
}

# ---------------------------------------------------------------- 工具函数
function Test-TcpPort {
    param([string]$HostName, [int]$Port, [int]$TimeoutMs = 1500)
    $client = New-Object System.Net.Sockets.TcpClient
    try {
        $task = $client.ConnectAsync($HostName, $Port)
        if (-not $task.Wait($TimeoutMs)) { return $false }
        return $client.Connected
    }
    catch { return $false }
    finally { try { $client.Dispose() } catch { } }
}

function ConvertTo-ProxyUrl {
    param([string]$Raw)
    if ([string]::IsNullOrWhiteSpace($Raw)) { return $null }
    $s = $Raw.Trim().Trim('"').Trim("'")
    if ($s -notmatch '^[a-zA-Z][a-zA-Z0-9+.\-]*://') { $s = 'http://' + $s }
    try {
        $uri = [Uri]$s
        if ([string]::IsNullOrWhiteSpace($uri.Host)) { return $null }
        $scheme = $uri.Scheme.ToLower()
        if ($scheme -notin @('http', 'https', 'socks5', 'socks4', 'socks')) { $scheme = 'http' }
        if ($scheme -eq 'socks') { $scheme = 'socks5' }
        $port = $uri.Port
        if ($port -le 0) { $port = if ($scheme -eq 'https') { 443 } else { 80 } }
        $cred = ''
        if ($uri.UserInfo) { $cred = $uri.UserInfo + '@' }
        return ('{0}://{1}{2}:{3}' -f $scheme, $cred, $uri.Host, $port)
    }
    catch { return $null }
}

function Get-SystemProxyRaw {
    try {
        $reg = Get-ItemProperty -Path 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Internet Settings' -ErrorAction Stop
        if ($reg.ProxyEnable -ne 1 -or [string]::IsNullOrWhiteSpace($reg.ProxyServer)) { return $null }
        $srv = [string]$reg.ProxyServer
        if ($srv -match '=') {
            $map = @{}
            foreach ($part in ($srv -split ';')) {
                if ($part -match '^\s*(https?|socks)\s*=\s*(.+)$') { $map[$matches[1].ToLower()] = $matches[2] }
            }
            if ($map.ContainsKey('https')) { return $map['https'] }
            if ($map.ContainsKey('http')) { return $map['http'] }
            return $null
        }
        return $srv
    }
    catch { return $null }
}

function Test-SystemProxyEnabled {
    try {
        $reg = Get-ItemProperty -Path 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Internet Settings' -ErrorAction Stop
        return ($reg.ProxyEnable -eq 1 -and -not [string]::IsNullOrWhiteSpace($reg.ProxyServer))
    }
    catch { return $false }
}

function Resolve-ProxyUrl {
    param([string]$Override)
    $candidates = @($Override, $env:HTTPS_PROXY, $env:https_proxy, $env:HTTP_PROXY, $env:http_proxy, (Get-SystemProxyRaw))
    foreach ($c in $candidates) {
        $u = ConvertTo-ProxyUrl $c
        if ($u) { return $u }
    }
    foreach ($p in 7890, 7897, 10809, 1080, 7891, 8080, 8889, 10808) {
        if (Test-TcpPort -HostName '127.0.0.1' -Port $p -TimeoutMs 400) { return ('http://127.0.0.1:{0}' -f $p) }
    }
    return $null
}

function Resolve-AntigravityPath {
    param([string]$Override)
    $cands = New-Object System.Collections.Generic.List[string]
    if (-not [string]::IsNullOrWhiteSpace($Override)) { $cands.Add($Override) }
    if (-not [string]::IsNullOrWhiteSpace($env:ANTIGRAVITY_PATH)) { $cands.Add($env:ANTIGRAVITY_PATH) }
    if ($env:LOCALAPPDATA) {
        $cands.Add((Join-Path $env:LOCALAPPDATA 'Programs\Antigravity\Antigravity.exe'))
        $cands.Add((Join-Path $env:LOCALAPPDATA 'Programs\antigravity\Antigravity.exe'))
        $cands.Add((Join-Path $env:LOCALAPPDATA 'Antigravity\Antigravity.exe'))
    }
    if ($env:ProgramFiles) { $cands.Add((Join-Path $env:ProgramFiles 'Antigravity\Antigravity.exe')) }
    if (${env:ProgramFiles(x86)}) { $cands.Add((Join-Path ${env:ProgramFiles(x86)} 'Antigravity\Antigravity.exe')) }
    foreach ($c in $cands) {
        if (Test-Path -LiteralPath $c) { return (Resolve-Path -LiteralPath $c).Path }
    }
    # 兜底：在 %LOCALAPPDATA%\Programs 下浅层搜索
    try {
        $hit = Get-ChildItem -LiteralPath (Join-Path $env:LOCALAPPDATA 'Programs') -Filter 'Antigravity.exe' -Recurse -Depth 2 -ErrorAction SilentlyContinue |
            Sort-Object LastWriteTime -Descending | Select-Object -First 1
        if ($hit) { return $hit.FullName }
    }
    catch { }
    return $null
}

function Test-GoogleViaProxy {
    param([string]$ProxyUrl, [int]$TimeoutSec = 10)
    $uri = [Uri]$ProxyUrl
    if ($uri.Scheme -notin @('http', 'https')) { return $null } # .NET 的 WebProxy 不支持 socks
    $common = @{
        Uri         = 'https://oauth2.googleapis.com/token'
        Proxy       = $ProxyUrl
        TimeoutSec  = $TimeoutSec
        ErrorAction = 'Stop'
    }
    if ((Get-Command Invoke-WebRequest).Parameters.ContainsKey('UseBasicParsing')) { $common['UseBasicParsing'] = $true }
    try {
        $resp = Invoke-WebRequest @common
        return [int]$resp.StatusCode
    }
    catch {
        # 404/405/400 都说明"能连上 Google"，只有连不上才会走到这里没有 Response
        $r = $_.Exception.Response
        if ($r -and $r.StatusCode) { return [int]$r.StatusCode }
        return $null
    }
}

function Stop-AntigravityApp {
    $killed = New-Object System.Collections.Generic.List[string]
    $names = @('Antigravity', 'language_server')
    foreach ($n in $names) {
        Get-Process -Name $n -ErrorAction SilentlyContinue | ForEach-Object {
            try { [void]$_.CloseMainWindow() } catch { }
        }
    }
    Start-Sleep -Milliseconds 1500
    foreach ($n in $names) {
        Get-Process -Name $n -ErrorAction SilentlyContinue | ForEach-Object {
            $id = $_.Id
            try {
                Stop-Process -Id $id -Force -ErrorAction Stop
                $killed.Add(('{0}({1})' -f $n, $id))
            }
            catch { }
        }
    }
    Start-Sleep -Milliseconds 800
    return $killed
}

function New-LauncherShortcut {
    param([string]$CmdPath, [string]$IconPath)
    $desktop = [Environment]::GetFolderPath('Desktop')
    $lnkPath = Join-Path $desktop 'Antigravity (代理).lnk'
    $wsh = New-Object -ComObject WScript.Shell
    $lnk = $wsh.CreateShortcut($lnkPath)
    $lnk.TargetPath = $CmdPath
    $lnk.WorkingDirectory = (Split-Path -Parent $CmdPath)
    if ($IconPath -and (Test-Path -LiteralPath $IconPath)) { $lnk.IconLocation = ($IconPath + ',0') }
    $lnk.Description = '带本地代理启动 Antigravity（注入 HTTP_PROXY/HTTPS_PROXY，修复 Google 登录失败）'
    $lnk.Save()
    return $lnkPath
}

# ---------------------------------------------------------------- 主流程
Write-Host ''
Write-Host '=== Antigravity 代理启动器 ===' -ForegroundColor Cyan
Write-Host ''

$exe = Resolve-AntigravityPath -Override $AppPath
if (-not $exe) {
    Write-Log '找不到 Antigravity.exe，请用 -AppPath 指定完整路径。' 'ERROR'
    exit 1
}
Write-Log ("Antigravity : {0}" -f $exe)

$proxyUrl = Resolve-ProxyUrl -Override $Proxy
if (-not $proxyUrl) {
    Write-Log '没找到可用代理。请先启动 ClashMi / Clash Verge 等代理软件，或用 -Proxy 指定，例如 -Proxy http://127.0.0.1:7890' 'ERROR'
    exit 1
}
Write-Log ("代理地址    : {0}" -f $proxyUrl)

$proxyUri = [Uri]$proxyUrl
if (-not (Test-TcpPort -HostName $proxyUri.Host -Port $proxyUri.Port)) {
    Write-Log ("代理端口 {0}:{1} 没有监听 —— 代理软件没开或端口不对。" -f $proxyUri.Host, $proxyUri.Port) 'ERROR'
    exit 1
}
Write-Log '代理端口监听正常。' 'OK'

if (-not $SkipVerify) {
    $status = Test-GoogleViaProxy -ProxyUrl $proxyUrl
    if ($status) {
        Write-Log ("连通性检测通过：oauth2.googleapis.com/token -> HTTP {0}" -f $status) 'OK'
    }
    elseif ($proxyUri.Scheme -in @('socks5', 'socks4')) {
        Write-Log '代理是 socks 类型，跳过 HTTP 连通性检测（脚本已同时写入 ALL_PROXY）。' 'WARN'
    }
    else {
        Write-Log '经代理仍无法访问 oauth2.googleapis.com：请检查代理节点/规则，确保该域名走代理。' 'WARN'
    }
}

if ($VerifyOnly) {
    Write-Log '仅检测模式，不启动应用。' 'INFO'
    exit 0
}

# 1) 关闭旧实例（否则新环境变量不会生效）
if (-not $NoRestart) {
    $killed = Stop-AntigravityApp
    if ($killed.Count -gt 0) {
        Write-Log ("已关闭旧实例：{0}" -f ($killed -join ', ')) 'WARN'
    }
}
elseif (Get-Process -Name 'Antigravity' -ErrorAction SilentlyContinue) {
    Write-Log '检测到 Antigravity 正在运行且指定了 -NoRestart：旧进程拿不到代理变量，登录可能仍然失败。' 'WARN'
}

# 2) 注入代理环境变量（Go 后端 language_server.exe 依赖这些）
$noProxy = 'localhost,127.0.0.1,::1,0.0.0.0'
$env:HTTP_PROXY = $proxyUrl
$env:HTTPS_PROXY = $proxyUrl
$env:ALL_PROXY = $proxyUrl
$env:http_proxy = $proxyUrl
$env:https_proxy = $proxyUrl
$env:all_proxy = $proxyUrl
$env:NO_PROXY = $noProxy
$env:no_proxy = $noProxy
Write-Log '已注入 HTTP_PROXY / HTTPS_PROXY / ALL_PROXY / NO_PROXY。' 'OK'

# 3) Electron 侧是否再加 --proxy-server（默认只在系统代理没开时加）
$useChromiumProxy = $false
if ($NoChromiumProxy) { $useChromiumProxy = $false }
elseif ($ChromiumProxy) { $useChromiumProxy = $true }
else { $useChromiumProxy = -not (Test-SystemProxyEnabled) }

$argString = ''
if ($useChromiumProxy -and $proxyUri.Scheme -in @('http', 'https')) {
    $argString = "--proxy-server=`"$proxyUrl`" --proxy-bypass-list=`"<local>;127.0.0.1;[::1];localhost`""
    Write-Log 'Electron 侧追加 --proxy-server 参数。' 'INFO'
}

# 4) 启动
try {
    if ($argString) {
        $proc = Start-Process -FilePath $exe -ArgumentList $argString -PassThru
    }
    else {
        $proc = Start-Process -FilePath $exe -PassThru
    }
}
catch {
    Write-Log ("启动失败：{0}" -f $_.Exception.Message) 'ERROR'
    exit 1
}

Start-Sleep -Seconds 3
if (Get-Process -Id $proc.Id -ErrorAction SilentlyContinue) {
    Write-Log ("Antigravity 已启动 (PID {0})，请重新走一遍登录。" -f $proc.Id) 'OK'
}
else {
    Write-Log 'Antigravity 启动后立即退出了，请看日志或手动运行 Antigravity.exe 排查。' 'WARN'
}

# 5) 可选：创建桌面快捷方式
if ($InstallShortcut) {
    $cmdPath = Join-Path $PSScriptRoot 'Antigravity-Proxy.cmd'
    if (Test-Path -LiteralPath $cmdPath) {
        try {
            $lnk = New-LauncherShortcut -CmdPath $cmdPath -IconPath $exe
            Write-Log ("已创建桌面快捷方式：{0}" -f $lnk) 'OK'
        }
        catch {
            Write-Log ("创建快捷方式失败：{0}" -f $_.Exception.Message) 'WARN'
        }
    }
    else {
        Write-Log '同目录下没有 Antigravity-Proxy.cmd，跳过快捷方式创建。' 'WARN'
    }
}

Write-Log ("日志：{0}" -f $script:LogFile) 'INFO'
exit 0