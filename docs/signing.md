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

## 常见问题：`.ps1` 仍然提示「未知发布者」

截图里这种提示（「你要打开此文件吗？发布商：未知发布者」）通常不是签名失败，
而是下面两件事之一：

### 1. 这台电脑还没信任自签名证书

签名是有了，但证书链到不了受信任根。任选一种安装：

**方式 A（推荐，图形界面）**

1. 双击 `signing\lerobot-toolkit-selfsigned.cer`；
2. 点「安装证书」→ 存储位置选「当前用户」→ 下一步；
3. 选「将所有的证书都放入下列存储」→ 浏览 → **受信任的根证书颁发机构** → 确定；
4. 完成。

**方式 B（命令行，不用点脚本）**

```cmd
certutil -addstore -user Root signing\lerobot-toolkit-selfsigned.cer
```

装好后重新右键查看 `run-gui.ps1` 属性 → 数字签名，发布者应显示
`LeRobot Toolkit (wjh-ux)`。

### 2. 文件还带着「来自 Internet」的标记（MOTW）

从 zip 解压出来的文件会带 Mark-of-the-Web，Windows 即使签名有效也会问
「你要打开此文件吗」。解除方法：

```powershell
cd <解压目录>
Get-ChildItem -Recurse -File | Unblock-File
```

或者右键文件 → 属性 → 底部勾选「解除锁定」→ 确定。

> 注意：`Get-ChildItem -Recurse | Unblock-File` 要在解压后的目录里执行，
> 别在下载目录直接把 zip 本身当目标。

## 启动器 exe（推荐）

仓库根目录的 `LeRobotToolkit.exe` 是用 .NET Framework `csc.exe` 编出来的小启动器：

- 有 `app\.venv` 时直接起 `pythonw app\main.py`（不闪控制台）；
- 首次运行没有 venv 时，调用 `app\run-gui.ps1` 完成安装；
- 参数透传，例如 `LeRobotToolkit.exe --page=settings`。

重新编译 + 签名：

```powershell
.\tools\build-exe.ps1 -Thumbprint <证书指纹>
# 没有证书时：
.\tools\build-exe.ps1 -SelfSigned -CerPath .\signing\lerobot-toolkit-selfsigned.cer
```

和 `.bat` 的区别：`.exe` 是 PE 文件，**可以**做 Authenticode 签名；
装好自签名证书后，双击 exe 不会再提示「未知发布者」。

## 证书有效期

- **公共 CA（Certum/OV/EV）**：受 CA/B Forum 规则限制，单张代码签名证书最长 **3 年**，
  没有「永久证书」；通常按 1 年卖，可以一次买 2–3 年。
- **自签名证书**：想签多久签多久，`-Years 10` 就是 10 年——但只在本机（或装了这张
  证书的机器）受信任。
- **时间戳才是关键**：签名时带 `TimestampServer`（本仓库默认 DigiCert），
  证书过期后**已签名的文件依然有效**，不需要重签；只有「证书过期后再签新版本」
  才需要续费/换证书。

> 结论：公开分发不必追求长期证书，按年续 + 每次都打时间戳即可；
> 自己用可以生成一张 10 年自签名证书，省去反复安装。

## SmartScreen 拦截 exe（Windows 已保护你的电脑）

自签名证书不在微软的公共信任列表里，所以**全新电脑第一次双击 exe** 仍可能被
SmartScreen 拦，这是 reputation（信誉）机制，不是签名格式错误。

按顺序试：

### 1. 解除「来自 Internet」标记

```powershell
cd <解压目录>
Unblock-File .\LeRobotToolkit.exe
Get-ChildItem -Recurse -File | Unblock-File
```

### 2. 证书装到两个位置

不只是「受信任的根」，发布者证书要进「受信任的发布者」：

```cmd
certutil -addstore -user Root signing\lerobot-toolkit-selfsigned.cer
certutil -addstore -user TrustedPublisher signing\lerobot-toolkit-selfsigned.cer
```

或者双击 cer → 安装证书 → 当前用户 →
「将所有的证书放入下列存储」→ 分别选 **受信任的根证书颁发机构** 和 **受信任的发布者**。

### 3. 绕过 ShellExecute 启动（最稳）

SmartScreen 只在「资源管理器双击 / ShellExecute」时介入；
在 PowerShell 里直接执行 exe 走的是 CreateProcess，不会被拦：

```powershell
.\LeRobotToolkit.exe
```

### 4. 仍然拦的话

点「更多信息」→「仍要运行」（只对这一次有效）。

### 5. 面向公众分发

以上都只能解决自己/同事的机器。让陌生人第一次双击就不拦，只能买
OV/EV 证书 + 积累下载信誉（EV 立即信任），见上面「两种证书」。

## 启动器自动检测 / 安装证书

`LeRobotToolkit.exe` 启动时会：

1. 读取 `signing\lerobot-toolkit-selfsigned.cer`；
2. 检查证书是否**已过期/未生效**、本机**受信任的根**和**受信任的发布者**里
   是否已经有同一张证书（按指纹比对）；
3. 缺一个就弹窗询问「是否安装」，点是后：
   - 先用 .NET `X509Store` 写入两个存储；
   - 失败再退回 `certutil -addstore -user`；
   - Windows 会弹一次安全确认，点「是」即可；
4. 安装失败也不拦启动，只提示手动双击 `.cer` 安装；
5. 顺带删掉自己身上的 `Zone.Identifier`（解除「来自 Internet」标记）。

> 一次性的 Windows 安全确认绕不过去——把根证书装进用户存储必须由用户点确认；
> 除非企业用组策略/管理员预先下发证书。
