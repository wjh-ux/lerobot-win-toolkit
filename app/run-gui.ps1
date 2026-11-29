# LeRobot GUI launcher (ASCII only: CMD/PowerShell 5.1 在非 UTF-8 代码页下会乱码)
#
# 首次运行会创建 app\.venv 并安装 PySide6（国内镜像优先），之后直接启动。
# 用法：
#   powershell -ExecutionPolicy Bypass -File .\app\run-gui.ps1
#   powershell -ExecutionPolicy Bypass -File .\app\run-gui.ps1 --page=install
#   powershell -ExecutionPolicy Bypass -File .\app\run-gui.ps1 -Check     # 只检查依赖

param(
    [switch]$Check,
    [Parameter(ValueFromRemainingArguments = $true)]
    [string[]]$RunArgs
)

$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$venv = Join-Path $here '.venv'
$py = Join-Path $venv 'Scripts\python.exe'
$req = Join-Path $here 'requirements.txt'

function Write-Step($text) { Write-Host ("  " + $text) -ForegroundColor Cyan }

function Find-BasePython {
    $c = Get-Command python -ErrorAction SilentlyContinue
    if ($c) { return $c.Source }
    $c = Get-Command py -ErrorAction SilentlyContinue
    if ($c) {
        try {
            $v = & py -3 -c "import sys;print(sys.executable)" 2>$null
            if ($LASTEXITCODE -eq 0 -and $v) { return $v.Trim() }
        } catch { }
    }
    return $null
}

if (-not (Test-Path -LiteralPath $py)) {
    Write-Step '首次运行：创建 app\.venv ...'
    $base = Find-BasePython
    if (-not $base) {
        Write-Host '  找不到 Python。请先安装 Python 3.11+（python.org），再重试。' -ForegroundColor Red
        exit 1
    }
    & $base -m venv $venv
    if ($LASTEXITCODE -ne 0) { Write-Host '  创建 venv 失败' -ForegroundColor Red; exit 1 }
    Write-Step '安装 PySide6（镜像依次尝试：阿里云 -> 清华 -> 官方）'
    & $py -m pip install --upgrade pip --disable-pip-version-check | Out-Null
    $installed = $false
    foreach ($index in @(
            'https://mirrors.aliyun.com/pypi/simple',
            'https://mirrors.tuna.tsinghua.edu.cn/pypi/web/simple',
            'https://pypi.org/simple')) {
        Write-Step ("pip -i " + $index)
        & $py -m pip install -r $req --disable-pip-version-check --no-warn-script-location -i $index
        if ($LASTEXITCODE -eq 0) { $installed = $true; break }
    }
    if (-not $installed) {
        Write-Host '  PySide6 安装失败，检查网络后重试。' -ForegroundColor Red
        exit 1
    }
}

if ($Check) {
    & $py -c "import PySide6, sys; print('PySide6', PySide6.__version__, '|', sys.version.split()[0])"
    exit $LASTEXITCODE
}

$main = Join-Path $here 'main.py'
$pyw = Join-Path $venv 'Scripts\pythonw.exe'
if (Test-Path -LiteralPath $pyw) {
    # pythonw：不弹控制台，双击 bat 后窗口直接出现。
    # 注意：$RunArgs 在没有剩余参数时是 $null，直接 @($main) + $RunArgs 会得到一个
    # 含 $null 元素的数组，Start-Process -ArgumentList 会因此报参数验证失败。
    $argList = @($main)
    if ($null -ne $RunArgs) {
        foreach ($a in $RunArgs) {
            if ($null -ne $a -and "$a".Length -gt 0) { $argList += [string]$a }
        }
    }
    Start-Process -FilePath $pyw -ArgumentList $argList -WorkingDirectory $here
    exit 0
}
if ($null -ne $RunArgs) {
    & $py $main @RunArgs
} else {
    & $py $main
}
exit $LASTEXITCODE
