<#
.SYNOPSIS
    检查 Windows 上 LeRobot 环境是否完整可用（装完、或者出问题时跑）。

.DESCRIPTION
    分两组检查，默认只跑【软件环境】那一组：

    【软件环境】装完就该全 PASS
      1. conda 环境与 Python 版本
      2. pip 是否还能用（Windows 装 ffmpeg 后有可能坏掉）
      3. lerobot 是否已安装、版本、是否编辑模式安装
      4. 关键模块能否 import（机器人 / 主臂 / 飞特舵机 / 相机 / 数据集 / 策略）
      5. 命令行入口是否齐全（lerobot-find-port 等）
      6. ffmpeg 位置与编码器
      7. torch 与 CUDA
      8. Hugging Face 下载源连通性

    【硬件】（加 -Hardware 才跑）
      9.  串口枚举
      10. 标定文件
      11. 相机能否打开（带 25 秒硬超时，不会卡住）

    为什么要分开：没接机械臂的机器上，串口/标定/相机必然是 WARN，
    混在一起会让人以为"环境没装好"。装完想确认环境，只跑默认组就够了。

    不需要先 conda activate，脚本自己找环境里的 python.exe。

.PARAMETER EnvName
    conda 环境名，默认 lerobot。

.PARAMETER Hardware
    额外检查硬件：串口、标定文件、相机（相机有 25 秒硬超时）。
    没接机械臂的机器不用加这个参数。

.PARAMETER Full
    -Hardware 的旧名字，保留兼容。

.PARAMETER Json
    以 JSON 输出结果，方便别的脚本解析。

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File .\test-lerobot.ps1

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File .\test-lerobot.ps1 -Hardware -EnvName lerobot
#>
[CmdletBinding()]
param(
    [string]$EnvName = 'lerobot',
    [switch]$Hardware,
    [switch]$Full,
    [switch]$Json
)

if ($Full) { $Hardware = $true }

$ErrorActionPreference = 'Continue'

$script:Results = @()

function Add-Result {
    param(
        [string]$Name,
        [ValidateSet('PASS','WARN','FAIL','SKIP')][string]$Status,
        [string]$Detail = ''
    )
    $script:Results += [pscustomobject]@{ Name = $Name; Status = $Status; Detail = $Detail }
}

function Write-Badge($r) {
    $color = 'Gray'
    switch ($r.Status) {
        'PASS' { $color = 'Green' }
        'WARN' { $color = 'Yellow' }
        'FAIL' { $color = 'Red' }
        'SKIP' { $color = 'DarkGray' }
    }
    $tag = '[' + $r.Status + ']'
    Write-Host ("  {0,-6} {1,-30} {2}" -f $tag, $r.Name, $r.Detail) -ForegroundColor $color
}

function Find-Conda {
    $c = Get-Command conda.exe -ErrorAction SilentlyContinue
    if ($c) { return $c.Source }
    $cands = @(
        (Join-Path $HOME 'miniforge3\Scripts\conda.exe'),
        (Join-Path $HOME 'miniconda3\Scripts\conda.exe'),
        (Join-Path $HOME 'anaconda3\Scripts\conda.exe'),
        'C:\ProgramData\miniforge3\Scripts\conda.exe',
        'C:\ProgramData\miniconda3\Scripts\conda.exe',
        'C:\ProgramData\Anaconda3\Scripts\conda.exe'
    )
    foreach ($p in $cands) { if (Test-Path -LiteralPath $p) { return $p } }
    return $null
}

function Get-EnvPrefix([string]$name) {
    $conda = Find-Conda
    if (-not $conda) { return $null }
    $raw = & $conda env list --json 2>$null | Out-String
    $start = $raw.IndexOf('{')
    if ($start -lt 0) { return $null }
    try { $obj = $raw.Substring($start) | ConvertFrom-Json } catch { return $null }
    foreach ($p in $obj.envs) {
        if ((Split-Path -Leaf $p) -eq $name) { return $p }
    }
    return $null
}

# ================================================================== 0. 环境
Write-Host ''
Write-Host '===== LeRobot 环境自检 =====' -ForegroundColor Cyan
Write-Host ''

# 与安装脚本一致：屏蔽用户级 site-packages，否则会把"借来的"模块误判为已装
$env:PYTHONNOUSERSITE = '1'

$envPrefix = Get-EnvPrefix $EnvName
if (-not $envPrefix) {
    Add-Result 'conda 环境' 'FAIL' "找不到环境 [$EnvName]"
    Write-Badge $script:Results[-1]
    Write-Host ''
    Write-Host '  先跑安装脚本：install-lerobot.ps1 -EnvName ' -NoNewline
    Write-Host $EnvName -ForegroundColor White
    Write-Host ''
    if ($Json) { $script:Results | ConvertTo-Json -Depth 3 }
    exit 1
}
Add-Result 'conda 环境' 'PASS' $envPrefix
Write-Badge $script:Results[-1]

$pyExe = Join-Path $envPrefix 'python.exe'
if (-not (Test-Path -LiteralPath $pyExe)) {
    Add-Result 'python.exe' 'FAIL' "缺 $pyExe"
    Write-Badge $script:Results[-1]
    exit 1
}

# 统一的跑 python 的小工具
# 注意：不要用 `python -c "..."`。PowerShell 5.1 向外部程序传参时会剥掉字符串里的双引号，
# 于是 print("%d.%d" % x) 变成 print(%d.%d % x) → SyntaxError。
# 改成写临时 .py 文件再执行，彻底避开引号和转义问题。
function Invoke-Py([string]$code) {
    $tmp = Join-Path $env:TEMP ('chk-' + [guid]::NewGuid().ToString('N').Substring(0, 8) + '.py')
    try {
        [System.IO.File]::WriteAllText($tmp, $code, (New-Object System.Text.UTF8Encoding($false)))
        $out = & $pyExe $tmp 2>&1
        return @{ Out = ($out | Out-String).Trim(); Code = $LASTEXITCODE }
    } catch {
        return @{ Out = ('执行失败: ' + $_.Exception.Message); Code = 1 }
    } finally {
        Remove-Item $tmp -Force -ErrorAction SilentlyContinue
    }
}

function Invoke-PyTimeout {
    <#  带硬超时的 python 调用（摄像头探测用）。
        没插摄像头时 OpenCV 的 DSHOW 枚举会长时间阻塞，没有超时就像整个脚本卡死。
        超时返回 Code=124。  #>
    param([string]$Code, [int]$TimeoutSec = 25)
    $tmp     = Join-Path $env:TEMP ('chk-' + [guid]::NewGuid().ToString('N').Substring(0, 8) + '.py')
    $outFile = $tmp + '.out'
    $errFile = $tmp + '.err'
    try {
        [System.IO.File]::WriteAllText($tmp, $Code, (New-Object System.Text.UTF8Encoding($false)))
        $p = Start-Process -FilePath $pyExe -ArgumentList ('"' + $tmp + '"') `
                           -NoNewWindow -PassThru `
                           -RedirectStandardOutput $outFile `
                           -RedirectStandardError $errFile
        if (-not $p.WaitForExit($TimeoutSec * 1000)) {
            try { $p.Kill() } catch { }
            return @{ Out = "超时（${TimeoutSec} 秒未返回）"; Code = 124 }
        }
        $so = ''
        $se = ''
        if (Test-Path -LiteralPath $outFile) { $so = Get-Content -LiteralPath $outFile -Raw }
        if (Test-Path -LiteralPath $errFile) { $se = Get-Content -LiteralPath $errFile -Raw }
        # Start-Process -PassThru 拿到的对象，ExitCode 有时是 $null，要先 Refresh
        $ec = 0
        try {
            $p.Refresh()
            if ($null -ne $p.ExitCode) { $ec = [int]$p.ExitCode }
        } catch { }
        return @{ Out = (("$so" + "`n" + "$se").Trim()); Code = $ec }
    } catch {
        return @{ Out = ('执行失败: ' + $_.Exception.Message); Code = 1 }
    } finally {
        Remove-Item $tmp, $outFile, $errFile -Force -ErrorAction SilentlyContinue
    }
}

# ------------------------------------------------------------------ 1. Python
$r = Invoke-Py 'import sys;print("%d.%d.%d"%sys.version_info[:3])'
if ($r.Code -eq 0) {
    $v = [version](($r.Out -split '\.')[0..1] -join '.')
    if ($v -ge [version]'3.12') { Add-Result 'Python 版本' 'PASS' $r.Out }
    else { Add-Result 'Python 版本' 'WARN' "$($r.Out) （LeRobot 要求 >= 3.12）" }
} else {
    Add-Result 'Python 版本' 'FAIL' $r.Out
}
Write-Badge $script:Results[-1]

# ------------------------------------------------------------------ 2. pip
$r = Invoke-Py 'import pip;print(pip.__version__)'
if ($r.Code -eq 0) { Add-Result 'pip 可用' 'PASS' "pip $($r.Out)" }
else { Add-Result 'pip 可用' 'FAIL' 'pip 坏了（多半是 conda 装 ffmpeg 导致），用 --no-deps 重装 ffmpeg' }
Write-Badge $script:Results[-1]

# ------------------------------------------------------------------ 3. lerobot
$r = Invoke-Py 'import lerobot,os;print(lerobot.__version__);print(os.path.dirname(lerobot.__file__))'
if ($r.Code -eq 0) {
    $lines = $r.Out -split "`r?`n"
    $ver = $lines[0]
    $loc = $lines[-1]
    $mode = '已安装（副本）'
    if ($loc -match '\\src\\lerobot$') { $mode = '编辑模式（指向源码）' }
    Add-Result 'lerobot 已安装' 'PASS' "$ver  $mode"
    Write-Badge $script:Results[-1]
    Write-Host ("         {0} 位置：{1}" -f '', $loc) -ForegroundColor DarkGray
} else {
    Add-Result 'lerobot 已安装' 'FAIL' 'import lerobot 失败'
    Write-Badge $script:Results[-1]
    Write-Host ("         {0}" -f ($r.Out -split "`r?`n")[0]) -ForegroundColor DarkGray
}

# ------------------------------------------------------------------ 4. 关键模块
$modules = [ordered]@{
    'robots.so_follower'         = '从臂（SO-100/101）'
    'teleoperators.so_leader'    = '主臂（SO-100/101）'
    'motors.feetech'             = '飞特舵机 SDK'
    'cameras.opencv'             = 'OpenCV 相机'
    'datasets'                   = '数据集'
    'policies'                   = '策略模型'
}
foreach ($k in $modules.Keys) {
    $name = 'lerobot.' + $k
    $r = Invoke-Py "import $name"
    if ($r.Code -eq 0) { Add-Result $modules[$k] 'PASS' $name }
    else {
        $msg = ($r.Out -split "`r?`n" | Where-Object { $_ -match 'Error|error' } | Select-Object -First 1)
        if (-not $msg) { $msg = 'import 失败' }
        Add-Result $modules[$k] 'FAIL' $msg
    }
    Write-Badge $script:Results[-1]
}

# ------------------------------------------------------------------ 5. CLI 入口
$cmds = @(
    'lerobot-find-port',
    'lerobot-setup-motors',
    'lerobot-calibrate',
    'lerobot-teleoperate',
    'lerobot-record',
    'lerobot-replay',
    'lerobot-train',
    'lerobot-find-cameras'
)
$scriptsDir = Join-Path $envPrefix 'Scripts'
$missing = @()
foreach ($c in $cmds) {
    $found = $false
    foreach ($ext in @('.exe','.bat','.cmd','-script.py')) {
        if (Test-Path -LiteralPath (Join-Path $scriptsDir ($c + $ext))) { $found = $true; break }
    }
    if (-not $found) { $missing += $c }
}
if ($missing.Count -eq 0) {
    Add-Result '命令行入口' 'PASS' "全部 $($cmds.Count) 个都在"
} else {
    Add-Result '命令行入口' 'WARN' ("缺: " + ($missing -join ', '))
}
Write-Badge $script:Results[-1]

# 确认入口不是"文件在但一跑就崩"。
# 不用 --help：lerobot-find-port 不理 --help，它会直接进交互流程然后因为拿不到输入而退出，
# 拿它的退出码判断会误伤。改为直接 import 入口模块，能加载就说明依赖链是通的。
$findPortExe = Join-Path $scriptsDir 'lerobot-find-port.exe'
if (Test-Path -LiteralPath $findPortExe) {
    $r = Invoke-Py @'
import importlib
m = importlib.import_module("lerobot.scripts.lerobot_find_port")
print("entry-ok" if hasattr(m, "main") else "no-main")
'@
    if ($r.Code -eq 0 -and $r.Out -match 'entry-ok') {
        Add-Result 'lerobot-find-port 可加载' 'PASS' '入口模块与依赖链正常'
    } else {
        Add-Result 'lerobot-find-port 可加载' 'FAIL' (($r.Out -split "`r?`n" | Where-Object { $_ } | Select-Object -Last 1) -as [string])
    }
    Write-Badge $script:Results[-1]
}

# ------------------------------------------------------------------ 6. ffmpeg
$ffInEnv = Join-Path $envPrefix 'Library\bin\ffmpeg.exe'
$ffOnPath = (Get-Command ffmpeg.exe -ErrorAction SilentlyContinue).Source
if (Test-Path -LiteralPath $ffInEnv) {
    Add-Result 'ffmpeg 位置' 'PASS' $ffInEnv
    $enc = & $ffInEnv -hide_banner -encoders 2>&1 | Out-String
    if ($enc -match 'libx264|libsvtav1') {
        Add-Result 'ffmpeg 编码器' 'PASS' '有 h264/av1 编码器'
    } else {
        Add-Result 'ffmpeg 编码器' 'WARN' '没看到 libx264/libsvtav1，录制可能失败'
    }
} elseif ($ffOnPath) {
    Add-Result 'ffmpeg 位置' 'WARN' "在 PATH 上但不在环境内：$ffOnPath"
    Add-Result 'ffmpeg 编码器' 'SKIP' ''
} else {
    Add-Result 'ffmpeg 位置' 'FAIL' ("找不到 ffmpeg（conda install -n {0} ffmpeg -c conda-forge）" -f $EnvName)
    Add-Result 'ffmpeg 编码器' 'SKIP' ''
}
Write-Badge $script:Results[-2]
Write-Badge $script:Results[-1]

# ------------------------------------------------------------------ 7. torch / CUDA
$r = Invoke-Py 'import torch;print(torch.__version__);print(torch.cuda.is_available());print(torch.cuda.get_device_name(0) if torch.cuda.is_available() else "-")'
if ($r.Code -eq 0) {
    $l = $r.Out -split "`r?`n"
    if ($l[1] -eq 'True') {
        Add-Result 'PyTorch / CUDA' 'PASS' ("torch " + $l[0] + "   GPU: " + $l[2])
    } else {
        Add-Result 'PyTorch / CUDA' 'WARN' ("torch " + $l[0] + "   CUDA 不可用（只能 CPU）")
    }
} else {
    Add-Result 'PyTorch / CUDA' 'FAIL' 'import torch 失败'
}
Write-Badge $script:Results[-1]

# ------------------------------------------------------------------ 8. 串口
# 硬件项只在 -Hardware 时检查：没接机械臂的机器上这些必然是 WARN，
# 混在环境自检里只会把"环境好不好"这个判断搅浑。
if ($Hardware) {
    $r = Invoke-Py @'
import serial.tools.list_ports as lp
ps=list(lp.comports())
print(len(ps))
for p in ps:
    print(p.device+"|"+p.description)
'@
    if ($r.Code -eq 0) {
        $l = @($r.Out -split "`r?`n" | Where-Object { $_ })
        $n = [int]$l[0]
        if ($n -eq 0) {
            Add-Result '串口' 'WARN' '没有串口（机械臂没插？或驱动没装）'
        } else {
            Add-Result '串口' 'PASS' "$n 个"
            foreach ($line in $l[1..($l.Count-1)]) {
                $parts = $line -split '\|'
                Write-Host ("         {0}" -f ($parts[0] + '   ' + $parts[1])) -ForegroundColor DarkGray
            }
        }
    } else {
        Add-Result '串口' 'WARN' 'pyserial 不可用'
    }
    Write-Badge $script:Results[-1]
}

# ------------------------------------------------------------------ 9. 标定文件
if ($Hardware) {
    $calDir = Join-Path $HOME '.cache\huggingface\lerobot\calibration'
    if (Test-Path -LiteralPath $calDir) {
        $files = @(Get-ChildItem -LiteralPath $calDir -Recurse -Filter *.json -ErrorAction SilentlyContinue)
        if ($files.Count -gt 0) {
            Add-Result '标定文件' 'PASS' "$($files.Count) 个"
            foreach ($f in $files) {
                Write-Host ("         {0}" -f $f.FullName) -ForegroundColor DarkGray
            }
        } else {
            Add-Result '标定文件' 'WARN' '目录在但没有 json，还没做过标定'
        }
    } else {
        Add-Result '标定文件' 'WARN' '还没有标定过（lerobot-calibrate）'
    }
    Write-Badge $script:Results[-1]
}

# ------------------------------------------------------------------ 10. HF
$hf = $env:HF_ENDPOINT
$hfUser = [Environment]::GetEnvironmentVariable('HF_ENDPOINT','User')
if (-not $hf) { $hf = $hfUser }
$curl = Join-Path $env:SystemRoot 'System32\curl.exe'

function Get-HfCode([string]$u) {
    <#  返回 HTTP 状态码字符串；连不上返回 '000'。
        注意：4xx 也说明主机可达（只是那个路径不存在），不能当成"不通"。  #>
    if (-not (Test-Path $curl)) { return 'nocurl' }
    $c = & $curl -sS -o NUL -w '%{http_code}' -m 25 -g $u 2>$null
    $c = ("$c").Trim()
    if (-not $c) { return '000' }
    return $c
}

# 用根路径探，又快又不会被某个不存在的模型 id 干扰
$mirrorCode = Get-HfCode 'https://hf-mirror.com/'
$mirrorOk = ($mirrorCode -match '^[1-4]\d\d$')

if ($mirrorOk) {
    $detail = "hf-mirror.com 可达 (HTTP $mirrorCode)"
    if ($hf -and $hf -match 'hf-mirror') { $detail += '，已配置为 HF_ENDPOINT' }
    Add-Result 'Hugging Face 源' 'PASS' $detail
} else {
    $oriCode = Get-HfCode 'https://huggingface.co/'
    if ($oriCode -match '^[1-4]\d\d$') {
        Add-Result 'Hugging Face 源' 'WARN' "镜像不通 (HTTP $mirrorCode) 但官方可达 (HTTP $oriCode)，建议取消 HF_ENDPOINT"
    } else {
        Add-Result 'Hugging Face 源' 'FAIL' "镜像 ($mirrorCode) 和官方 ($oriCode) 都不通，下载模型会失败"
    }
}
Write-Badge $script:Results[-1]

# ------------------------------------------------------------------ 11. 相机（硬件组）
if ($Hardware) {
    # OpenCV 会往 stderr 打一堆 VIDEOIO 警告，不能靠"有没有输出"判断。
    # 让它把结论写成 RESULT:... 一行，PowerShell 只认这个标记。
    # 用带硬超时的调用：没插摄像头时 DSHOW 枚举会长时间阻塞，没有超时就像卡死。
    Write-Host ''
    Write-Host '  正在探测相机（最多等 25 秒）...' -ForegroundColor DarkGray
    $r = Invoke-PyTimeout -TimeoutSec 25 -Code @'
import os
os.environ["OPENCV_LOG_LEVEL"] = "SILENT"
import cv2
try:
    cv2.setLogLevel(0)
except Exception:
    pass
found = []
for i in range(3):
    cap = cv2.VideoCapture(i, cv2.CAP_DSHOW)
    if cap.isOpened():
        ok, _ = cap.read()
        if ok:
            w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
            h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
            found.append("%d:%dx%d" % (i, w, h))
    cap.release()
print("RESULT:" + (";".join(found) if found else "none"))
'@
    $camText = ''
    $mCam = [regex]::Match("$($r.Out)", 'RESULT:(.+)')
    if ($mCam.Success) { $camText = $mCam.Groups[1].Value.Trim() }

    if ($r.Code -eq 124) {
        Add-Result '相机' 'WARN' '探测超时（25 秒）——摄像头没插时常见，不影响其它项'
    } elseif ($r.Code -ne 0 -and -not $mCam.Success) {
        $why = ($r.Out -split "`r?`n" | Where-Object { $_ -and "$_".Trim() } | Select-Object -Last 1) -as [string]
        Add-Result '相机' 'WARN' ("相机探测失败: " + $why)
    } elseif ($camText -eq 'none' -or -not $camText) {
        Add-Result '相机' 'WARN' '没检测到可用相机（没插？或被别的程序占用）'
    } else {
        Add-Result '相机' 'PASS' $camText
    }
    Write-Badge $script:Results[-1]
}

# ================================================================== 汇总
$pass = @($script:Results | Where-Object Status -eq 'PASS').Count
$warn = @($script:Results | Where-Object Status -eq 'WARN').Count
$fail = @($script:Results | Where-Object Status -eq 'FAIL').Count

Write-Host ''
Write-Host ('-' * 66) -ForegroundColor DarkGray
Write-Host ("  通过 $pass   警告 $warn   失败 $fail") -ForegroundColor Cyan

if ($fail -gt 0) {
    Write-Host '  环境还不能用，先修 [FAIL] 项。' -ForegroundColor Red
} elseif ($warn -gt 0) {
    Write-Host '  核心功能已就绪，[WARN] 项按需处理（多半是没接硬件）。' -ForegroundColor Yellow
} else {
    Write-Host '  全部通过，可以接机械臂跑 lerobot-find-port 了。' -ForegroundColor Green
}

if ($fail -eq 0 -and $warn -le 1) {
    Write-Host ''
    Write-Host '  下一步（接上机械臂，先只插一根 USB）：' -ForegroundColor Gray
    Write-Host '    lerobot-find-port' -ForegroundColor White
    Write-Host '    lerobot-setup-motors --robot.type=so101_follower --robot.port=COMx' -ForegroundColor White
    Write-Host '    lerobot-calibrate    --robot.type=so101_follower --robot.port=COMx --robot.id=my_follower_arm' -ForegroundColor White
}
Write-Host ''

if ($Json) {
    $script:Results | ConvertTo-Json -Depth 3
}

if ($fail -gt 0) { exit 1 } else { exit 0 }

# SIG # Begin signature block
# MIIcawYJKoZIhvcNAQcCoIIcXDCCHFgCAQExDzANBglghkgBZQMEAgEFADB5Bgor
# BgEEAYI3AgEEoGswaTA0BgorBgEEAYI3AgEeMCYCAwEAAAQQH8w7YFlLCE63JNLG
# KX7zUQIBAAIBAAIBAAIBAAIBADAxMA0GCWCGSAFlAwQCAQUABCCaAn2niSf3HX0w
# L6XEHlrmc1tfzkA8ANR8RSKHBJ9X1KCCFpAwggNSMIICOqADAgECAhBImvXcPjfa
# ukj5x1fXET8OMA0GCSqGSIb3DQEBCwUAMEExCzAJBgNVBAYTAkNOMQ8wDQYDVQQK
# DAZ3amgtdXgxITAfBgNVBAMMGExlUm9ib3QgVG9vbGtpdCAod2poLXV4KTAeFw0y
# NjEyMDEwNDM1NDdaFw0yOTEyMDEwNDQ1NDZaMEExCzAJBgNVBAYTAkNOMQ8wDQYD
# VQQKDAZ3amgtdXgxITAfBgNVBAMMGExlUm9ib3QgVG9vbGtpdCAod2poLXV4KTCC
# ASIwDQYJKoZIhvcNAQEBBQADggEPADCCAQoCggEBALreXYV3BHbJVM331NivCCm4
# LL1NeZgZ2kYcINxyQm706mudAhoI5r0uXnSVSVVsC5vSWG1W5+5wNFRk631lxNRZ
# PQOwBiACPiC1FWAQHJFlRDqwmEMXrTr9BHiix/jZTCpgDJei/Yuxuaa9qN4LNGyW
# QpQoaJTi5rpFRTtu643Yn+UwSYmoQf0dq7YEFIJkKI+U8Doc4q1fUYgJbUrcHk4f
# FYLQneXDBurAa40aG1+QJiR/6544n8/44UPlpjYNytcDFgPcCP0P1iNMYlo89kGA
# gUuitANvuUalXGceC69MQnFDAqv8xJoMgMbzq7rvOc4VUR3xkXHPf7DAj2Iu+EUC
# AwEAAaNGMEQwDgYDVR0PAQH/BAQDAgeAMBMGA1UdJQQMMAoGCCsGAQUFBwMDMB0G
# A1UdDgQWBBS+B6k5ot655z0tY5oNHA/jW8SEZTANBgkqhkiG9w0BAQsFAAOCAQEA
# owjjGzHsT8bEZTqlG0hG6BvXX3DBQDoeOJyUV1r8fnHoFQc+eYiTKVp0q53czjnZ
# VJefYOEBO4kHsAJsAZwdNTrtQhqMXREgUdUErPa2B4Se3Ww+cm8u7F0mL75lGgeE
# hccuSd3QzA8e53gHE3ecNkzL104H5BGAK7CWLRLGe672p+1KlLjMXRiHRIHltQ/b
# TWwR9U95n6owcA51M45L1lr26PD3gw87l5GrP5Quc5KM1DB3UVGnGQM9z/MJo9S+
# KBrHQxVufsnyXbm8i1yPsNciYpLk3BbGtZTOxCCXc6REUr+P2ulLOMqdOg1hYGzt
# d+PS/rZuS3HrzQw49sAqKTCCBY0wggR1oAMCAQICEA6bGI750C3n79tQ4ghAGFow
# DQYJKoZIhvcNAQEMBQAwZTELMAkGA1UEBhMCVVMxFTATBgNVBAoTDERpZ2lDZXJ0
# IEluYzEZMBcGA1UECxMQd3d3LmRpZ2ljZXJ0LmNvbTEkMCIGA1UEAxMbRGlnaUNl
# cnQgQXNzdXJlZCBJRCBSb290IENBMB4XDTIyMDgwMTAwMDAwMFoXDTMxMTEwOTIz
# NTk1OVowYjELMAkGA1UEBhMCVVMxFTATBgNVBAoTDERpZ2lDZXJ0IEluYzEZMBcG
# A1UECxMQd3d3LmRpZ2ljZXJ0LmNvbTEhMB8GA1UEAxMYRGlnaUNlcnQgVHJ1c3Rl
# ZCBSb290IEc0MIICIjANBgkqhkiG9w0BAQEFAAOCAg8AMIICCgKCAgEAv+aQc2je
# u+RdSjwwIjBpM+zCpyUuySE98orYWcLhKac9WKt2ms2uexuEDcQwH/MbpDgW61bG
# l20dq7J58soR0uRf1gU8Ug9SH8aeFaV+vp+pVxZZVXKvaJNwwrK6dZlqczKU0RBE
# EC7fgvMHhOZ0O21x4i0MG+4g1ckgHWMpLc7sXk7Ik/ghYZs06wXGXuxbGrzryc/N
# rDRAX7F6Zu53yEioZldXn1RYjgwrt0+nMNlW7sp7XeOtyU9e5TXnMcvak17cjo+A
# 2raRmECQecN4x7axxLVqGDgDEI3Y1DekLgV9iPWCPhCRcKtVgkEy19sEcypukQF8
# IUzUvK4bA3VdeGbZOjFEmjNAvwjXWkmkwuapoGfdpCe8oU85tRFYF/ckXEaPZPfB
# aYh2mHY9WV1CdoeJl2l6SPDgohIbZpp0yt5LHucOY67m1O+SkjqePdwA5EUlibaa
# RBkrfsCUtNJhbesz2cXfSwQAzH0clcOP9yGyshG3u3/y1YxwLEFgqrFjGESVGnZi
# fvaAsPvoZKYz0YkH4b235kOkGLimdwHhD5QMIR2yVCkliWzlDlJRR3S+Jqy2QXXe
# eqxfjT/JvNNBERJb5RBQ6zHFynIWIgnffEx1P2PsIV/EIFFrb7GrhotPwtZFX50g
# /KEexcCPorF+CiaZ9eRpL5gdLfXZqbId5RsCAwEAAaOCATowggE2MA8GA1UdEwEB
# /wQFMAMBAf8wHQYDVR0OBBYEFOzX44LScV1kTN8uZz/nupiuHA9PMB8GA1UdIwQY
# MBaAFEXroq/0ksuCMS1Ri6enIZ3zbcgPMA4GA1UdDwEB/wQEAwIBhjB5BggrBgEF
# BQcBAQRtMGswJAYIKwYBBQUHMAGGGGh0dHA6Ly9vY3NwLmRpZ2ljZXJ0LmNvbTBD
# BggrBgEFBQcwAoY3aHR0cDovL2NhY2VydHMuZGlnaWNlcnQuY29tL0RpZ2lDZXJ0
# QXNzdXJlZElEUm9vdENBLmNydDBFBgNVHR8EPjA8MDqgOKA2hjRodHRwOi8vY3Js
# My5kaWdpY2VydC5jb20vRGlnaUNlcnRBc3N1cmVkSURSb290Q0EuY3JsMBEGA1Ud
# IAQKMAgwBgYEVR0gADANBgkqhkiG9w0BAQwFAAOCAQEAcKC/Q1xV5zhfoKN0Gz22
# Ftf3v1cHvZqsoYcs7IVeqRq7IviHGmlUIu2kiHdtvRoU9BNKei8ttzjv9P+Aufih
# 9/Jy3iS8UgPITtAq3votVs/59PesMHqai7Je1M/RQ0SbQyHrlnKhSLSZy51PpwYD
# E3cnRNTnf+hZqPC/Lwum6fI0POz3A8eHqNJMQBk1RmppVLC4oVaO7KTVPeix3P0c
# 2PR3WlxUjG/voVA9/HYJaISfb8rbII01YBwCA8sgsKxYoA5AY8WYIsGyWfVVa88n
# q2x2zm8jLfR+cWojayL/ErhULSd+2DrZ8LaHlv1b0VysGMNNn3O3AamfV6peKOK5
# lDCCBrQwggScoAMCAQICEA3HrFcF/yGZLkBDIgw6SYYwDQYJKoZIhvcNAQELBQAw
# YjELMAkGA1UEBhMCVVMxFTATBgNVBAoTDERpZ2lDZXJ0IEluYzEZMBcGA1UECxMQ
# d3d3LmRpZ2ljZXJ0LmNvbTEhMB8GA1UEAxMYRGlnaUNlcnQgVHJ1c3RlZCBSb290
# IEc0MB4XDTI1MDUwNzAwMDAwMFoXDTM4MDExNDIzNTk1OVowaTELMAkGA1UEBhMC
# VVMxFzAVBgNVBAoTDkRpZ2lDZXJ0LCBJbmMuMUEwPwYDVQQDEzhEaWdpQ2VydCBU
# cnVzdGVkIEc0IFRpbWVTdGFtcGluZyBSU0E0MDk2IFNIQTI1NiAyMDI1IENBMTCC
# AiIwDQYJKoZIhvcNAQEBBQADggIPADCCAgoCggIBALR4MdMKmEFyvjxGwBysdduj
# Rmh0tFEXnU2tjQ2UtZmWgyxU7UNqEY81FzJsQqr5G7A6c+Gh/qm8Xi4aPCOo2N8S
# 9SLrC6Kbltqn7SWCWgzbNfiR+2fkHUiljNOqnIVD/gG3SYDEAd4dg2dDGpeZGKe+
# 42DFUF0mR/vtLa4+gKPsYfwEu7EEbkC9+0F2w4QJLVSTEG8yAR2CQWIM1iI5PHg6
# 2IVwxKSpO0XaF9DPfNBKS7Zazch8NF5vp7eaZ2CVNxpqumzTCNSOxm+SAWSuIr21
# Qomb+zzQWKhxKTVVgtmUPAW35xUUFREmDrMxSNlr/NsJyUXzdtFUUt4aS4CEeIY8
# y9IaaGBpPNXKFifinT7zL2gdFpBP9qh8SdLnEut/GcalNeJQ55IuwnKCgs+nrpuQ
# NfVmUB5KlCX3ZA4x5HHKS+rqBvKWxdCyQEEGcbLe1b8Aw4wJkhU1JrPsFfxW1gao
# u30yZ46t4Y9F20HHfIY4/6vHespYMQmUiote8ladjS/nJ0+k6MvqzfpzPDOy5y6g
# qztiT96Fv/9bH7mQyogxG9QEPHrPV6/7umw052AkyiLA6tQbZl1KhBtTasySkuJD
# psZGKdlsjg4u70EwgWbVRSX1Wd4+zoFpp4Ra+MlKM2baoD6x0VR4RjSpWM8o5a6D
# 8bpfm4CLKczsG7ZrIGNTAgMBAAGjggFdMIIBWTASBgNVHRMBAf8ECDAGAQH/AgEA
# MB0GA1UdDgQWBBTvb1NK6eQGfHrK4pBW9i/USezLTjAfBgNVHSMEGDAWgBTs1+OC
# 0nFdZEzfLmc/57qYrhwPTzAOBgNVHQ8BAf8EBAMCAYYwEwYDVR0lBAwwCgYIKwYB
# BQUHAwgwdwYIKwYBBQUHAQEEazBpMCQGCCsGAQUFBzABhhhodHRwOi8vb2NzcC5k
# aWdpY2VydC5jb20wQQYIKwYBBQUHMAKGNWh0dHA6Ly9jYWNlcnRzLmRpZ2ljZXJ0
# LmNvbS9EaWdpQ2VydFRydXN0ZWRSb290RzQuY3J0MEMGA1UdHwQ8MDowOKA2oDSG
# Mmh0dHA6Ly9jcmwzLmRpZ2ljZXJ0LmNvbS9EaWdpQ2VydFRydXN0ZWRSb290RzQu
# Y3JsMCAGA1UdIAQZMBcwCAYGZ4EMAQQCMAsGCWCGSAGG/WwHATANBgkqhkiG9w0B
# AQsFAAOCAgEAF877FoAc/gc9EXZxML2+C8i1NKZ/zdCHxYgaMH9Pw5tcBnPw6O6F
# TGNpoV2V4wzSUGvI9NAzaoQk97frPBtIj+ZLzdp+yXdhOP4hCFATuNT+ReOPK0mC
# efSG+tXqGpYZ3essBS3q8nL2UwM+NMvEuBd/2vmdYxDCvwzJv2sRUoKEfJ+nN57m
# QfQXwcAEGCvRR2qKtntujB71WPYAgwPyWLKu6RnaID/B0ba2H3LUiwDRAXx1Neq9
# ydOal95CHfmTnM4I+ZI2rVQfjXQA1WSjjf4J2a7jLzWGNqNX+DF0SQzHU0pTi4dB
# wp9nEC8EAqoxW6q17r0z0noDjs6+BFo+z7bKSBwZXTRNivYuve3L2oiKNqetRHdq
# fMTCW/NmKLJ9M+MtucVGyOxiDf06VXxyKkOirv6o02OoXN4bFzK0vlNMsvhlqgF2
# puE6FndlENSmE+9JGYxOGLS/D284NHNboDGcmWXfwXRy4kbu4QFhOm0xJuF2EZAO
# k5eCkhSxZON3rGlHqhpB/8MluDezooIs8CVnrpHMiD2wL40mm53+/j7tFaxYKIqL
# 0Q4ssd8xHZnIn/7GELH3IdvG2XlM9q7WP/UwgOkw/HQtyRN62JK4S1C8uw3PdBun
# vAZapsiI5YKdvlarEvf8EA+8hcpSM9LHJmyrxaFtoza2zNaQ9k+5t1wwggbtMIIE
# 1aADAgECAhAIT9wzT35FTtvDD4/5khg1MA0GCSqGSIb3DQEBCwUAMGkxCzAJBgNV
# BAYTAlVTMRcwFQYDVQQKEw5EaWdpQ2VydCwgSW5jLjFBMD8GA1UEAxM4RGlnaUNl
# cnQgVHJ1c3RlZCBHNCBUaW1lU3RhbXBpbmcgUlNBNDA5NiBTSEEyNTYgMjAyNSBD
# QTEwHhcNMjYwODA1MDAwMDAwWhcNMzcxMTA0MjM1OTU5WjBjMQswCQYDVQQGEwJV
# UzEXMBUGA1UEChMORGlnaUNlcnQsIEluYy4xOzA5BgNVBAMTMkRpZ2lDZXJ0IFNI
# QTI1NiBSU0E0MDk2IFRpbWVzdGFtcCBSZXNwb25kZXIgMjAyNiAxMIICIjANBgkq
# hkiG9w0BAQEFAAOCAg8AMIICCgKCAgEAtnum8sn+zUr41JtMZbP9OMYw+HwJDpG5
# xkIu/lqcfNYmMX81YmsUiHLbh9ykpeWBGKTLhYBrAN9Tdg/QEzG32XcObmgIblnr
# 0CoQ3WSAeDZ6nH6X6VkFyYkJw3QBJREwvm4UhLzSxmwPA7cFKRTEOMsmEEj6qJk/
# dqLEAL+oQYuOwE2UuiX1Vnul8YReIyWd4kgLn9gq6LNXM0UplkR6jL/QHxmb6fMo
# GBJYbnaUI7XD6cKDpekK2SVMld4iDbzeHDtOaaxldH5IxuNusQ69nd8/ZXEiB5Hb
# xj3RlK13cX1W4DlFXKdv/CEhM8Cj1vvlmvhNroyPdRGbbpBlgyf8Wdu5N6ByhFwU
# Rn0U6ozlPoxN22v+fviUhP+6DR547OZnpBMWDfei1f5sVGwiiW/KQTWOK97g+4RJ
# pPzPNV4VYMAwO2jM2Aty2QYPVmOQTJm0msuXnJrSbl2gf9JylpkJlWXqk1Q4LJsx
# z+TELoQCZIljbgvTJgoPU2R12ydv8i1UqL/adelA0y7U9Pmmtbze9Xx3rtajC5Sz
# Qd1jgfwAwsa90v9YcSPdmeoyoBBA/27cCL237l5DTYYPDLQ4ON3OLTGWnvRb6jDr
# f/T75gMRfUzSLCBQfBusm9+mSWRlC/Df6S/e9Q8i13CuhzOT2Jx+V/nlbXM4QoBw
# lUAhelwwJT0CAwEAAaOCAZUwggGRMAwGA1UdEwEB/wQCMAAwHQYDVR0OBBYEFBTJ
# Y4owLtRK+26U8+bjQH717M3iMB8GA1UdIwQYMBaAFO9vU0rp5AZ8esrikFb2L9RJ
# 7MtOMA4GA1UdDwEB/wQEAwIHgDAWBgNVHSUBAf8EDDAKBggrBgEFBQcDCDCBlQYI
# KwYBBQUHAQEEgYgwgYUwJAYIKwYBBQUHMAGGGGh0dHA6Ly9vY3NwLmRpZ2ljZXJ0
# LmNvbTBdBggrBgEFBQcwAoZRaHR0cDovL2NhY2VydHMuZGlnaWNlcnQuY29tL0Rp
# Z2lDZXJ0VHJ1c3RlZEc0VGltZVN0YW1waW5nUlNBNDA5NlNIQTI1NjIwMjVDQTEu
# Y3J0MF8GA1UdHwRYMFYwVKBSoFCGTmh0dHA6Ly9jcmwzLmRpZ2ljZXJ0LmNvbS9E
# aWdpQ2VydFRydXN0ZWRHNFRpbWVTdGFtcGluZ1JTQTQwOTZTSEEyNTYyMDI1Q0Ex
# LmNybDAgBgNVHSAEGTAXMAgGBmeBDAEEAjALBglghkgBhv1sBwEwDQYJKoZIhvcN
# AQELBQADggIBAI3FOmEenVIK35msCYB+fShAsWvSYvLBItoNdAgQ2jIqrGsVsluX
# MJU/+mRebBc52s6lbKAvOVPXaizmKkMLLflEEKDZQx4CkS2t8aHPjkXha3hYZ010
# htFa3dhNgmalH5vuWvh3tTCf4frTS7gPtGc4Z/xaPhQ2AB1mR8eEe/WbH0RWHvVI
# l6VwQ3+g5FKNfN2N/DWJkf13w2H+2GfqEfbd35Ww8CvoYBjLNIDTadcPWdgsjsiO
# aK/7EsKJgLjUNIVgvcaFOLLQ/GlrA+0ZHJoFUbOr5SJN8zykPspXIXlpDJY/gqFU
# ZRROeab9GVgmhbdOJcD/63RhxPahFUGbckRONqMe6DYAv6/mOG0pWd3cPStsdcS7
# buj5DyniwRY8yooMH6ptx5vpP/pZzBPBeZD2U4IsthyxB5Jaa8qrOkB5z160TXiM
# 5ADMspZ0TfD9MJoq0tFpFPssKRFhWeEDYPvcUuN7U7lvcdHl4ezQ3NT/7Ffs1sR1
# yh/LRbdZ3B3Vc6q2WmD8mDC0p9kzl2o73iVtS946IkEj7FkRsZGww1teYxERROC7
# 45xrtjvcw9ZyyUjHZWGRIpJeMNsPquCDf0fkyHtB+J4AiNZqCQk23rxh+KbpyMTN
# VKItJ5l92Svl20U9NbqMBOVYl1h54NEYLJq1/xHWFKPNK903zJZA9P2DMYIFMTCC
# BS0CAQEwVTBBMQswCQYDVQQGEwJDTjEPMA0GA1UECgwGd2poLXV4MSEwHwYDVQQD
# DBhMZVJvYm90IFRvb2xraXQgKHdqaC11eCkCEEia9dw+N9q6SPnHV9cRPw4wDQYJ
# YIZIAWUDBAIBBQCggYQwGAYKKwYBBAGCNwIBDDEKMAigAoAAoQKAADAZBgkqhkiG
# 9w0BCQMxDAYKKwYBBAGCNwIBBDAcBgorBgEEAYI3AgELMQ4wDAYKKwYBBAGCNwIB
# FTAvBgkqhkiG9w0BCQQxIgQgSJVpMvtFUcvfbgLqWrsEQ763jlUfRc7ibE06s+L8
# jIUwDQYJKoZIhvcNAQEBBQAEggEAP7n/dAv2/r1I8ki5UL4M9mX9rKMpZ/7A8uYg
# qR5KJA5nERRFTg8ks5WCeNdTyJtFJ+R9lk7agw6iHraAyBeiN4gq9mZnvLM5Fnc1
# JfzLtvjJ5u3kTv27TDHVYSIKHfLObYcxZPqyX7HYRIlZxnJScxUkW/OLdowsZ5SC
# sacLt35dK8bXG6zb3sHUb3uupI6yKkDHY1fjcfsiWEMFfftal0WGUHPB3VaKAJuZ
# /GRbvuCYpDprErLY5S1+eXMuEePNOpWQpZSXdjCxeKPHMgXq/35r1gexNmvbEkZM
# Oqppn3a1PKx0mMD+jjOvYOAPZusjkvgWSpJPIeRRMzViqVy3SqGCAyYwggMiBgkq
# hkiG9w0BCQYxggMTMIIDDwIBATB9MGkxCzAJBgNVBAYTAlVTMRcwFQYDVQQKEw5E
# aWdpQ2VydCwgSW5jLjFBMD8GA1UEAxM4RGlnaUNlcnQgVHJ1c3RlZCBHNCBUaW1l
# U3RhbXBpbmcgUlNBNDA5NiBTSEEyNTYgMjAyNSBDQTECEAhP3DNPfkVO28MPj/mS
# GDUwDQYJYIZIAWUDBAIBBQCgaTAYBgkqhkiG9w0BCQMxCwYJKoZIhvcNAQcBMBwG
# CSqGSIb3DQEJBTEPFw0yNjEyMDEwNDQ1NTlaMC8GCSqGSIb3DQEJBDEiBCACpzwM
# u8SbSR+wFIX/bIhztB2buXVDjMMDgt2QG5q/+zANBgkqhkiG9w0BAQEFAASCAgCC
# 1FVmsAB2Z64a15j1iZNn52v6VLllAjNLuZ6WdXKmmYbgBcTuypa8VXVb2t5oTbCG
# ak/TpPs6mlMLZE+UlA8InyyTeMZByJdfJHz1gBepNVIKs/oSW3PCUyAwYfrQlEAB
# /hV+VgsT/Jjgf5vRBPKw2xe+JLdXeXK24v3H9w7R4SRQkjsyt2OuXEoewltQCMWw
# No6XFERWWyCIerLAA1C9QyfKpM2hm5W5QN4WBnPWygLPuCHdmmeZPxllxosbeTVL
# wsqdX/YsQvIFw+BxizGDyhuLnV9gXSHclpnpF8N4YOWGGdLtNMkN9fIkDu224kJ3
# TMlAsXmv1kSbGLXi0E+eyjYloKI7/XQv2euNAq4uharfll7dsM3tl8hWGS2fuUS7
# liD3Hui6TA/KoRy9XjihhEQQn/yiRCymeOmM8nEwGKfWiS2buiITPNi0ghEmBLdx
# xe44ObKAZbGQcWvf7tFhaxYYkuWkRtTzck3qov0kQm6bIu79fHH72uEu1jprMb1T
# Mv/YYUslD2gcGAoBULveNpmI2Wg+Fj2XarkEQZJiFIILSWGxltiXpM/F7ZHaFRhp
# sH6yrADaJwUilBA7DZ14h7FxtcZyNqdysF8n/Wbe00iGqDpXJzqyHDaLVt+vs9SZ
# Iiln6zf5n3RhWS7P0e5sppBt2+qnlqA7tedHrrmAew==
# SIG # End signature block
