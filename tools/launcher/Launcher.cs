using System;
using System.Diagnostics;
using System.IO;
using System.Text;
using System.Windows.Forms;

internal static class Program
{
    [STAThread]
    private static void Main(string[] args)
    {
        string baseDir = AppDomain.CurrentDomain.BaseDirectory;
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
