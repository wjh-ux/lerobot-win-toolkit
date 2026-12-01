#requires -Version 5.1
<#
.SYNOPSIS
    编译并签名 LeRobotToolkit.exe 启动器。

.DESCRIPTION
    用 .NET Framework 自带的 csc.exe 把一个几十行的 C# 启动器编译成 GUI 程序：
    - 有 app\.venv 时直接起 pythonw，不闪控制台；
    - 没有 venv 时调用 app\run-gui.ps1 完成首次安装；
    - 参数原样传给 main.py（例如 --page=settings）。

.PARAMETER Thumbprint
    用来签名的证书指纹（已在 Cert:\CurrentUser\My）。
.PARAMETER SelfSigned
    没有证书时生成一张自签名证书再签。
#>
[CmdletBinding()]
param(
    [string]$OutDir = "",
    [string]$Thumbprint = "",
    [switch]$SelfSigned,
    [string]$CerPath = "",
    [int]$Years = 3,
    [string]$TimestampUrl = "http://timestamp.digicert.com"
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
if (-not $OutDir) { $OutDir = $root }  # 放仓库根目录，和 app/ 同级（zip 里也是这个布局）
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null

$csc = @(
    (Join-Path $env:WINDIR "Microsoft.NET\Framework64\v4.0.30319\csc.exe"),
    (Join-Path $env:WINDIR "Microsoft.NET\Framework\v4.0.30319\csc.exe")
) | Where-Object { Test-Path $_ } | Select-Object -First 1

if (-not $csc) { throw "找不到 csc.exe（需要 .NET Framework 4.x）" }

$exe = Join-Path $OutDir "LeRobotToolkit.exe"
$icon = Join-Path $root "app\icon.ico"
$source = Join-Path $PSScriptRoot "launcher\Launcher.cs"

$cscArgs = @(
    "/nologo",
    "/target:winexe",
    "/platform:anycpu",
    "/optimize+",
    "/out:$exe",
    $source,
    "/reference:System.Windows.Forms.dll"
)
if (Test-Path $icon) { $cscArgs = @("/win32icon:$icon") + $cscArgs }

Write-Host "编译: $exe"
& $csc $cscArgs
if ($LASTEXITCODE -ne 0) { throw "编译失败（csc 退出码 $LASTEXITCODE）" }
Write-Host ("产物: {0} ({1:N0} 字节)" -f $exe, (Get-Item $exe).Length)

$cert = $null
if ($Thumbprint) {
    $cert = Get-ChildItem Cert:\CurrentUser\My |
        Where-Object { $_.Thumbprint -eq $Thumbprint } |
        Select-Object -First 1
    if (-not $cert) { throw "找不到证书 $Thumbprint" }
} elseif ($SelfSigned) {
    $cert = New-SelfSignedCertificate `
        -Type CodeSigningCert `
        -Subject "CN=LeRobot Toolkit (wjh-ux), O=wjh-ux, C=CN" `
        -CertStoreLocation Cert:\CurrentUser\My `
        -KeyUsage DigitalSignature `
        -KeyExportPolicy Exportable `
        -NotAfter (Get-Date).AddYears([Math]::Max(1, $Years))
    if ($CerPath) {
        $dir = Split-Path -Parent $CerPath
        if ($dir -and -not (Test-Path $dir)) { New-Item -ItemType Directory -Path $dir | Out-Null }
        Export-Certificate -Cert $cert -FilePath $CerPath -Type CERT | Out-Null
        Write-Host "公钥证书: $CerPath"
    }
}

if ($cert) {
    $params = @{
        FilePath      = $exe
        Certificate   = $cert
        HashAlgorithm = "SHA256"
    }
    if ($TimestampUrl) { $params.TimestampServer = $TimestampUrl }
    $sig = Set-AuthenticodeSignature @params
    Write-Host ("签名: {0} / {1}" -f $sig.Status, $cert.Subject)
    Get-AuthenticodeSignature $exe | Format-List Status, StatusMessage, SignerCertificate
} else {
    Write-Host "未签名（没给 -Thumbprint 或 -SelfSigned）"
}
