using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Runtime.InteropServices;
using System.Security.Principal;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;

namespace VeloHudUninstaller
{
    static class Program
    {
        [STAThread]
        static void Main()
        {
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);

            string rootDir = AppDomain.CurrentDomain.BaseDirectory.TrimEnd('\\');
            if (!IsAdministrator())
            {
                try
                {
                    Process.Start(new ProcessStartInfo(Application.ExecutablePath)
                    {
                        UseShellExecute = true,
                        Verb = "runas",
                        WorkingDirectory = rootDir
                    });
                }
                catch { }
                return;
            }

            Application.Run(new UninstallForm(rootDir));
        }

        private static bool IsAdministrator()
        {
            try
            {
                using (WindowsIdentity id = WindowsIdentity.GetCurrent())
                {
                    return new WindowsPrincipal(id).IsInRole(WindowsBuiltInRole.Administrator);
                }
            }
            catch { return false; }
        }
    }

    sealed class UninstallForm : Form
    {
        [DllImport("dwmapi.dll")]
        private static extern int DwmSetWindowAttribute(IntPtr hwnd, int attr, ref int attrValue, int attrSize);

        private const int DWMWA_USE_IMMERSIVE_DARK_MODE = 20;
        private const int DWMWA_WINDOW_CORNER_PREFERENCE = 33;
        private const int DWMWCP_ROUND = 2;

        private readonly string _rootDir;
        private readonly CheckBox _chkData;
        private readonly CheckBox _chkPip;
        private readonly Label _lblStatus;
        private readonly Button _btnCancel;
        private readonly Button _btnUninstall;

        public UninstallForm(string rootDir)
        {
            _rootDir = rootDir;

            Text = "Uninstall VeloHUD";
            FormBorderStyle = FormBorderStyle.FixedDialog;
            MaximizeBox = false;
            MinimizeBox = false;
            StartPosition = FormStartPosition.CenterScreen;
            ClientSize = new Size(460, 355);
            BackColor = Color.FromArgb(16, 18, 24);
            ForeColor = Color.FromArgb(241, 245, 249);
            Font = new Font("Segoe UI", 9.5f);

            try
            {
                string icoPath = Path.Combine(_rootDir, "assets", "icons", "velohud.ico");
                if (File.Exists(icoPath)) Icon = new Icon(icoPath);
            }
            catch { }

            Label title = new Label
            {
                Text = "Uninstall VeloHUD",
                Font = new Font("Segoe UI", 14f, FontStyle.Bold),
                ForeColor = Color.White,
                Location = new Point(22, 18),
                AutoSize = true
            };
            Controls.Add(title);

            Label sub = new Label
            {
                Text = "This will cleanly remove VeloHUD system components from this PC:",
                ForeColor = Color.FromArgb(148, 163, 184),
                Location = new Point(22, 48),
                Size = new Size(416, 22)
            };
            Controls.Add(sub);

            Label items = new Label
            {
                Text =
                    "•  Stop all background services (server, OSD, System Tray)\n" +
                    "•  Remove Windows Auto-Start Scheduled Task\n" +
                    "•  Remove Windows Firewall rules (ports 8780 & 8781)\n" +
                    "•  Clean local HTTPS certs, caches & compiled helpers",
                ForeColor = Color.FromArgb(226, 232, 240),
                BackColor = Color.FromArgb(22, 26, 35),
                Location = new Point(22, 78),
                Size = new Size(416, 98),
                Padding = new Padding(12, 10, 12, 10)
            };
            Controls.Add(items);

            _chkData = new CheckBox
            {
                Text = "Also delete personal settings (config\\settings.json) & uploaded icons",
                ForeColor = Color.FromArgb(203, 213, 225),
                Location = new Point(24, 192),
                Size = new Size(414, 24),
                FlatStyle = FlatStyle.Standard
            };
            Controls.Add(_chkData);

            _chkPip = new CheckBox
            {
                Text = "Also uninstall Python packages (psutil, pillow, numpy, pyvirtualcam)",
                ForeColor = Color.FromArgb(203, 213, 225),
                Location = new Point(24, 220),
                Size = new Size(414, 24),
                FlatStyle = FlatStyle.Standard
            };
            Controls.Add(_chkPip);

            _lblStatus = new Label
            {
                Text = "Ready to uninstall.",
                ForeColor = Color.FromArgb(148, 163, 184),
                Location = new Point(22, 260),
                Size = new Size(416, 22)
            };
            Controls.Add(_lblStatus);

            _btnCancel = new Button
            {
                Text = "Cancel",
                Location = new Point(216, 298),
                Size = new Size(96, 34),
                FlatStyle = FlatStyle.Flat,
                BackColor = Color.FromArgb(30, 35, 46),
                ForeColor = Color.FromArgb(226, 232, 240),
                Cursor = Cursors.Hand
            };
            _btnCancel.FlatAppearance.BorderColor = Color.FromArgb(51, 58, 74);
            _btnCancel.Click += (s, e) => Close();
            Controls.Add(_btnCancel);

            _btnUninstall = new Button
            {
                Text = "Uninstall",
                Location = new Point(322, 298),
                Size = new Size(116, 34),
                FlatStyle = FlatStyle.Flat,
                BackColor = Color.FromArgb(220, 38, 68),
                ForeColor = Color.White,
                Font = new Font("Segoe UI", 9.5f, FontStyle.Bold),
                Cursor = Cursors.Hand
            };
            _btnUninstall.FlatAppearance.BorderSize = 0;
            _btnUninstall.Click += OnUninstallClick;
            Controls.Add(_btnUninstall);

            HandleCreated += (s, e) => ApplyWin11Dark(Handle);
        }

        private static void ApplyWin11Dark(IntPtr hwnd)
        {
            if (hwnd == IntPtr.Zero) return;
            try
            {
                int dark = 1;
                DwmSetWindowAttribute(hwnd, DWMWA_USE_IMMERSIVE_DARK_MODE, ref dark, sizeof(int));
                int round = DWMWCP_ROUND;
                DwmSetWindowAttribute(hwnd, DWMWA_WINDOW_CORNER_PREFERENCE, ref round, sizeof(int));
            }
            catch { }
        }

        private void SetStatus(string msg)
        {
            if (InvokeRequired)
            {
                BeginInvoke(new Action<string>(SetStatus), msg);
                return;
            }
            _lblStatus.Text = msg;
        }

        private async void OnUninstallClick(object sender, EventArgs e)
        {
            _btnUninstall.Enabled = false;
            _btnCancel.Enabled = false;
            _chkData.Enabled = false;
            _chkPip.Enabled = false;

            bool rmData = _chkData.Checked;
            bool rmPip = _chkPip.Checked;

            await Task.Run(() => RunCleanup(rmData, rmPip));

            SetStatus("Uninstall complete!");
            _lblStatus.ForeColor = Color.FromArgb(200, 255, 46);
            MessageBox.Show(
                "VeloHUD has been uninstalled cleanly.\n\n" +
                "All background services, Auto-Start tasks, Firewall rules, certs, and caches were removed.\n\n" +
                "You can now safely delete this folder:\n" + _rootDir + "\n\n" +
                "(Optional: On iPhone, remove the local CA profile under Settings > General > VPN & Device Management.)",
                "VeloHUD Uninstalled",
                MessageBoxButtons.OK,
                MessageBoxIcon.Information);
            Close();
        }

        private void RunCleanup(bool rmData, bool rmPip)
        {
            SetStatus("[1/5] Stopping background services...");
            RunQuiet("powershell.exe", "-NoProfile -Command \"Get-CimInstance Win32_Process -Filter \\\"Name like 'python%' AND CommandLine like '%server.py%'\\\" | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }\"");
            RunQuiet("cmd.exe",
                "/c for /f \"tokens=5\" %P in ('netstat -ano ^| findstr \":8780 \" ^| findstr \"LISTENING\"') do taskkill /f /t /pid %P & " +
                "for /f \"tokens=5\" %P in ('netstat -ano ^| findstr \":8781 \" ^| findstr \"LISTENING\"') do taskkill /f /t /pid %P & " +
                "taskkill /f /im osd_host.exe & taskkill /f /im tray_host.exe & taskkill /f /im typeperf.exe");
            Thread.Sleep(500);

            SetStatus("[2/5] Removing Windows Auto-Start tasks...");
            RunQuiet("schtasks.exe", "/delete /tn \"VeloHUDAutoStart\" /f");
            RunQuiet("schtasks.exe", "/delete /tn \"MSIDashAutoStart\" /f");

            SetStatus("[3/5] Removing Windows Firewall rules...");
            RunQuiet("netsh.exe", "advfirewall firewall delete rule name=\"VeloHUD HTTP (8780)\"");
            RunQuiet("netsh.exe", "advfirewall firewall delete rule name=\"VeloHUD HTTPS (8781)\"");
            RunQuiet("netsh.exe", "advfirewall firewall delete rule name=\"MSI Dashboard HTTP (8780)\"");
            RunQuiet("netsh.exe", "advfirewall firewall delete rule name=\"MSI Dashboard HTTPS (8781)\"");

            SetStatus("[4/5] Cleaning certs, caches & compiled helpers...");
            SafeDeleteDir(Path.Combine(_rootDir, "certs"));
            SafeDeleteDir(Path.Combine(_rootDir, "icon_cache"));
            SafeDeleteDir(Path.Combine(_rootDir, "__pycache__"));
            SafeDeleteDir(Path.Combine(_rootDir, "app", "__pycache__"));
            SafeDeleteDir(Path.Combine(_rootDir, "osd", "__pycache__"));
            SafeDeleteFile(Path.Combine(_rootDir, "osd", "osd_host.exe"));
            SafeDeleteFile(Path.Combine(_rootDir, "osd", "osd_host_new.exe"));
            SafeDeleteFile(Path.Combine(_rootDir, "osd", "tray_host.exe"));
            SafeDeleteFile(Path.Combine(_rootDir, "osd", "tray_host_new.exe"));
            SafeDeleteFile(Path.Combine(_rootDir, "VeloHUD.exe"));

            if (rmData)
            {
                SafeDeleteFile(Path.Combine(_rootDir, "config", "settings.json"));
                SafeDeleteFile(Path.Combine(_rootDir, "settings.json"));
                SafeDeleteDir(Path.Combine(_rootDir, "assets", "uploads"));
            }

            if (rmPip)
            {
                SetStatus("[5/5] Uninstalling Python packages...");
                RunQuiet("python.exe", "-m pip uninstall -y psutil pillow numpy pyvirtualcam", 30000);
            }
            else
            {
                SetStatus("[5/5] Finalizing...");
            }
        }

        private static void RunQuiet(string exe, string args, int timeoutMs = 6000)
        {
            try
            {
                ProcessStartInfo psi = new ProcessStartInfo(exe, args)
                {
                    CreateNoWindow = true,
                    UseShellExecute = false
                };
                using (Process p = Process.Start(psi))
                {
                    if (p != null) p.WaitForExit(timeoutMs);
                }
            }
            catch { }
        }

        private static void SafeDeleteDir(string path)
        {
            try { if (Directory.Exists(path)) Directory.Delete(path, true); }
            catch { }
        }

        private static void SafeDeleteFile(string path)
        {
            try { if (File.Exists(path)) File.Delete(path); }
            catch { }
        }
    }
}
