using System;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Text;
using System.IO;
using System.Runtime.InteropServices;
using System.Threading;
using System.Windows.Forms;

namespace VeloHudTray
{
    static class Program
    {
        [DllImport("user32.dll", SetLastError = true)]
        private static extern bool DestroyIcon(IntPtr hIcon);

        [DllImport("dwmapi.dll")]
        private static extern int DwmSetWindowAttribute(IntPtr hwnd, int attr, ref int attrValue, int attrSize);

        private const int DWMWA_USE_IMMERSIVE_DARK_MODE = 20;
        private const int DWMWA_WINDOW_CORNER_PREFERENCE = 33;
        private const int DWMWA_BORDER_COLOR = 34;
        private const int DWMWCP_ROUND = 2;

        private static NotifyIcon _tray;
        private static string _dashDir;

        [STAThread]
        static void Main()
        {
            bool createdNew;
            using (Mutex mtx = new Mutex(true, "Local\\VeloHudTrayHost", out createdNew))
            {
                if (!createdNew) return;

                Application.EnableVisualStyles();
                Application.SetCompatibleTextRenderingDefault(false);

                string exeDir = AppDomain.CurrentDomain.BaseDirectory;
                _dashDir = Directory.GetParent(exeDir.TrimEnd('\\')).FullName;

                _tray = new NotifyIcon();
                _tray.Text = "VeloHUD";
                _tray.Icon = LoadTrayIcon();
                _tray.Visible = true;

                ContextMenuStrip menu = BuildDarkMenu();
                _tray.ContextMenuStrip = menu;
                _tray.DoubleClick += (s, e) => OpenUrl("http://127.0.0.1:8780/settings.html");

                Application.Run();
            }
        }

        private static ContextMenuStrip BuildDarkMenu()
        {
            ContextMenuStrip menu = new ContextMenuStrip();
            menu.ShowImageMargin = false;
            menu.ShowCheckMargin = false;
            menu.AutoSize = true;
            menu.MinimumSize = new Size(236, 0);
            menu.Padding = new Padding(6, 7, 6, 7);
            menu.BackColor = Color.FromArgb(16, 18, 24);
            menu.ForeColor = Color.FromArgb(241, 245, 249);
            menu.Font = new Font("Segoe UI", 9.5f, FontStyle.Regular);
            menu.Renderer = new VeloMenuRenderer();

            ToolStripMenuItem header = new ToolStripMenuItem("VELOHUD")
            {
                Enabled = false,
                Tag = "header",
                AutoSize = false,
                Size = new Size(224, 28)
            };
            menu.Items.Add(header);
            menu.Items.Add(new ToolStripSeparator());

            menu.Items.Add(MakeItem("Open VeloHUD Studio", "studio", (s, e) => OpenUrl("http://127.0.0.1:8780/settings.html")));
            menu.Items.Add(MakeItem("Open Web HUD", "hud", (s, e) => OpenUrl("http://127.0.0.1:8780/dash")));
            menu.Items.Add(MakeItem("Connect Phone (QR)", "qr", (s, e) => OpenUrl("http://127.0.0.1:8780/settings.html#connect")));
            menu.Items.Add(new ToolStripSeparator());
            menu.Items.Add(MakeItem("Restart Server", "restart", (s, e) => RestartServer()));
            menu.Items.Add(MakeItem("Stop All && Exit", "exit", (s, e) => StopAllAndExit()));

            menu.HandleCreated += (s, e) => ApplyWin11DarkRounded(menu.Handle);
            menu.Opening += (s, e) => ApplyWin11DarkRounded(menu.Handle);

            return menu;
        }

        private static ToolStripMenuItem MakeItem(string text, string tag, EventHandler onClick)
        {
            ToolStripMenuItem item = new ToolStripMenuItem(text, null, onClick);
            item.Tag = tag;
            item.AutoSize = false;
            item.Size = new Size(224, 32);
            item.Padding = new Padding(0);
            item.Margin = new Padding(0, 1, 0, 1);
            return item;
        }

        private static void ApplyWin11DarkRounded(IntPtr hwnd)
        {
            if (hwnd == IntPtr.Zero) return;
            try
            {
                int dark = 1;
                DwmSetWindowAttribute(hwnd, DWMWA_USE_IMMERSIVE_DARK_MODE, ref dark, sizeof(int));
                int round = DWMWCP_ROUND;
                DwmSetWindowAttribute(hwnd, DWMWA_WINDOW_CORNER_PREFERENCE, ref round, sizeof(int));
                // Subtle dark border (#252a36 in BGR: 0x00362A25)
                int borderBgr = 0x00362A25;
                DwmSetWindowAttribute(hwnd, DWMWA_BORDER_COLOR, ref borderBgr, sizeof(int));
            }
            catch { }
        }

        private static Icon LoadTrayIcon()
        {
            try
            {
                string png = Path.Combine(_dashDir, "assets", "icons", "apple-touch-icon.png");
                if (File.Exists(png))
                {
                    using (Bitmap src = new Bitmap(png))
                    using (Bitmap bmp = new Bitmap(32, 32))
                    {
                        using (Graphics g = Graphics.FromImage(bmp))
                        {
                            g.InterpolationMode = InterpolationMode.HighQualityBicubic;
                            g.SmoothingMode = SmoothingMode.AntiAlias;
                            g.Clear(Color.Transparent);
                            g.DrawImage(src, 0, 0, 32, 32);
                        }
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
                // Avoid /t on server.py PID because tray_host.exe can be a child process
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
                string srv = Path.Combine(_dashDir, "app", "server.py");
                string pyw = FindPythonw();
                Process.Start(new ProcessStartInfo(pyw, "\"" + srv + "\"")
                {
                    WorkingDirectory = _dashDir,
                    CreateNoWindow = true,
                    UseShellExecute = false
                });
                if (_tray != null)
                {
                    _tray.ShowBalloonTip(1800, "VeloHUD", "Server restarted successfully.", ToolTipIcon.Info);
                }
            }
            catch (Exception ex)
            {
                if (_tray != null)
                {
                    _tray.ShowBalloonTip(2500, "VeloHUD", "Restart failed: " + ex.Message, ToolTipIcon.Error);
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

    sealed class VeloMenuRenderer : ToolStripProfessionalRenderer
    {
        private static readonly Color BgColor = Color.FromArgb(16, 18, 24);
        private static readonly Color HoverBg = Color.FromArgb(29, 34, 46);
        private static readonly Color DangerHoverBg = Color.FromArgb(46, 22, 29);
        private static readonly Color BorderColor = Color.FromArgb(37, 42, 54);
        private static readonly Color SepColor = Color.FromArgb(34, 39, 50);
        private static readonly Color LimeAccent = Color.FromArgb(200, 255, 46);
        private static readonly Color DangerColor = Color.FromArgb(255, 86, 112);
        private static readonly Color TextPrimary = Color.FromArgb(241, 245, 249);
        private static readonly Color TextMuted = Color.FromArgb(148, 163, 184);

        protected override void OnRenderToolStripBackground(ToolStripRenderEventArgs e)
        {
            using (SolidBrush br = new SolidBrush(BgColor))
            {
                e.Graphics.FillRectangle(br, e.AffectedBounds);
            }
        }

        protected override void OnRenderToolStripBorder(ToolStripRenderEventArgs e)
        {
            // Native Windows 11 DWM draws the crisp rounded border via DWMWA_BORDER_COLOR
        }

        protected override void OnRenderSeparator(ToolStripSeparatorRenderEventArgs e)
        {
            int y = e.Item.Height / 2;
            int w = Math.Min(e.Item.Width, e.ToolStrip.DisplayRectangle.Width);
            using (Pen pen = new Pen(SepColor, 1f))
            {
                e.Graphics.DrawLine(pen, 10, y, w - 10, y);
            }
        }

        protected override void OnRenderMenuItemBackground(ToolStripItemRenderEventArgs e)
        {
            Graphics g = e.Graphics;
            g.SmoothingMode = SmoothingMode.AntiAlias;
            string tag = e.Item.Tag as string;
            int itemW = Math.Min(e.Item.Width, e.ToolStrip.DisplayRectangle.Width);

            if (tag == "header")
            {
                g.TextRenderingHint = TextRenderingHint.ClearTypeGridFit;
                using (SolidBrush dot = new SolidBrush(LimeAccent))
                    g.FillEllipse(dot, 12, 10, 7, 7);

                using (Font fBrand = new Font("Segoe UI", 8.5f, FontStyle.Bold))
                {
                    TextRenderer.DrawText(g, "VELOHUD", fBrand, new Rectangle(25, 0, itemW - 90, e.Item.Height), TextPrimary, TextFormatFlags.VerticalCenter | TextFormatFlags.Left);
                }

                using (Font fTag = new Font("Segoe UI", 7.5f, FontStyle.Bold))
                {
                    TextRenderer.DrawText(g, "ONLINE", fTag, new Rectangle(0, 0, itemW - 12, e.Item.Height), TextMuted, TextFormatFlags.VerticalCenter | TextFormatFlags.Right);
                }
                return;
            }

            bool isDanger = tag == "exit";
            if (e.Item.Selected)
            {
                Rectangle pill = new Rectangle(2, 1, itemW - 4, e.Item.Height - 2);
                using (GraphicsPath path = RoundedRect(pill, 7))
                using (SolidBrush bg = new SolidBrush(isDanger ? DangerHoverBg : HoverBg))
                {
                    g.FillPath(bg, path);
                }
                using (SolidBrush bar = new SolidBrush(isDanger ? DangerColor : LimeAccent))
                using (GraphicsPath bp = RoundedRect(new Rectangle(4, 7, 3, e.Item.Height - 14), 2))
                {
                    g.FillPath(bar, bp);
                }
            }

            Color icoCol = isDanger
                ? (e.Item.Selected ? DangerColor : Color.FromArgb(220, 110, 128))
                : (e.Item.Selected ? LimeAccent : TextMuted);
            DrawMenuIcon(g, tag, 15, (e.Item.Height - 14) / 2, icoCol);
        }

        protected override void OnRenderItemText(ToolStripItemTextRenderEventArgs e)
        {
            string tag = e.Item.Tag as string;
            if (tag == "header") return;

            bool isDanger = tag == "exit";
            e.Graphics.TextRenderingHint = TextRenderingHint.ClearTypeGridFit;
            Color col = isDanger
                ? (e.Item.Selected ? DangerColor : Color.FromArgb(248, 165, 178))
                : (e.Item.Selected ? Color.White : TextPrimary);

            Rectangle rect = new Rectangle(38, 0, e.Item.Width - 46, e.Item.Height);
            TextRenderer.DrawText(
                e.Graphics,
                e.Text,
                e.Item.Font,
                rect,
                col,
                TextFormatFlags.VerticalCenter | TextFormatFlags.Left | TextFormatFlags.EndEllipsis
            );
        }

        private static void DrawMenuIcon(Graphics g, string tag, int x, int y, Color col)
        {
            using (Pen pen = new Pen(col, 1.6f))
            {
                pen.StartCap = LineCap.Round;
                pen.EndCap = LineCap.Round;
                pen.LineJoin = LineJoin.Round;

                if (tag == "studio")
                {
                    g.DrawLine(pen, x + 1, y + 3, x + 13, y + 3);
                    g.DrawLine(pen, x + 1, y + 7, x + 13, y + 7);
                    g.DrawLine(pen, x + 1, y + 11, x + 13, y + 11);
                    using (SolidBrush b = new SolidBrush(col))
                    {
                        g.FillEllipse(b, x + 3, y + 1.5f, 3.2f, 3.2f);
                        g.FillEllipse(b, x + 8, y + 5.5f, 3.2f, 3.2f);
                        g.FillEllipse(b, x + 4.5f, y + 9.5f, 3.2f, 3.2f);
                    }
                }
                else if (tag == "hud")
                {
                    g.DrawRectangle(pen, x + 1, y + 2, 12, 8);
                    g.DrawLine(pen, x + 5, y + 12, x + 9, y + 12);
                    g.DrawLine(pen, x + 7, y + 10, x + 7, y + 12);
                }
                else if (tag == "qr")
                {
                    g.DrawRectangle(pen, x + 1, y + 1, 4.5f, 4.5f);
                    g.DrawRectangle(pen, x + 8.5f, y + 1, 4.5f, 4.5f);
                    g.DrawRectangle(pen, x + 1, y + 8.5f, 4.5f, 4.5f);
                    g.DrawLine(pen, x + 9, y + 9, x + 13, y + 9);
                    g.DrawLine(pen, x + 13, y + 9, x + 13, y + 13);
                    g.DrawLine(pen, x + 9, y + 12.5f, x + 11, y + 12.5f);
                }
                else if (tag == "restart")
                {
                    g.DrawArc(pen, x + 1.5f, y + 1.5f, 11, 11, 35, 290);
                    g.DrawLine(pen, x + 10, y + 1.5f, x + 12.5f, y + 4);
                    g.DrawLine(pen, x + 12.5f, y + 4, x + 9.5f, y + 5.2f);
                }
                else if (tag == "exit")
                {
                    g.DrawArc(pen, x + 1.5f, y + 2.5f, 11, 11, -55, 290);
                    g.DrawLine(pen, x + 7, y + 1, x + 7, y + 7);
                }
            }
        }

        private static GraphicsPath RoundedRect(Rectangle r, int radius)
        {
            int d = radius * 2;
            GraphicsPath path = new GraphicsPath();
            path.AddArc(r.X, r.Y, d, d, 180, 90);
            path.AddArc(r.Right - d, r.Y, d, d, 270, 90);
            path.AddArc(r.Right - d, r.Bottom - d, d, d, 0, 90);
            path.AddArc(r.X, r.Bottom - d, d, d, 90, 90);
            path.CloseFigure();
            return path;
        }
    }
}
