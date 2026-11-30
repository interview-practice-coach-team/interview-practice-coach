# 启动-公网隧道.ps1 —— 用 Cloudflare 临时隧道把本机应用发布成公网 https 地址。
#
# 优点：任何网络（校园网、4G/5G、家里的 WiFi）都能打开；
#       地址是 https，浏览器允许摄像头和麦克风，答辩演示功能完整。
# 注意：每次启动地址都会变；不登录 Cloudflare 的临时隧道适合演示，不适合长期服务。
#
# 用法：
#   powershell -ExecutionPolicy Bypass -File .\启动-公网隧道.ps1
#
# 首次运行会自动下载 cloudflared.exe（约 50MB）到 tools\ 目录。

param(
    [int]$Port = 8501,
    [string]$Python = ""
)

$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot

function Resolve-Python {
    param([string]$Explicit)
    $candidates = @()
    if ($Explicit) { $candidates += $Explicit }
    $candidates += (Join-Path $PSScriptRoot '.venv\Scripts\python.exe')
    $candidates += (Join-Path $PSScriptRoot '..\..\..\work\venv\Scripts\python.exe')
    $candidates += 'python'
    foreach ($c in $candidates) {
        if ($c -ne 'python' -and -not (Test-Path $c)) { continue }
        $check = & $c -c "import streamlit" 2>&1
        if ($LASTEXITCODE -eq 0) { return $c }
    }
    Write-Host "[错误] 没找到装了 streamlit 的 Python。可选做法："
    Write-Host "  1) 在项目目录执行：python -m venv .venv"
    Write-Host "  2) 执行：.\.venv\Scripts\pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple"
    Write-Host "  3) 再运行本脚本；或显式指定：-Python 你的python.exe路径"
    exit 1
}

$Python = Resolve-Python -Explicit $Python
Write-Host "使用 Python：$Python"

# 安全检查：隧道会把应用公开到互联网，未设访问码时先让使用者明确确认
$ini = Join-Path $PSScriptRoot 'config.ini'
$code = ''
if (Test-Path $ini) {
    $hit = Select-String -Path $ini -Pattern '^\s*access_code\s*=\s*(.*)$' | Select-Object -First 1
    if ($hit) { $code = $hit.Matches[0].Groups[1].Value.Trim() }
}
if (-not $code) {
    Write-Host ""
    Write-Host "[警告] config.ini 里的 access_code 为空。"
    Write-Host "       链接一旦发出去，任何拿到链接的人都能使用你的 API 额度、看到历史记录。"
    Write-Host "       建议先在 config.ini 的 [app] 下设置：access_code = 你自己的口令"
    $answer = Read-Host "       仍要继续公开吗？输入 YES 继续，直接回车退出"
    if ($answer -ne 'YES') {
        Write-Host "已取消。"
        exit 0
    }
} else {
    Write-Host "[OK] 已启用访问码，访问者需要输入口令。"
}

$tools = Join-Path $PSScriptRoot 'tools'
$cf = Join-Path $tools 'cloudflared.exe'
if (-not (Test-Path $cf)) {
    New-Item -ItemType Directory -Force $tools | Out-Null
    $url = 'https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe'
    Write-Host "首次运行：正在下载 cloudflared（约 50MB），请稍候……"
    try {
        Invoke-WebRequest -Uri $url -OutFile $cf -UseBasicParsing -TimeoutSec 300
        Write-Host "[OK] 下载完成"
    } catch {
        Write-Host "[失败] 下载 cloudflared 失败：$($_.Exception.Message)"
        Write-Host "可手动下载后放到：$cf"
        exit 1
    }
}

$log = Join-Path $env:TEMP 'cloudflared-interview-coach.log'
if (Test-Path $log) { Remove-Item $log -Force }

Write-Host "启动应用……"
$app = Start-Process -FilePath $Python -ArgumentList '-m', 'streamlit', 'run', 'app.py', '--server.port', $Port -PassThru -WindowStyle Hidden

# 等应用就绪（最多 30 秒）
$ready = $false
for ($i = 0; $i -lt 30; $i++) {
    Start-Sleep -Seconds 1
    try {
        $health = Invoke-WebRequest -Uri "http://localhost:$Port/_stcore/health" -UseBasicParsing -TimeoutSec 3
        if ($health.StatusCode -eq 200) { $ready = $true; break }
    } catch { }
}
if (-not $ready) { Write-Host "[提示] 应用可能还没就绪，仍继续建立隧道……" }

Write-Host "建立公网隧道……"
$cfp = Start-Process -FilePath $cf -ArgumentList 'tunnel', '--url', "http://localhost:$Port", '--no-autoupdate' -PassThru -RedirectStandardError $log -WindowStyle Hidden

$public = $null
for ($i = 0; $i -lt 60; $i++) {
    Start-Sleep -Seconds 1
    if (Test-Path $log) {
        $m = Select-String -Path $log -Pattern 'https://[a-z0-9-]+\.trycloudflare\.com' -AllMatches | Select-Object -First 1
        if ($m) { $public = $m.Matches[0].Value; break }
    }
}

Write-Host ""
if ($public) {
    Write-Host "=============================================================="
    Write-Host " 公网地址（发给组员 / 答辩现场用）："
    Write-Host "   $public"
    Write-Host "=============================================================="
    Write-Host " 任何人任何网络都能打开，且是 https，摄像头/麦克风可用。"
    Write-Host " 若 config.ini 里设置了 access_code，访问者需要输入访问码。"
    Write-Host " 地址每次启动都会变；关掉本窗口服务即停止。"
} else {
    Write-Host "[提示] 没抓到公网地址，请查看日志：$log"
    Write-Host " 常见原因：网络限制访问 Cloudflare，或防火墙拦截出站连接。"
}
Write-Host ""
Write-Host "按 Ctrl+C 结束演示（会同时关闭应用和隧道）。"

try {
    while (-not $app.HasExited) { Start-Sleep -Seconds 2 }
} finally {
    if ($cfp -and -not $cfp.HasExited) { Stop-Process -Id $cfp.Id -Force -ErrorAction SilentlyContinue }
    if (-not $app.HasExited) { Stop-Process -Id $app.Id -Force -ErrorAction SilentlyContinue }
    Write-Host "已停止应用和隧道。"
}
