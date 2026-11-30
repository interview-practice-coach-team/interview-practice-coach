# 启动-局域网.ps1 —— 让同一网络（宿舍 WiFi/手机热点）里的设备访问本应用。
#
# 用法：右键“使用 PowerShell 运行”，或在项目目录执行：
#   powershell -ExecutionPolicy Bypass -File .\启动-局域网.ps1
#
# 说明：http://192.168.x.x 属于非安全上下文，浏览器会禁用摄像头和麦克风。
#       文字训练流程完全可用；要演示口头回答/摄像头，请用 启动-公网隧道.ps1。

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

# 放行端口（需要管理员权限；失败只提示，不中断）
try {
    $rule = Get-NetFirewallRule -DisplayName "面试陪练官-$Port" -ErrorAction SilentlyContinue
    if (-not $rule) {
        New-NetFirewallRule -DisplayName "面试陪练官-$Port" -Direction Inbound -Protocol TCP -LocalPort $Port -Action Allow -ErrorAction Stop | Out-Null
        Write-Host "[OK] 已添加防火墙入站规则 TCP $Port"
    } else {
        Write-Host "[OK] 防火墙规则已存在"
    }
} catch {
    Write-Host "[提示] 未能自动放行防火墙（一般需要管理员）。如果别人打不开，请以管理员身份重跑本脚本，或在“Windows 安全中心-防火墙-高级设置”里放行 TCP $Port。"
}

$ips = @(Get-NetIPAddress -AddressFamily IPv4 |
    Where-Object { $_.IPAddress -notlike '127.*' -and $_.IPAddress -notlike '169.254.*' } |
    Select-Object -ExpandProperty IPAddress -Unique)

Write-Host ""
Write-Host "=================================================="
Write-Host " 本机可访问地址："
Write-Host "   http://localhost:$Port   （本机浏览器）"
foreach ($ip in $ips) {
    Write-Host ("   http://{0}:{1}" -f $ip, $Port)
}
Write-Host "=================================================="
Write-Host " 组员和你在同一网络时，用上面的 http://IP:端口 访问。"
Write-Host " 注意：校园网常开启 AP 隔离，跨设备可能连不通；"
Write-Host "       答辩演示建议用 启动-公网隧道.ps1（https，功能完整）。"
Write-Host " 按 Ctrl+C 结束。"
Write-Host ""

& $Python -m streamlit run app.py --server.port $Port
