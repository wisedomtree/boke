# C-10 一键演示：初始化独立数据根 → 写入示例内容 → 启动后端（可选同时起前端 dev）。
# 用法：
#   powershell -ExecutionPolicy Bypass -File scripts\demo.ps1
#   powershell -ExecutionPolicy Bypass -File scripts\demo.ps1 -WithFrontend
#   powershell -ExecutionPolicy Bypass -File scripts\demo.ps1 -DataRoot .boke-data-demo -Port 8765
param(
  [string]$DataRoot = ".boke-data-demo",
  [int]$Port = 8765,
  [switch]$WithFrontend
)

$ErrorActionPreference = "Stop"
$root = Resolve-Path (Join-Path $PSScriptRoot "..")
$server = Join-Path $root "server"
$py = Join-Path $server ".venv\Scripts\python.exe"
if (-not (Test-Path $py)) {
  throw "未找到 Python 虚拟环境：$py（先运行：cd server; python -m venv .venv; .\.venv\Scripts\pip install -r requirements.txt）"
}

$env:BOKE_DATA_ROOT = Join-Path $root $DataRoot
$env:BOKE_PORT = "$Port"
Write-Host "数据根：$env:BOKE_DATA_ROOT"

Push-Location $server
try {
  & $py -m app.cli.main init
  & $py -m app.cli.main seed
} finally {
  Pop-Location
}

if ($WithFrontend) {
  Start-Process -FilePath "powershell" -ArgumentList @(
    "-NoExit", "-Command",
    "`$env:VITE_API_PORT='$Port'; cd '$(Join-Path $root 'web')'; npm run dev"
  )
  Write-Host "前端 dev：http://127.0.0.1:5173（已另开窗口；首次打开注册，首个账号即作者）"
}

Write-Host "后端：http://127.0.0.1:$Port  （API 文档：/api/docs，健康检查：/api/health）"
Write-Host "停止：Ctrl+C"
Push-Location $server
try {
  & $py -m uvicorn app.main:app --host 127.0.0.1 --port $Port
} finally {
  Pop-Location
}
