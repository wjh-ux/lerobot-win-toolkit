# 代码签名（发布者签名）

Windows 弹「无法验证发布者。你确定要运行此软件吗？」是因为文件**没有受信任的
Authenticode 签名**，不是程序本身有问题。

## 先说结论

| 文件类型 | 能不能签名 | 说明 |
|---|---|---|
| `.ps1` | ✅ 能 | `Set-AuthenticodeSignature`，签完右键属性有「数字签名」页 |
| `.exe` / `.dll` / `.msi` | ✅ 能 | `signtool.exe`（Windows SDK） |
| `.bat` / `.cmd` | ❌ **不能** | 批处理没有 Authenticode 格式，签了也没用 |
| `.zip` | ❌ 不能 | 只能签里面的文件 |

所以 `lerobot-gui.bat` 这个「无法验证发布者」是**没法通过签名消掉**的——
要么改用 `.ps1` 或打包成 `.exe` 启动，要么让用户自己信任证书。

## 两种证书

### 1. 自签名证书（免费，只在本机有效）

```powershell
# 生成证书 + 导出公钥 + 签所有 .ps1
.\tools\sign-release.ps1 -SelfSigned -CerPath .\signing\lerobot-toolkit-selfsigned.cer

# 把这台机器设为信任（只需一次）
.\signing\trust-selfsigned.ps1
```

- 本机安装证书后：发布者显示 `LeRobot Toolkit (wjh-ux)`，不再警告；
- 其它电脑：仍然提示未知发布者，除非他们也安装了
  `signing\lerobot-toolkit-selfsigned.cer`；
- 这不是「假签名」，只是信任链仅限本机——自签名证书本来就是这么工作的。

### 2. 受信任的证书（要买）

- **OV 代码签名证书**：约 ¥1000–3000/年，需要企业/个人实名材料，
  签完即显示发布者；但 SmartScreen 信誉要慢慢积累。
- **EV 代码签名证书**：约 ¥3000–6000/年，需要硬件令牌/U 盾，
  SmartScreen **立刻**信任，适合正式分发。

买完证书后：

```powershell
# 证书在 U 盾/文件里，先导入 CurrentUser\My，然后：
.\tools\sign-release.ps1 -Thumbprint <证书指纹>
```

## 签完怎么验证

```powershell
Get-AuthenticodeSignature .\app\run-gui.ps1 | Format-List Status, SignerCertificate
```

`Status` 显示 `Valid` 即成功；`UnknownError` 常见于自签名证书未装信任根。

## 让 .bat 不再弹窗的几个办法

1. **改用 PowerShell 启动**：右键 `app\run-gui.ps1` →「使用 PowerShell 运行」，
   第一次可能被 ExecutionPolicy 拦，用
   `powershell -ExecutionPolicy Bypass -File app\run-gui.ps1`；
2. **打包成 .exe**：用 PyInstaller 把 `app\main.py` 打成 `LeRobotToolkit.exe`，
   再用证书签这个 exe（这是最接近「正规软件」的形态）；
3. **本机信任自签名证书**：`.\signing\trust-selfsigned.ps1`，
   然后对 `.ps1` 启动器执行，警告会消失；
4. **下载后解除锁定**（SmartScreen 的 MOTW 标记）：
   ```powershell
   Unblock-File .\lerobot-win-toolkit-*.zip
   Expand-Archive ...   # 解压后再 Unblock-File 递归一次
   ```

> 说明：仓库里的 `.ps1` 签名只保证「文件没被改过」，不改变证书信任链；
> 换台没有装这张证书的电脑，SmartScreen 依旧会提示。
