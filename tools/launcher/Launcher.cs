using System;
using System.Diagnostics;
using System.IO;
using System.Security.Cryptography.X509Certificates;
using System.Text;
using System.Windows.Forms;

internal static class Program
{
    [STAThread]
    private static void Main(string[] args)
    {
        string baseDir = AppDomain.CurrentDomain.BaseDirectory;

        UnblockSelf();
        EnsurePublisherCertificate(baseDir);

        string appDir = Path.Combine(baseDir, "app");
        string pyw = Path.Combine(appDir, Path.Combine(".venv", Path.Combine("Scripts", "pythonw.exe")));
        string mainPy = Path.Combine(appDir, "main.py");
        string ps1 = Path.Combine(appDir, "run-gui.ps1");

        try
        {
            // 已装好 venv：直接起 pythonw，不闪控制台
            if (File.Exists(pyw) && File.Exists(mainPy))
            {
                var psi = new ProcessStartInfo();
                psi.FileName = pyw;
                psi.WorkingDirectory = appDir;
                psi.UseShellExecute = false;
                psi.CreateNoWindow = true;
                psi.Arguments = Quote(mainPy) + ExtraArgs(args);
                Process.Start(psi);
                return;
            }

            // 首次运行：交给 run-gui.ps1 建 venv、装依赖、启动
            if (File.Exists(ps1))
            {
                var psi = new ProcessStartInfo();
                psi.FileName = "powershell.exe";
                psi.WorkingDirectory = appDir;
                psi.UseShellExecute = false;
                psi.CreateNoWindow = true;
                psi.Arguments = "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "
                    + Quote(ps1) + ExtraArgs(args);
                Process.Start(psi);
                return;
            }

            MessageBox.Show(
                "找不到 app\\main.py 或 app\\run-gui.ps1。\n请把 LeRobotToolkit.exe 放在解压目录根下（和 app 文件夹同级）。",
                "LeRobot 工具箱",
                MessageBoxButtons.OK,
                MessageBoxIcon.Error);
        }
        catch (Exception ex)
        {
            MessageBox.Show(
                "启动失败：" + ex.Message,
                "LeRobot 工具箱",
                MessageBoxButtons.OK,
                MessageBoxIcon.Error);
        }
    }

    /// <summary>
    /// 检测本机是否已信任 signing\lerobot-toolkit-selfsigned.cer；
    /// 没有、或证书过期/未生效时，询问用户并自动安装到
    /// 「受信任的根」和「受信任的发布者」。
    /// </summary>
    private static void EnsurePublisherCertificate(string baseDir)
    {
        string cerPath = Path.Combine(baseDir, Path.Combine("signing", "lerobot-toolkit-selfsigned.cer"));
        if (!File.Exists(cerPath))
        {
            return;
        }

        X509Certificate2 cert;
        try
        {
            cert = new X509Certificate2(cerPath);
        }
        catch
        {
            return; // 证书文件损坏，不拦启动
        }

        DateTime now = DateTime.Now;
        bool expired = now < cert.NotBefore || now > cert.NotAfter;
        bool trusted = InStore(cert.Thumbprint, StoreName.Root)
            && InStore(cert.Thumbprint, StoreName.TrustedPublisher);

        if (trusted && !expired)
        {
            return;
        }

        string reason = expired
            ? "发布者证书已过期或尚未生效。"
            : "本机还没有信任发布者证书。";

        string text =
            "检测到：" + reason + "\r\n\r\n"
            + "是否现在安装 signing\\lerobot-toolkit-selfsigned.cer？\r\n"
            + "（Windows 之后会再弹一次安全确认，点「是」即可）\r\n\r\n"
            + "证书有效期：" + cert.NotBefore.ToString("yyyy-MM-dd") + " → " + cert.NotAfter.ToString("yyyy-MM-dd");

        DialogResult answer = MessageBox.Show(
            text,
            "LeRobot 工具箱 · 发布者证书",
            MessageBoxButtons.YesNo,
            MessageBoxIcon.Question);

        if (answer != DialogResult.Yes)
        {
            return;
        }

        string error = null;
        try
        {
            AddToStore(cert, StoreName.Root);
            AddToStore(cert, StoreName.TrustedPublisher);
        }
        catch (Exception ex)
        {
            error = ex.Message;
        }

        // .NET 的 X509Store.Add 在部分环境会被拒绝；再用 certutil 兜底一次
        if (!(InStore(cert.Thumbprint, StoreName.Root) && InStore(cert.Thumbprint, StoreName.TrustedPublisher)))
        {
            TryCertutil(cerPath, "Root");
            TryCertutil(cerPath, "TrustedPublisher");
        }

        bool okNow = InStore(cert.Thumbprint, StoreName.Root)
            && InStore(cert.Thumbprint, StoreName.TrustedPublisher);

        if (okNow)
        {
            MessageBox.Show(
                "证书已安装到「受信任的根」和「受信任的发布者」。",
                "LeRobot 工具箱",
                MessageBoxButtons.OK,
                MessageBoxIcon.Information);
        }
        else
        {
            MessageBox.Show(
                "自动安装证书失败" + (error == null ? "。" : "：" + error) + "\r\n\r\n"
                + "请手动双击 signing\\lerobot-toolkit-selfsigned.cer，\r\n"
                + "选择「安装证书」→ 当前用户 → 受信任的根证书颁发机构。",
                "LeRobot 工具箱",
                MessageBoxButtons.OK,
                MessageBoxIcon.Warning);
        }
    }


    private static void TryCertutil(string cerPath, string storeName)
    {
        try
        {
            var psi = new ProcessStartInfo();
            psi.FileName = "certutil.exe";
            psi.Arguments = "-addstore -user " + storeName + " " + Quote(cerPath);
            psi.UseShellExecute = false;
            psi.CreateNoWindow = true;
            psi.RedirectStandardOutput = true;
            psi.RedirectStandardError = true;
            using (var proc = Process.Start(psi))
            {
                proc.WaitForExit(30000);
            }
        }
        catch
        {
            // 兜底失败就保持原样，由调用方提示手动安装
        }
    }

    private static bool InStore(string thumbprint, StoreName name)
    {
        try
        {
            using (var store = new X509Store(name, StoreLocation.CurrentUser))
            {
                store.Open(OpenFlags.ReadOnly);
                foreach (X509Certificate2 c in store.Certificates)
                {
                    if (string.Equals(c.Thumbprint, thumbprint, StringComparison.OrdinalIgnoreCase))
                    {
                        return true;
                    }
                }
            }
        }
        catch
        {
            // 读不了存储就当没装
        }
        return false;
    }

    private static void AddToStore(X509Certificate2 cert, StoreName name)
    {
        using (var store = new X509Store(name, StoreLocation.CurrentUser))
        {
            store.Open(OpenFlags.ReadWrite);
            store.Add(cert);
        }
    }

    /// <summary>去掉自己身上的「来自 Internet」标记（Zone.Identifier）。</summary>
    private static void UnblockSelf()
    {
        try
        {
            string ads = Application.ExecutablePath + ":Zone.Identifier";
            if (File.Exists(ads))
            {
                File.Delete(ads);
            }
        }
        catch
        {
            // 没有标记或没有权限都无所谓
        }
    }

    private static string ExtraArgs(string[] args)
    {
        if (args == null || args.Length == 0) return "";
        var sb = new StringBuilder();
        foreach (var a in args)
        {
            sb.Append(' ');
            sb.Append(Quote(a));
        }
        return sb.ToString();
    }

    private static string Quote(string s)
    {
        return "\"" + s.Replace("\"", "\\\"") + "\"";
    }
}
