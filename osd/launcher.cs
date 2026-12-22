using System;
using System.Diagnostics;
using System.IO;
using System.Net.Sockets;
using System.Security.Principal;
using System.Threading;
using System.Windows.Forms;

namespace VeloHudLauncher
{
    static class Program
    {
        [STAThread]
        static void Main(string[] args)
        {
            Application.EnableVisualStyles();
            string rootDir = AppDomain.CurrentDomain.BaseDirectory.TrimEnd('\\');

            // Auto-elevate to Administrator (required for GPU fan control & DDC/CI)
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

            string serverPy = Path.Combine(rootDir, "app", "server.py");
            if (!File.Exists(serverPy))
            {
                MessageBox.Show(
                    "Could not find app\\server.py.\nMake sure VeloHUD.exe stays in the VeloHUD root folder.",
                    "VeloHUD", MessageBoxButtons.OK, MessageBoxIcon.Error);
                return;
            }

            string pyw = FindPythonw();
            if (string.IsNullOrEmpty(pyw))
            {
                string setupExe = Path.Combine(rootDir, "Setup.exe");
                string setupBat = Path.Combine(rootDir, "scripts", "setup.bat");
                DialogResult res = MessageBox.Show(
                    "Python 3 was not found on this PC.\n\nRun Setup now to install Python and all VeloHUD dependencies automatically?",
                    "VeloHUD — First-Time Setup",
                    MessageBoxButtons.YesNo,
                    MessageBoxIcon.Information);
                if (res == DialogResult.Yes)
                {
                    string target = File.Exists(setupExe) ? setupExe : setupBat;
                    if (File.Exists(target))
                        Process.Start(new ProcessStartInfo(target) { UseShellExecute = true, WorkingDirectory = rootDir });
                }
                return;
            }

            StopExistingServices();
            SwapStagedBinaries(Path.Combine(rootDir, "osd"));

            try
            {
                Process.Start(new ProcessStartInfo(pyw, "\"" + serverPy + "\"")
                {
                    WorkingDirectory = rootDir,
                    CreateNoWindow = true,
                    UseShellExecute = false
                });
            }
            catch (Exception ex)
            {
                MessageBox.Show("Failed to start VeloHUD Server:\n" + ex.Message, "VeloHUD", MessageBoxButtons.OK, MessageBoxIcon.Error);
                return;
            }

            // Wait up to 4s for HTTP :8780 to come online, then open VeloHUD Studio
            for (int i = 0; i < 20; i++)
            {
                if (IsPortOpen("127.0.0.1", 8780)) break;
                Thread.Sleep(200);
            }

            try
            {
                Process.Start(new ProcessStartInfo("http://127.0.0.1:8780/settings.html") { UseShellExecute = true });
            }
            catch { }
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

        private static string FindPythonw()
        {
            try
            {
                ProcessStartInfo psi = new ProcessStartInfo("cmd.exe", "/c where pythonw.exe")
                {
                    RedirectStandardOutput = true,
                    UseShellExecute = false,
                    CreateNoWindow = true
                };
                using (Process p = Process.Start(psi))
                {
                    string output = p.StandardOutput.ReadToEnd();
                    p.WaitForExit(2000);
                    if (!string.IsNullOrWhiteSpace(output))
                    {
                        foreach (string line in output.Split(new[] { '\r', '\n' }, StringSplitOptions.RemoveEmptyEntries))
                        {
                            string cand = line.Trim();
                            if (File.Exists(cand) && cand.IndexOf("WindowsApps", StringComparison.OrdinalIgnoreCase) < 0)
                                return cand;
                        }
                    }
                }
            }
            catch { }

            string localApp = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
            foreach (string ver in new[] { "Python313", "Python312", "Python311", "Python310" })
            {
                string cand = Path.Combine(localApp, "Programs", "Python", ver, "pythonw.exe");
                if (File.Exists(cand)) return cand;
            }
            return null;
        }

        private static void StopExistingServices()
        {
            try
            {
                ProcessStartInfo psi = new ProcessStartInfo("cmd.exe",
                    "/c for /f \"tokens=5\" %P in ('netstat -ano ^| findstr \":8780 \" ^| findstr \"LISTENING\"') do taskkill /f /t /pid %P & " +
                    "for /f \"tokens=5\" %P in ('netstat -ano ^| findstr \":8781 \" ^| findstr \"LISTENING\"') do taskkill /f /t /pid %P & " +
                    "taskkill /f /im osd_host.exe & taskkill /f /im tray_host.exe")
                {
                    CreateNoWindow = true,
                    UseShellExecute = false
                };
                using (Process p = Process.Start(psi))
                {
                    if (p != null) p.WaitForExit(3500);
                }
                Thread.Sleep(400);
            }
            catch { }
        }

        private static void SwapStagedBinaries(string osdDir)
        {
            foreach (string name in new[] { "osd_host", "tray_host" })
            {
                try
                {
                    string staged = Path.Combine(osdDir, name + "_new.exe");
                    string target = Path.Combine(osdDir, name + ".exe");
                    if (File.Exists(staged))
                    {
                        if (File.Exists(target)) File.Delete(target);
                        File.Move(staged, target);
                    }
                }
                catch { }
            }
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
