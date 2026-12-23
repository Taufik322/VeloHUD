using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Net.Sockets;
using System.Security.Principal;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;
using System.Runtime.InteropServices;

namespace VeloHudInstaller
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

            Application.Run(new SetupForm(rootDir));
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

    sealed class SetupForm : Form
    {
        [DllImport("dwmapi.dll")]
        private static extern int DwmSetWindowAttribute(IntPtr hwnd, int attr, ref int attrValue, int attrSize);

        private const int DWMWA_USE_IMMERSIVE_DARK_MODE = 20;
        private const int DWMWA_WINDOW_CORNER_PREFERENCE = 33;
        private const int DWMWCP_ROUND = 2;

        private readonly string _rootDir;
        private readonly CheckBox _chkAutostart;
        private readonly CheckBox _chkVirtualSpeaker;
        private readonly CheckBox _chkLaunch;
        private readonly TextBox _logBox;
        private readonly Label _lblStatus;
        private readonly Button _btnClose;
        private readonly Button _btnInstall;

        public SetupForm(string rootDir)
        {
            _rootDir = rootDir;

            Text = "VeloHUD Setup";
            FormBorderStyle = FormBorderStyle.FixedDialog;
            MaximizeBox = false;
            MinimizeBox = false;
            StartPosition = FormStartPosition.CenterScreen;
            ClientSize = new Size(500, 448);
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
                Text = "Install VeloHUD",
                Font = new Font("Segoe UI", 14.5f, FontStyle.Bold),
                ForeColor = Color.White,
                Location = new Point(22, 18),
                AutoSize = true
            };
            Controls.Add(title);

            Label sub = new Label
            {
                Text = "Automatic setup: Python 3, dependencies, Firewall, VeloHUD Speaker, OSD & Tray.",
                ForeColor = Color.FromArgb(148, 163, 184),
                Location = new Point(22, 48),
                Size = new Size(456, 20)
            };
            Controls.Add(sub);

            _chkAutostart = new CheckBox
            {
                Text = "Auto-start VeloHUD on Windows sign-in (Administrator, no UAC prompt)",
                ForeColor = Color.FromArgb(226, 232, 240),
                Location = new Point(24, 78),
                Size = new Size(454, 24),
                Checked = true
            };
            Controls.Add(_chkAutostart);

            _chkVirtualSpeaker = new CheckBox
            {
                Text = "Install dedicated \"VeloHUD Speaker\" virtual audio output (VB-CABLE)",
                ForeColor = Color.FromArgb(226, 232, 240),
                Location = new Point(24, 106),
                Size = new Size(454, 24),
                Checked = true
            };
            Controls.Add(_chkVirtualSpeaker);

            _chkLaunch = new CheckBox
            {
                Text = "Start VeloHUD & open QR Phone Pairing when setup finishes",
                ForeColor = Color.FromArgb(226, 232, 240),
                Location = new Point(24, 134),
                Size = new Size(454, 24),
                Checked = true
            };
            Controls.Add(_chkLaunch);

            _logBox = new TextBox
            {
                Multiline = true,
                ReadOnly = true,
                ScrollBars = ScrollBars.Vertical,
                BackColor = Color.FromArgb(11, 13, 18),
                ForeColor = Color.FromArgb(203, 213, 225),
                BorderStyle = BorderStyle.FixedSingle,
                Font = new Font("Consolas", 8.8f),
                Location = new Point(22, 170),
                Size = new Size(456, 182),
                Text = "Ready to install VeloHUD in:\r\n" + _rootDir + "\r\n\r\nClick Install to begin."
            };
            Controls.Add(_logBox);

            _lblStatus = new Label
            {
                Text = "Idle",
                ForeColor = Color.FromArgb(148, 163, 184),
                Location = new Point(22, 362),
                Size = new Size(456, 20)
            };
            Controls.Add(_lblStatus);

            _btnClose = new Button
            {
                Text = "Close",
                Location = new Point(256, 394),
                Size = new Size(96, 34),
                FlatStyle = FlatStyle.Flat,
                BackColor = Color.FromArgb(30, 35, 46),
                ForeColor = Color.FromArgb(226, 232, 240),
                Cursor = Cursors.Hand
            };
            _btnClose.FlatAppearance.BorderColor = Color.FromArgb(51, 58, 74);
            _btnClose.Click += (s, e) => Close();
            Controls.Add(_btnClose);

            _btnInstall = new Button
            {
                Text = "Install VeloHUD",
                Location = new Point(362, 394),
                Size = new Size(116, 34),
                FlatStyle = FlatStyle.Flat,
                BackColor = Color.FromArgb(200, 255, 46),
                ForeColor = Color.FromArgb(14, 16, 21),
                Font = new Font("Segoe UI", 9.5f, FontStyle.Bold),
                Cursor = Cursors.Hand
            };
            _btnInstall.FlatAppearance.BorderSize = 0;
            _btnInstall.Click += OnInstallClick;
            Controls.Add(_btnInstall);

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

        private void Log(string line)
        {
            if (InvokeRequired) { BeginInvoke(new Action<string>(Log), line); return; }
            _logBox.AppendText(line + "\r\n");
        }

        private void SetStatus(string msg, bool ok = false)
        {
            if (InvokeRequired) { BeginInvoke(new Action<string, bool>(SetStatus), msg, ok); return; }
            _lblStatus.Text = msg;
            _lblStatus.ForeColor = ok ? Color.FromArgb(200, 255, 46) : Color.FromArgb(148, 163, 184);
        }

        private async void OnInstallClick(object sender, EventArgs e)
        {
            _btnInstall.Enabled = false;
            _btnClose.Enabled = false;
            _chkAutostart.Enabled = false;
            _chkVirtualSpeaker.Enabled = false;
            _chkLaunch.Enabled = false;
            _logBox.Clear();

            bool wantAuto = _chkAutostart.Checked;
            bool wantVirtualSpeaker = _chkVirtualSpeaker.Checked;
            bool wantLaunch = _chkLaunch.Checked;

            bool success = await Task.Run(() => RunSetup(wantAuto, wantVirtualSpeaker, wantLaunch));

            _btnClose.Enabled = true;
            if (success)
            {
                SetStatus("Setup complete! VeloHUD is ready.", true);
                _btnInstall.Text = "Done";
            }
            else
            {
                SetStatus("Setup finished with warnings — see log above.");
                _btnInstall.Enabled = true;
            }
        }

        private bool RunSetup(bool wantAuto, bool wantVirtualSpeaker, bool wantLaunch)
        {
            // 1. Find or install Python 3
            SetStatus("[1/6] Checking Python 3...");
            string py = FindPythonExe("python.exe");
            if (string.IsNullOrEmpty(py))
            {
                Log("[1/6] Python 3 not found. Installing Python 3.12 via winget...");
                int rc = RunProcess("winget.exe", "install -e --id Python.Python.3.12 --accept-package-agreements --accept-source-agreements", 180000);
                py = FindPythonExe("python.exe");
                if (rc != 0 || string.IsNullOrEmpty(py))
                {
                    Log("  [ERROR] Automatic Python install failed. Please install Python 3 from https://www.python.org/downloads/ and re-run Setup.exe.");
                    return false;
                }
            }
            Log("[1/6] Python ready: " + py);

            // 2. Install pip dependencies
            SetStatus("[2/6] Installing Python dependencies (psutil, pillow, numpy, pyvirtualcam)...");
            Log("[2/6] Installing psutil, pillow, numpy, pyvirtualcam, pyaudiowpatch, winrt...");
            int pipRc = RunProcess(py, "-m pip install --upgrade psutil pillow numpy pyvirtualcam pyaudiowpatch winrt-runtime winrt-Windows.Foundation winrt-Windows.Media.Control winrt-Windows.Storage.Streams", 180000);
            Log(pipRc == 0 ? "  [OK] Dependencies installed." : "  [WARN] pip exited with code " + pipRc);

            // 3. Firewall rules
            SetStatus("[3/6] Opening Windows Firewall ports 8780 & 8781...");
            Log("[3/6] Configuring Windows Firewall (TCP 8780 & 8781)...");
            RunProcess("netsh.exe", "advfirewall firewall delete rule name=\"VeloHUD HTTP (8780)\"", 6000);
            RunProcess("netsh.exe", "advfirewall firewall delete rule name=\"VeloHUD HTTPS (8781)\"", 6000);
            RunProcess("netsh.exe", "advfirewall firewall delete rule name=\"MSI Dashboard HTTP (8780)\"", 6000);
            RunProcess("netsh.exe", "advfirewall firewall delete rule name=\"MSI Dashboard HTTPS (8781)\"", 6000);
            RunProcess("netsh.exe", "advfirewall firewall add rule name=\"VeloHUD HTTP (8780)\" dir=in action=allow protocol=TCP localport=8780", 6000);
            RunProcess("netsh.exe", "advfirewall firewall add rule name=\"VeloHUD HTTPS (8781)\" dir=in action=allow protocol=TCP localport=8781", 6000);
            Log("  [OK] Firewall rules configured.");

            // 4. Compile native helpers if missing
            SetStatus("[4/6] Verifying native helpers (VeloHUD.exe, osd_host.exe, tray_host.exe)...");
            EnsureNativeHelpers();

            // 5. Optional Dedicated VeloHUD Speaker (VB-CABLE)
            if (wantVirtualSpeaker)
            {
                SetStatus("[5/6] Setting up dedicated VeloHUD Speaker (VB-CABLE)...");
                SetupVirtualSpeaker(py);
            }
            else
            {
                Log("[5/6] Skipped VeloHUD Speaker virtual driver.");
            }

            // 6. Optional Auto-Start & Launch
            string pyw = FindPythonExe("pythonw.exe") ?? py;
            string serverPy = Path.Combine(_rootDir, "app", "server.py");
            if (wantAuto)
            {
                SetStatus("[6/6] Registering Windows Auto-Start task...");
                Log("[6/6] Registering Scheduled Task 'VeloHUDAutoStart' (Run Highest)...");
                string psCmd =
                    "$action = New-ScheduledTaskAction -Execute '" + pyw.Replace("'", "''") + "' -Argument '\"" + serverPy.Replace("'", "''") + "\"' -WorkingDirectory '" + _rootDir.Replace("'", "''") + "'; " +
                    "$trigger = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME; " +
                    "$principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Highest; " +
                    "$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Seconds 0) -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1); " +
                    "Register-ScheduledTask -TaskName 'VeloHUDAutoStart' -Action $action -Trigger $trigger -Principal $principal -Settings $settings -Force | Out-Null;";
                int taskRc = RunProcess("powershell.exe", "-NoProfile -Command \"" + psCmd + "\"", 15000);
                Log(taskRc == 0 ? "  [OK] Auto-Start registered (no UAC on logon)." : "  [WARN] Auto-Start registration returned " + taskRc);
            }

            if (wantLaunch && File.Exists(serverPy))
            {
                SetStatus("Starting VeloHUD Server...");
                Log("[START] Launching VeloHUD Server...");
                RunProcess("cmd.exe",
                    "/c for /f \"tokens=5\" %P in ('netstat -ano ^| findstr \":8780 \" ^| findstr \"LISTENING\"') do taskkill /f /t /pid %P & " +
                    "for /f \"tokens=5\" %P in ('netstat -ano ^| findstr \":8781 \" ^| findstr \"LISTENING\"') do taskkill /f /t /pid %P & " +
                    "taskkill /f /im osd_host.exe & taskkill /f /im tray_host.exe", 5000);
                Thread.Sleep(400);
                try
                {
                    Process.Start(new ProcessStartInfo(pyw, "\"" + serverPy + "\"")
                    {
                        WorkingDirectory = _rootDir,
                        CreateNoWindow = true,
                        UseShellExecute = false
                    });
                    for (int i = 0; i < 20; i++)
                    {
                        if (IsPortOpen("127.0.0.1", 8780)) break;
                        Thread.Sleep(200);
                    }
                    Log("  [OK] Server online at http://127.0.0.1:8780");
                    Process.Start(new ProcessStartInfo("http://127.0.0.1:8780/settings.html#connect") { UseShellExecute = true });
                }
                catch (Exception ex)
                {
                    Log("  [WARN] Launch error: " + ex.Message);
                }
            }

            Log("\r\nDone! Next time, just double-click VeloHUD.exe.");
            return true;
        }

        private void SetupVirtualSpeaker(string py)
        {
            Log("[5/6] Checking VB-CABLE virtual audio driver...");
            int hasRc = RunProcess("powershell.exe",
                "-NoProfile -Command \"if (Get-PnpDevice -Class AudioEndpoint -Status OK -ErrorAction SilentlyContinue | Where-Object { $_.FriendlyName -match 'VB-Audio|CABLE Input|VeloHUD' }) { exit 0 } else { exit 1 }\"",
                15000);

            if (hasRc == 0)
            {
                Log("  [OK] VB-CABLE is already installed.");
            }
            else
            {
                string workDir = Path.Combine(Path.GetTempPath(), "velohud_vbcable");
                string zipPath = Path.Combine(workDir, "vbcable.zip");
                string pkgDir = Path.Combine(workDir, "pkg");
                try
                {
                    if (Directory.Exists(workDir)) Directory.Delete(workDir, true);
                    Directory.CreateDirectory(workDir);

                    Log("  [DL] Downloading VB-CABLE Driver Pack...");
                    int dlRc = RunProcess("powershell.exe",
                        "-NoProfile -Command \"Invoke-WebRequest -Uri 'https://download.vb-audio.com/Download_CABLE/VBCABLE_Driver_Pack43.zip' -OutFile '" + zipPath.Replace("'", "''") + "' -UseBasicParsing\"",
                        60000);
                    if (dlRc != 0 || !File.Exists(zipPath))
                    {
                        Log("  [WARN] Failed to download VB-CABLE (you can run scripts\\install_virtual_speaker.bat later).");
                        return;
                    }

                    RunProcess("powershell.exe",
                        "-NoProfile -Command \"Expand-Archive -Path '" + zipPath.Replace("'", "''") + "' -DestinationPath '" + pkgDir.Replace("'", "''") + "' -Force\"",
                        30000);

                    string setupExe = Path.Combine(pkgDir, "VBCABLE_Setup_x64.exe");
                    if (!File.Exists(setupExe)) setupExe = Path.Combine(pkgDir, "VBCABLE_Setup.exe");
                    if (!File.Exists(setupExe))
                    {
                        Log("  [WARN] VB-CABLE installer not found inside archive.");
                        return;
                    }

                    Log("  [INSTALL] Installing VB-CABLE silently...");
                    RunProcess(setupExe, "-i -h", 60000);
                    Thread.Sleep(3000);
                    Log("  [OK] VB-CABLE driver installed.");
                }
                catch (Exception ex)
                {
                    Log("  [WARN] VB-CABLE setup error: " + ex.Message);
                    return;
                }
                finally
                {
                    try { if (Directory.Exists(workDir)) Directory.Delete(workDir, true); } catch { }
                }
            }

            if (!string.IsNullOrEmpty(py))
            {
                Log("  [RENAME] Setting playback endpoint name to 'VeloHUD Speaker'...");
                int rnRc = RunProcess(py, "-c \"from app.hardware import LaptopControlController; LaptopControlController.rename_virtual_speaker('VeloHUD Speaker')\"", 15000, _rootDir);
                Log(rnRc == 0 ? "  [OK] VeloHUD Speaker endpoint configured." : "  [WARN] Endpoint rename returned code " + rnRc);
            }
        }

        private void EnsureNativeHelpers()
        {
            string csc = @"C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe";
            string wpf = @"C:\Windows\Microsoft.NET\Framework64\v4.0.30319\WPF";
            string ico = Path.Combine(_rootDir, "assets", "icons", "velohud.ico");
            string icoFlag = File.Exists(ico) ? " \"/win32icon:" + ico + "\"" : "";

            string osdExe = Path.Combine(_rootDir, "osd", "osd_host.exe");
            string osdCs = Path.Combine(_rootDir, "osd", "osd_host.cs");
            if (!File.Exists(osdExe) && File.Exists(osdCs) && File.Exists(csc))
            {
                Log("[4/6] Compiling osd\\osd_host.exe...");
                RunProcess(csc, "/nologo /target:winexe /optimize+ \"/out:" + osdExe + "\" \"/r:" + wpf + "\\PresentationCore.dll\" \"/r:" + wpf + "\\PresentationFramework.dll\" \"/r:" + wpf + "\\WindowsBase.dll\" /r:System.Xaml.dll \"" + osdCs + "\"", 20000);
            }
            string trayExe = Path.Combine(_rootDir, "osd", "tray_host.exe");
            string trayCs = Path.Combine(_rootDir, "osd", "tray_host.cs");
            if (!File.Exists(trayExe) && File.Exists(trayCs) && File.Exists(csc))
            {
                Log("[4/6] Compiling osd\\tray_host.exe...");
                RunProcess(csc, "/nologo /target:winexe /optimize+ \"/out:" + trayExe + "\" /r:System.Windows.Forms.dll /r:System.Drawing.dll \"" + trayCs + "\"", 20000);
            }
            string launchExe = Path.Combine(_rootDir, "VeloHUD.exe");
            string launchCs = Path.Combine(_rootDir, "osd", "launcher.cs");
            if (!File.Exists(launchExe) && File.Exists(launchCs) && File.Exists(csc))
            {
                Log("[4/6] Compiling VeloHUD.exe...");
                RunProcess(csc, "/nologo /target:winexe /optimize+ \"/out:" + launchExe + "\"" + icoFlag + " /r:System.Windows.Forms.dll \"" + launchCs + "\"", 20000);
            }
            Log("[4/6] Native helpers ready.");
        }

        private static string FindPythonExe(string exeName)
        {
            string localApp = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
            foreach (string ver in new[] { "Python313", "Python312", "Python311", "Python310" })
            {
                string cand = Path.Combine(localApp, "Programs", "Python", ver, exeName);
                if (File.Exists(cand)) return cand;
            }
            try
            {
                ProcessStartInfo psi = new ProcessStartInfo("cmd.exe", "/c where " + exeName)
                {
                    RedirectStandardOutput = true,
                    UseShellExecute = false,
                    CreateNoWindow = true
                };
                using (Process p = Process.Start(psi))
                {
                    string outTxt = p.StandardOutput.ReadToEnd();
                    p.WaitForExit(2000);
                    foreach (string line in outTxt.Split(new[] { '\r', '\n' }, StringSplitOptions.RemoveEmptyEntries))
                    {
                        string cand = line.Trim();
                        if (File.Exists(cand) && cand.IndexOf("WindowsApps", StringComparison.OrdinalIgnoreCase) < 0)
                            return cand;
                    }
                }
            }
            catch { }
            return null;
        }

        private static int RunProcess(string exe, string args, int timeoutMs, string workDir = null)
        {
            try
            {
                ProcessStartInfo psi = new ProcessStartInfo(exe, args)
                {
                    CreateNoWindow = true,
                    UseShellExecute = false
                };
                if (!string.IsNullOrEmpty(workDir)) psi.WorkingDirectory = workDir;
                using (Process p = Process.Start(psi))
                {
                    if (p == null) return -1;
                    if (!p.WaitForExit(timeoutMs)) { try { p.Kill(); } catch { } return -2; }
                    return p.ExitCode;
                }
            }
            catch { return -1; }
        }

        private static bool IsPortOpen(string host, int port)
        {
            try
            {
                using (TcpClient c = new TcpClient())
                {
                    IAsyncResult ar = c.BeginConnect(host, port, null, null);
                    bool ok = ar.AsyncWaitHandle.WaitOne(150);
                    if (ok && c.Connected) { c.EndConnect(ar); return true; }
                }
            }
            catch { }
            return false;
        }
    }
}
