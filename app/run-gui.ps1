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

# SIG # Begin signature block
# MIIcawYJKoZIhvcNAQcCoIIcXDCCHFgCAQExDzANBglghkgBZQMEAgEFADB5Bgor
# BgEEAYI3AgEEoGswaTA0BgorBgEEAYI3AgEeMCYCAwEAAAQQH8w7YFlLCE63JNLG
# KX7zUQIBAAIBAAIBAAIBAAIBADAxMA0GCWCGSAFlAwQCAQUABCDM5Ety6UsQrJEB
# 4P+7w/Faqb6Vh2QHAOod2NhhQkgHFqCCFpAwggNSMIICOqADAgECAhBImvXcPjfa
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
# FTAvBgkqhkiG9w0BCQQxIgQgfc3Blm+AZa92zVvDcA3dlIL98500wCUlooMsCC0Y
# jnkwDQYJKoZIhvcNAQEBBQAEggEAK0X7zA4u7lW6jGw/b/PKcqvNakR3Osokav4v
# iyjZMM6EilsjEZUyPgEpOyFNAOL79ONV5ouNlmFTPOsjSxWPFo3xm35E+LAJG/vT
# 7pX6zC0V9lhXRq+4/AvXL4PvchSwNum4+FZd+YM430ebOaL9Ya5AoAhQ+6WxpNAf
# 8ZatfECpUfeXcXa8NKdOJ6VrLcU/7hWWTakzn6FCD+NhbD0NfL7sEfHjDsU5EUo3
# XLYlLj8aveRB4IxsecDr+i5+xYPQE9V6CJhTFX4vrpfzkJ99utiSOhrSOyugkZp+
# Dm6BRLokLC/pcdqhxLbok6NB6YPqbl79/SxKY9iGhJDb+zZ+L6GCAyYwggMiBgkq
# hkiG9w0BCQYxggMTMIIDDwIBATB9MGkxCzAJBgNVBAYTAlVTMRcwFQYDVQQKEw5E
# aWdpQ2VydCwgSW5jLjFBMD8GA1UEAxM4RGlnaUNlcnQgVHJ1c3RlZCBHNCBUaW1l
# U3RhbXBpbmcgUlNBNDA5NiBTSEEyNTYgMjAyNSBDQTECEAhP3DNPfkVO28MPj/mS
# GDUwDQYJYIZIAWUDBAIBBQCgaTAYBgkqhkiG9w0BCQMxCwYJKoZIhvcNAQcBMBwG
# CSqGSIb3DQEJBTEPFw0yNjEyMDEwNDQ1NTdaMC8GCSqGSIb3DQEJBDEiBCAQqPXS
# sQfvYAcpw9z+d6s4rMufgWl3sMHsErnPW0UkUTANBgkqhkiG9w0BAQEFAASCAgBP
# 7pdGx0OcEpc6Mh/1X51IqK0vynd70nMX1ZjUaMSheWBTJeCWl4N6+ur4hLy1qwyK
# JJxliHuwenYap7QhK1PciQIrfOj26/1JXrtgqKEVLbzVjlu1PLL6tr9TwFrQbFpy
# iiUMlXtvM1PVUXdk1PtWp4DF/5CAXZNx/Y6UxZOFEneHl6hNgj95cqyrNq5EsshH
# NblyhyVVRmZYwW8aBi5kfWspR2NES5ycmvM4AHGsebySLlKR8Vf8Cg1X2DReR8iA
# 69duDI9jhzfAIsp1VmqTa+L/SHPd10reEcJuWyOc5kWD++j3bL88at4APYFOg73S
# /QvHG8CqNtM2J9CyRuGhxOWIj1S3W6Dkg6sHLZtMJ9uVCyg8rB9pJgZU5dl2Xc3G
# EHzVITIr2PGTOskKQHxBwjOz0Fj8HRimC2eRBE+xH8dGdIE2WgsYPHBjMDCh1xYk
# fEl85Fq4xtMm67dUhyvuyDTUwi/xOO5/BZVEYv2eyJODi9MiX7sxZs35CDhTIaYb
# F75uJ0zb3CxtjMR6bUckJJOMINnm75AdWIdj7KAr1muFbehIGks5kTwK/m2oJPSN
# 6huTmAAFGPE7h64UrtxfE248lai7HMIe321BgWcxgono7MMEkB3gdIw1X+rHQ75a
# cavBlfkC+cQ9aTBolV5z9id3Lgq+XbBCJm47GB1oBA==
# SIG # End signature block
