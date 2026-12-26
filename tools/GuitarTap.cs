using System;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Text;
using System.Threading;
using System.Windows.Forms;

[assembly: AssemblyTitle("GuitarTap")]
[assembly: AssemblyProduct("GuitarTap")]
[assembly: AssemblyVersion("1.3.0.0")]

internal static class GuitarTap
{
    static readonly string Root = AppDomain.CurrentDomain.BaseDirectory;
    static readonly string Local = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);

    static string FindBrowser()
    {
        foreach (var name in new[] { @"Google\Chrome\Application\chrome.exe", @"Microsoft\Edge\Application\msedge.exe" })
        {
            foreach (var folder in new[] { Environment.SpecialFolder.ProgramFiles, Environment.SpecialFolder.ProgramFilesX86, Environment.SpecialFolder.LocalApplicationData })
            {
                string dir = Environment.GetFolderPath(folder);
                if (dir.Length == 0) continue;
                string file = Path.Combine(dir, name);
                if (File.Exists(file)) return file;
            }
        }
        throw new FileNotFoundException("请先安装 Microsoft Edge 或 Google Chrome。");
    }

    static Process StartServer()
    {
        string python = Path.Combine(Root, @"runtime\pythonw.exe");
        if (!File.Exists(python) || !File.Exists(Path.Combine(Root, "guitartap.py")))
            throw new FileNotFoundException("缺少播放器文件，请完整解压 Windows-x64 便携包。");

        // The embeddable Python runtime only searches runtime/ by default.
        const string script = "import runpy,sys,os;sys.path.insert(0,os.getcwd());runpy.run_path('guitartap.py',run_name='__main__')";
        var info = new ProcessStartInfo(python, "-B -X utf8 -c \"" + script + "\" --no-browser") {
            WorkingDirectory = Root,
            UseShellExecute = false,
            CreateNoWindow = true,
            RedirectStandardOutput = true,
            RedirectStandardError = true,
            StandardErrorEncoding = Encoding.UTF8
        };
        return Process.Start(info);
    }

    static string WaitForServer(Process server)
    {
        var errors = new StringBuilder();
        server.ErrorDataReceived += (sender, e) => {
            lock (errors) { if (errors.Length < 2048) errors.AppendLine(e.Data); }
        };
        server.BeginErrorReadLine();
        var line = server.StandardOutput.ReadLineAsync();
        if (!line.Wait(30000)) throw new TimeoutException("本地曲库启动超时，请检查曲库目录和可用空间。");
        Uri uri;
        if (!Uri.TryCreate(line.Result, UriKind.Absolute, out uri) || uri.Scheme != "http" || uri.Host != "127.0.0.1" || uri.Port <= 0)
        {
            server.WaitForExit(1000);
            lock (errors) { throw new IOException("本地播放服务启动失败。\n" + errors.ToString().Trim()); }
        }
        server.StandardOutput.ReadToEndAsync();
        return uri.AbsoluteUri;
    }

    static void Run()
    {
        string browser = FindBrowser();
        string profile = Path.Combine(Local, "GuitarTap", "DesktopProfile");
        Directory.CreateDirectory(profile);
        using (var server = StartServer())
        {
            try
            {
                string url = WaitForServer(server);
                string args = "--app=" + url + " --user-data-dir=\"" + profile +
                    "\" --no-first-run --no-default-browser-check --disable-background-mode --disable-features=msStartupBoost";
                using (var window = Process.Start(new ProcessStartInfo(browser, args) { UseShellExecute = false }))
                {
                    var started = Stopwatch.StartNew();
                    bool visible = false;
                    while (!window.WaitForExit(500))
                    {
                        if (server.HasExited) throw new IOException("播放服务意外停止，请重新打开 GuitarTap。");
                        window.Refresh();
                        if (window.MainWindowHandle != IntPtr.Zero) visible = true;
                        else if (visible) break;
                        else if (started.Elapsed.TotalSeconds > 35) throw new TimeoutException("播放窗口未能打开，请检查浏览器。");
                    }
                    if (!visible && window.ExitCode != 0) throw new IOException("浏览器启动失败，请检查 Edge 或 Chrome。");
                }
            }
            finally
            {
                if (!server.HasExited) server.Kill();
                server.WaitForExit();
            }
        }
    }

    [STAThread]
    static int Main()
    {
        bool first;
        using (var mutex = new Mutex(true, @"Local\GuitarTapDesktop", out first))
        {
            if (!first) return 0;
            try { Run(); return 0; }
            catch (Exception e)
            {
                MessageBox.Show(e.Message, "GuitarTap", MessageBoxButtons.OK, MessageBoxIcon.Error);
                return 1;
            }
        }
    }
}
