# 一键启动物料管理系统（Windows PowerShell）
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$python = Join-Path $root "backend\.venv\Scripts\python.exe"

if (-not (Test-Path $python)) {
    Write-Host "[1/3] 创建后端虚拟环境并安装依赖..." -ForegroundColor Cyan
    python -m venv (Join-Path $root "backend\.venv")
    & $python -m pip install -q -r (Join-Path $root "backend\requirements.txt")
} else {
    Write-Host "[1/3] 后端虚拟环境已就绪" -ForegroundColor DarkGray
}

if (-not (Test-Path (Join-Path $root "frontend\dist\index.html"))) {
    Write-Host "[2/3] 构建前端..." -ForegroundColor Cyan
    Push-Location (Join-Path $root "frontend")
    try {
        if (-not (Test-Path "node_modules")) { npm install }
        npm run build
    } finally {
        Pop-Location
    }
} else {
    Write-Host "[2/3] 前端构建产物已存在（如需重建：cd frontend; npm run build）" -ForegroundColor DarkGray
}

Write-Host "[3/3] 启动服务：http://127.0.0.1:5000  （Ctrl+C 停止）" -ForegroundColor Green
Start-Process "http://127.0.0.1:5000"
& $python (Join-Path $root "backend\run.py")