# 沙箱实例（ADR-99）：独立数据根 + 独立端口，用于灰度验证与破坏性试验。
# 边界：这不是代码沙箱——进程权限与正式实例相同，只靠「数据根隔离 + 默认关闭对外能力」防误伤。
# 用法：
#   powershell -ExecutionPolicy Bypass -File scripts\sandbox.ps1
#   powershell -ExecutionPolicy Bypass -File scripts\sandbox.ps1 -WithFrontend
#   powershell -ExecutionPolicy Bypass -File scripts\sandbox.ps1 -DataRoot .sandbox-data -Port 8766
param(
  [string]$DataRoot = ".sandbox-data",
  [int]$Port = 8766,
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
$env:BOKE_SANDBOX = "1"
# 沙箱默认关闭所有对外能力：不抓外部趋势、不推送 IM；开放 API 与通知开关在全新 settings.json 里本就默认关
$env:BOKE_WORKBENCH_BRIEFING = "0"
$env:BOKE_GIT_ENABLED = "0"

Write-Host "[沙箱] 数据根：$env:BOKE_DATA_ROOT"
Write-Host "[沙箱] 对外能力：简报 / Git / IM 通知默认关闭；开放 API 默认关闭（可在设置中心单独开启）"

Push-Location $server
try {
  # init 幂等；seed 幂等（同标题跳过），重复启动不会产生重复文章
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
  Write-Host "[沙箱] 前端 dev：http://127.0.0.1:5173（已另开窗口）"
}

Write-Host "[沙箱] 后端：http://127.0.0.1:$Port  （健康检查会返回 sandbox=true）"
Write-Host "[沙箱] 停止：Ctrl+C；数据可随时删除 $DataRoot 重建"
Push-Location $server
try {
  & $py -m uvicorn app.main:app --host 127.0.0.1 --port $Port
} finally {
  Pop-Location
}
