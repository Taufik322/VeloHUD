using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Runtime.InteropServices;
using System.Threading;
using System.Windows.Forms;

namespace MsiDashTray
{
    static class Program
    {
        [DllImport("user32.dll", SetLastError = true)]
        private static extern bool DestroyIcon(IntPtr hIcon);

        private static NotifyIcon _tray;
        private static string _dashDir;

        [STAThread]
        static void Main()
        {
            bool createdNew;
            using (Mutex mtx = new Mutex(true, "Local\\MSIDashTrayHost", out createdNew))
            {
                if (!createdNew) return;

                Application.EnableVisualStyles();
                Application.SetCompatibleTextRenderingDefault(false);

                string exeDir = AppDomain.CurrentDomain.BaseDirectory;
                _dashDir = Directory.GetParent(exeDir.TrimEnd('\\')).FullName;

                _tray = new NotifyIcon();
                _tray.Text = "MSI Pure Monitor (Dashboard)";
                _tray.Icon = LoadTrayIcon();
                _tray.Visible = true;

                ContextMenuStrip menu = new ContextMenuStrip();
                menu.Items.Add("Open MSI Studio (Settings)", null, (s, e) => OpenUrl("http://127.0.0.1:8780/settings.html"));
                menu.Items.Add("Open Dashboard (Web)", null, (s, e) => OpenUrl("http://127.0.0.1:8780/dash"));
                menu.Items.Add(new ToolStripSeparator());
                menu.Items.Add("Restart Dashboard Server", null, (s, e) => RestartServer());
                menu.Items.Add("Stop All Services && Exit", null, (s, e) => StopAllAndExit());

                _tray.ContextMenuStrip = menu;
                _tray.DoubleClick += (s, e) => OpenUrl("http://127.0.0.1:8780/settings.html");

                Application.Run();
            }
        }

        private static Icon LoadTrayIcon()
        {
            try
            {
                string png = Path.Combine(_dashDir, "assets", "icons", "apple-touch-icon.png");
                if (File.Exists(png))
                {
                    using (Bitmap src = new Bitmap(png))
                    using (Bitmap bmp = new Bitmap(src, new Size(32, 32)))
                    {
                        IntPtr hIcon = bmp.GetHicon();
                        Icon ico = (Icon)Icon.FromHandle(hIcon).Clone();
                        DestroyIcon(hIcon);
                        return ico;
                    }
                }
            }
            catch { }
            return SystemIcons.Application;
        }

        private static void OpenUrl(string url)
        {
            try { Process.Start(new ProcessStartInfo(url) { UseShellExecute = true }); }
            catch { }
        }

        private static void KillPortAndHelpers()
        {
            try
            {
                // Do NOT use /t on server.py PID because tray_host.exe is a child of server.py!
                ProcessStartInfo psi = new ProcessStartInfo("cmd.exe",
                    "/c for /f \"tokens=5\" %P in ('netstat -ano ^| findstr \":8780 \" ^| findstr \"LISTENING\"') do taskkill /f /pid %P & " +
                    "for /f \"tokens=5\" %P in ('netstat -ano ^| findstr \":8781 \" ^| findstr \"LISTENING\"') do taskkill /f /pid %P & " +
                    "taskkill /f /im osd_host.exe & taskkill /f /im typeperf.exe")
                {
                    CreateNoWindow = true,
                    UseShellExecute = false
                };
                using (Process p = Process.Start(psi))
                {
                    if (p != null) p.WaitForExit(4000);
                }
            }
            catch { }
        }

        private static string FindPythonw()
        {
            string localPy = Path.Combine(
                Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                "Programs", "Python", "Python312", "pythonw.exe");
            if (File.Exists(localPy)) return localPy;
            string localPy311 = Path.Combine(
                Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                "Programs", "Python", "Python311", "pythonw.exe");
            if (File.Exists(localPy311)) return localPy311;
            return "pythonw.exe";
        }

        private static void RestartServer()
        {
            KillPortAndHelpers();
            Thread.Sleep(700);
            try
            {
                string srv = Path.Combine(_dashDir, "server.py");
                string pyw = FindPythonw();
                Process.Start(new ProcessStartInfo(pyw, "\"" + srv + "\"")
                {
                    WorkingDirectory = _dashDir,
                    CreateNoWindow = true,
                    UseShellExecute = false
                });
                if (_tray != null)
                {
                    _tray.ShowBalloonTip(1800, "MSI Pure Monitor", "Dashboard server berhasil di-restart.", ToolTipIcon.Info);
                }
            }
            catch (Exception ex)
            {
                if (_tray != null)
                {
                    _tray.ShowBalloonTip(2500, "MSI Pure Monitor", "Gagal restart: " + ex.Message, ToolTipIcon.Error);
                }
            }
        }

        private static void StopAllAndExit()
        {
            KillPortAndHelpers();
            if (_tray != null)
            {
                _tray.Visible = false;
                _tray.Dispose();
            }
            Application.Exit();
        }
    }
}
