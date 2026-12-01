#requires -Version 5.1
<#
.SYNOPSIS
    给仓库里的 PowerShell 脚本做 Authenticode 签名。

.DESCRIPTION
    Windows 的 SmartScreen「无法验证发布者」指的是文件没有受信任的代码签名。
    .bat 文件本身不支持 Authenticode 签名，能签的是 .ps1 / .exe / .dll / .msi。

    两种用法：
    1) 已有代码签名证书（OV/EV，买了的）：
         .\tools\sign-release.ps1 -Thumbprint <证书指纹>
    2) 没有证书，先用自签名证书跑通流程：
         .\tools\sign-release.ps1 -SelfSigned -CerPath .\signing\lerobot-toolkit-selfsigned.cer
       自签名证书只在本机安装「受信任根」之后才被信任（见 signing\trust-selfsigned.ps1），
       换台电脑仍会提示未知发布者——这是证书信任链决定的，不是脚本的问题。

.PARAMETER Thumbprint
    证书指纹（Cert:\CurrentUser\My 里的代码签名证书）。

.PARAMETER SelfSigned
    现场生成一张自签名代码签名证书（3 年有效，可导出）。

.PARAMETER CerPath
    -SelfSigned 时把公钥证书导出到这里，方便分发给别人安装。

.PARAMETER TimestampUrl
    时间戳服务器；传空字符串则不签时间戳。
#>
[CmdletBinding()]
param(
    [string]$Thumbprint = "",
    [switch]$SelfSigned,
    [string]$Subject = "CN=LeRobot Toolkit (wjh-ux), O=wjh-ux, C=CN",
    [string]$CerPath = "",
    [int]$Years = 3,
    [string]$TimestampUrl = "http://timestamp.digicert.com",
    [string]$Root = ""
)

$ErrorActionPreference = "Stop"
if (-not $Root) {
    $Root = Split-Path -Parent $PSScriptRoot
}

function Get-SigningCert {
    if ($Thumbprint) {
        $found = Get-ChildItem Cert:\CurrentUser\My |
            Where-Object { $_.Thumbprint -eq $Thumbprint } |
            Select-Object -First 1
        if (-not $found) { throw "找不到指纹 $Thumbprint 的证书，先导入到 Cert:\CurrentUser\My" }
        return $found
    }
    if ($SelfSigned) {
        $cert = New-SelfSignedCertificate `
            -Type CodeSigningCert `
            -Subject $Subject `
            -CertStoreLocation Cert:\CurrentUser\My `
            -KeyUsage DigitalSignature `
            -KeyExportPolicy Exportable `
            -NotAfter (Get-Date).AddYears([Math]::Max(1, $Years))
        if ($CerPath) {
            $dir = Split-Path -Parent $CerPath
            if ($dir -and -not (Test-Path $dir)) { New-Item -ItemType Directory -Path $dir | Out-Null }
            Export-Certificate -Cert $cert -FilePath $CerPath -Type CERT | Out-Null
            Write-Host "公钥证书已导出: $CerPath"
        }
        return $cert
    }
    throw "请指定 -Thumbprint（已有证书）或 -SelfSigned（生成自签名证书）"
}

$cert = Get-SigningCert
Write-Host ("签名证书: {0}" -f $cert.Subject)
Write-Host ("指纹    : {0}" -f $cert.Thumbprint)
Write-Host ""

$files = Get-ChildItem -Path $Root -Recurse -Include *.ps1 -File |
    Where-Object { $_.FullName -notmatch '\\\.venv\\|\\\.git\\|\\node_modules\\' }

if (-not $files) { throw "在 $Root 下没找到 .ps1" }

$ok = 0
$failed = 0
foreach ($f in $files) {
    try {
        $params = @{
            FilePath        = $f.FullName
            Certificate     = $cert
            HashAlgorithm   = "SHA256"
            ErrorAction     = "Stop"
        }
        if ($TimestampUrl) { $params.TimestampServer = $TimestampUrl }
        $sig = Set-AuthenticodeSignature @params
        if ($sig.Status -eq "Valid" -or $sig.Status -eq "UnknownError") {
            Write-Host ("[OK]   {0,-58} {1}" -f $f.Name, $sig.Status)
            $ok++
        } else {
            Write-Host ("[WARN] {0,-58} {1}" -f $f.Name, $sig.Status)
            $ok++
        }
    } catch {
        Write-Host ("[FAIL] {0,-58} {1}" -f $f.Name, $_.Exception.Message)
        $failed++
    }
}

Write-Host ""
Write-Host ("完成: 签名 {0} 个，失败 {1} 个" -f $ok, $failed)
Write-Host "注意: .bat 不支持 Authenticode 签名；要消掉 SmartScreen 提示，"
Write-Host "      要么用受信任的 OV/EV 证书签 .exe/.ps1，要么在本机信任自签名证书。"
if ($failed -gt 0) { exit 1 }

# SIG # Begin signature block
# MIIcawYJKoZIhvcNAQcCoIIcXDCCHFgCAQExDzANBglghkgBZQMEAgEFADB5Bgor
# BgEEAYI3AgEEoGswaTA0BgorBgEEAYI3AgEeMCYCAwEAAAQQH8w7YFlLCE63JNLG
# KX7zUQIBAAIBAAIBAAIBAAIBADAxMA0GCWCGSAFlAwQCAQUABCAb1swZnpsQdfUJ
# CJ5tfIrCfnVoKe3fvqvO6FG6BRNBvqCCFpAwggNSMIICOqADAgECAhBImvXcPjfa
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
# FTAvBgkqhkiG9w0BCQQxIgQghqHnNMRYcL+sUNIlE5vXnICrlmOqmpee43c1rnDn
# rEMwDQYJKoZIhvcNAQEBBQAEggEAjQY7inCr3Zv/wb8JGh8U2U1/axv6Q/xCaK0j
# fgpkmVTCe3irKq1y9zJYxL8JgCqJbYT5Zxvcy4yL8lIK3x9ctpp47ItmNnq7FS+d
# +4L+CF/Xieb3J6O8aE5x8Z1+fAaEoz2RkS+yvFA7A6xic2spB1wpuOW8x69+a56b
# 9u0Nu5jPGl1WvMhCYv4F+vggZbaGV1M2qYspszCm8m+WWRfcFkkhojwxo3zOxO5b
# rgxf9ZtLQPGjGVgGV1JKAB0N/dsoGaeJRyLXKIWWusJ+AZ1g9/dt20CKtci0abKK
# UEj36KUjVsAGvhxv8Jds/cBeu7el/0pPMRXoBbpBtjgCUk2mKKGCAyYwggMiBgkq
# hkiG9w0BCQYxggMTMIIDDwIBATB9MGkxCzAJBgNVBAYTAlVTMRcwFQYDVQQKEw5E
# aWdpQ2VydCwgSW5jLjFBMD8GA1UEAxM4RGlnaUNlcnQgVHJ1c3RlZCBHNCBUaW1l
# U3RhbXBpbmcgUlNBNDA5NiBTSEEyNTYgMjAyNSBDQTECEAhP3DNPfkVO28MPj/mS
# GDUwDQYJYIZIAWUDBAIBBQCgaTAYBgkqhkiG9w0BCQMxCwYJKoZIhvcNAQcBMBwG
# CSqGSIb3DQEJBTEPFw0yNjEyMDEwNDQ1NThaMC8GCSqGSIb3DQEJBDEiBCCww1Rz
# qDrb75FiYSn8hnHE8xF0G0OjGe0YMozKEegn9zANBgkqhkiG9w0BAQEFAASCAgBa
# KAXOnNimlLYa3ZtMv34aJDfUoit3CY8YceYGtfFdBLXgSe6QyCr3PfgfR58uQbc/
# IDB524U7zDm3mHq2M1fT+jYid5SXpugq2LjgLeqBaIQ0/s/2vdzo1ZrwDKhEjkIk
# TzA8/O06c839IbZ7qJofQL49RDGTBEDEyH3QAoYM/ZXN/TL0NQHID2ToYR3d9Jdq
# ZepTpsklYI/SfPtuBmIZNlJu/FJhlRmREAiAFVi/dIBHHC7TO5FKGgW6Yokjrfj7
# 8em+Jt2PFCrbZalrJ3DzzwWdZlWlEeobb25aw/WZG1+4QTyN6N0KscBTY5puLCN7
# 1XnAyF38PED7qC7ykQapVXEfHzfiokclbh3o9DQrnN1MsGVBW72xrys7zZZ3IhW+
# rMhhEVh5X4TfU1RZdVHUfV8GN5cKgKt7xBedMB8K6p6sOx3cTNJqdA8XRf23kfbP
# jY8XFdy88EWAvrZymdbCI26xlW4SnOlOMA3654YGfLdOidulguSNfDzRn6bYk/Uc
# RyWdYo58H2rC23W6lupmuIAkO2W38Vosy7OPRue/Nkmetxmav41sqoGgZNINdbnr
# N9ulgx7ZQnr6wg1gyV3ZCgx/Pn+6iYlYf3kkPRLDD29q2RDy/2t5uUBzPo2PGag7
# ifiac9k/vGCVpdYl+8YmkqkqohxqbjRCANA5qgDvLQ==
# SIG # End signature block
