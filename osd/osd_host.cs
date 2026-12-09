using System;
using System.Net;
using System.Net.Sockets;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Interop;
using System.Windows.Media;
using System.Windows.Media.Animation;
using System.Windows.Media.Effects;
using System.Windows.Shapes;
using System.Windows.Threading;

namespace MsiDashOsd
{
    public class OsdPreset
    {
        public string Eyebrow;
        public string ShortCat;
        public string Title;
        public Color Accent;
        public int Level;
        public int Steps;
        public string IconType;
        public double SpinSec;
        public int Percent = -1;
    }

    public class OsdWindow : Window
    {
        private const int GWL_EXSTYLE = -20;
        private const int WS_EX_TRANSPARENT = 0x00000020;
        private const int WS_EX_TOOLWINDOW = 0x00000080;
        private const int WS_EX_NOACTIVATE = 0x08000000;
        private const int WS_EX_TOPMOST = 0x00000008;

        [DllImport("user32.dll", EntryPoint = "GetWindowLongPtrW")]
        private static extern IntPtr GetWindowLongPtr64(IntPtr hWnd, int nIndex);

        [DllImport("user32.dll", EntryPoint = "SetWindowLongPtrW")]
        private static extern IntPtr SetWindowLongPtr64(IntPtr hWnd, int nIndex, IntPtr dwNewLong);

        [DllImport("user32.dll", SetLastError = true)]
        private static extern bool SetWindowPos(
            IntPtr hWnd, IntPtr hWndInsertAfter,
            int X, int Y, int cx, int cy, uint uFlags);

        private static readonly IntPtr HWND_TOPMOST = new IntPtr(-1);
        private const uint SWP_NOSIZE = 0x0001;
        private const uint SWP_NOMOVE = 0x0002;
        private const uint SWP_NOACTIVATE = 0x0010;
        private const uint SWP_SHOWWINDOW = 0x0040;

        // Shared transform + root container
        private readonly Grid _root;
        private readonly Border _cardHost;
        private readonly ScaleTransform _scale;
        private readonly TranslateTransform _slide;
        private readonly DispatcherTimer _hideTimer;

        // Active animated icon rotate reference (if fan)
        private RotateTransform _activeSpin = null;

        private string _currentStyle = "capsule"; // capsule | rog | minimal | notch
        private bool _isShowing = false;
        private bool _isHiding = false;

        public OsdWindow()
        {
            WindowStyle = WindowStyle.None;
            AllowsTransparency = true;
            Background = Brushes.Transparent;
            Topmost = true;
            ShowInTaskbar = false;
            ShowActivated = false;
            Focusable = false;
            ResizeMode = ResizeMode.NoResize;
            SizeToContent = SizeToContent.WidthAndHeight;
            UseLayoutRounding = true;
            SnapsToDevicePixels = true;

            TextOptions.SetTextFormattingMode(this, TextFormattingMode.Ideal);
            TextOptions.SetTextRenderingMode(this, TextRenderingMode.Grayscale);
            RenderOptions.SetBitmapScalingMode(this, BitmapScalingMode.HighQuality);

            _root = new Grid();
            _root.Margin = new Thickness(34, 26, 34, 34);
            _root.Background = Brushes.Transparent;
            _root.IsHitTestVisible = false;

            _scale = new ScaleTransform(0.88, 0.88);
            _slide = new TranslateTransform(0, 14);
            TransformGroup tg = new TransformGroup();
            tg.Children.Add(_scale);
            tg.Children.Add(_slide);

            _cardHost = new Border();
            _cardHost.Background = Brushes.Transparent;
            _cardHost.RenderTransformOrigin = new Point(0.5, 0.5);
            _cardHost.RenderTransform = tg;
            _cardHost.Opacity = 0;

            _root.Children.Add(_cardHost);
            Content = _root;

            _hideTimer = new DispatcherTimer();
            _hideTimer.Interval = TimeSpan.FromMilliseconds(1850);
            _hideTimer.Tick += OnHideTimerTick;

            SourceInitialized += OnSourceInitialized;
        }

        private void OnSourceInitialized(object sender, EventArgs e)
        {
            IntPtr hwnd = new WindowInteropHelper(this).Handle;
            IntPtr ex = GetWindowLongPtr64(hwnd, GWL_EXSTYLE);
            long newEx = ex.ToInt64() | WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE | WS_EX_TOPMOST;
            SetWindowLongPtr64(hwnd, GWL_EXSTYLE, new IntPtr(newEx));
        }

        public void SetStyle(string style)
        {
            string s = (style ?? "capsule").Trim().ToLowerInvariant();
            if (s == "capsule" || s == "rog" || s == "minimal" || s == "notch")
            {
                _currentStyle = s;
            }
        }

        private void PositionWindow()
        {
            Measure(new Size(double.PositiveInfinity, double.PositiveInfinity));
            UpdateLayout();
            Rect wa = SystemParameters.WorkArea;
            double w = DesiredSize.Width > 80 ? DesiredSize.Width : (ActualWidth > 80 ? ActualWidth : 320);
            double h = DesiredSize.Height > 80 ? DesiredSize.Height : (ActualHeight > 80 ? ActualHeight : 120);
            Left = wa.Left + (wa.Width - w) * 0.5;
            if (_currentStyle == "notch")
            {
                // Top-Center Dynamic Island position
                Top = wa.Top - 8;
            }
            else
            {
                // Bottom-Center above taskbar
                Top = wa.Bottom - h - 10;
            }
        }

        private static Geometry GetIconGeometry(string iconType)
        {
            if (iconType == "fan")
            {
                return Geometry.Parse(
                    "M12,10.5 A1.5,1.5 0 1,0 12,13.5 A1.5,1.5 0 1,0 12,10.5 Z " +
                    "M12,9.2 C10.6,6.2 11.2,2.2 14.5,2.0 C17.2,1.8 18.2,4.8 16.4,7.0 C15.2,8.4 13.5,9.0 12,9.2 Z " +
                    "M14.8,12 C17.8,10.6 21.8,11.2 22.0,14.5 C22.2,17.2 19.2,18.2 17.0,16.4 C15.6,15.2 15.0,13.5 14.8,12 Z " +
                    "M12,14.8 C13.4,17.8 12.8,21.8 9.5,22.0 C6.8,22.2 5.8,19.2 7.6,17.0 C8.8,15.6 10.5,15.0 12,14.8 Z " +
                    "M9.2,12 C6.2,13.4 2.2,12.8 2.0,9.5 C1.8,6.8 4.8,5.8 7.0,7.6 C8.4,8.8 9.0,10.5 9.2,12 Z"
                );
            }
            if (iconType == "power")
            {
                return Geometry.Parse("M13.5,2 L4.5,13.5 L11.2,13.5 L9.8,22 L19.5,10.2 L12.8,10.2 Z");
            }
            if (iconType == "brightness")
            {
                return Geometry.Parse(
                    "M12,7.5 A4.5,4.5 0 1,0 12,16.5 A4.5,4.5 0 1,0 12,7.5 Z " +
                    "M11,2 L13,2 L13,5.2 L11,5.2 Z " +
                    "M11,18.8 L13,18.8 L13,22 L11,22 Z " +
                    "M2,11 L5.2,11 L5.2,13 L2,13 Z " +
                    "M18.8,11 L22,11 L22,13 L18.8,13 Z " +
                    "M4.2,5.6 L5.6,4.2 L7.9,6.5 L6.5,7.9 Z " +
                    "M16.1,17.5 L17.5,16.1 L19.8,18.4 L18.4,19.8 Z " +
                    "M16.1,6.5 L18.4,4.2 L19.8,5.6 L17.5,7.9 Z " +
                    "M4.2,18.4 L6.5,16.1 L7.9,17.5 L5.6,19.8 Z"
                );
            }
            if (iconType == "volume")
            {
                return Geometry.Parse(
                    "M3,9 L7.5,9 L13,4.2 L13,19.8 L7.5,15 L3,15 Z " +
                    "M15.8,8.5 C17.1,9.5 17.8,10.7 17.8,12 C17.8,13.3 17.1,14.5 15.8,15.5 L14.6,14.1 C15.4,13.5 15.8,12.8 15.8,12 C15.8,11.2 15.4,10.5 14.6,9.9 Z " +
                    "M18.2,6.0 C20.2,7.6 21.3,9.7 21.3,12 C21.3,14.3 20.2,16.4 18.2,18.0 L17.0,16.6 C18.5,15.4 19.3,13.8 19.3,12 C19.3,10.2 18.5,8.6 17.0,7.4 Z"
                );
            }
            if (iconType == "mute")
            {
                return Geometry.Parse(
                    "M3,9 L7.5,9 L13,4.2 L13,19.8 L7.5,15 L3,15 Z " +
                    "M15.4,9.2 L16.8,7.8 L18.9,9.9 L21.0,7.8 L22.4,9.2 L20.3,11.3 L22.4,13.4 L21.0,14.8 L18.9,12.7 L16.8,14.8 L15.4,13.4 L17.5,11.3 Z"
                );
            }
            if (iconType == "mic")
            {
                return Geometry.Parse(
                    "M9,5 A3,3 0 0,1 15,5 L15,11 A3,3 0 0,1 9,11 Z " +
                    "M5.5,10.5 L7.5,10.5 A4.5,4.5 0 0,0 16.5,10.5 L18.5,10.5 A6.5,6.5 0 0,1 13,16.9 L13,20 L16,20 L16,22 L8,22 L8,20 L11,20 L11,16.9 A6.5,6.5 0 0,1 5.5,10.5 Z"
                );
            }
            if (iconType == "mic_mute")
            {
                return Geometry.Parse(
                    "M9,5 A3,3 0 0,1 15,5 L15,11 A3,3 0 0,1 9,11 Z " +
                    "M3.3,4.7 L4.7,3.3 L20.7,19.3 L19.3,20.7 Z " +
                    "M11,17.5 L13,17.5 L13,20 L16,20 L16,22 L8,22 L8,20 L11,20 Z"
                );
            }
            if (iconType == "night")
            {
                return Geometry.Parse(
                    "M20.5,13.5 A8.5,8.5 0 1,1 10.5,3.5 A6.6,6.6 0 0,0 20.5,13.5 Z"
                );
            }
            if (iconType == "project")
            {
                return Geometry.Parse(
                    "M2,4 L14,4 L14,13 L2,13 Z M4,6 L4,11 L12,11 L12,6 Z " +
                    "M10,11 L22,11 L22,20 L10,20 Z M12,13 L12,18 L20,18 L20,13 Z"
                );
            }
            if (iconType == "media_play")
            {
                return Geometry.Parse("M7,4.5 L20,12 L7,19.5 Z");
            }
            if (iconType == "media_next")
            {
                return Geometry.Parse("M5,5 L14.5,12 L5,19 Z M16,5 L19,5 L19,19 L16,19 Z");
            }
            if (iconType == "media_prev")
            {
                return Geometry.Parse("M5,5 L8,5 L8,19 L5,19 Z M19,5 L9.5,12 L19,19 Z");
            }
            if (iconType == "sys")
            {
                return Geometry.Parse(
                    "M11,2 L13,2 L13,12 L11,12 Z " +
                    "M6.3,5.2 L7.7,6.7 A6.5,6.5 0 1,0 16.3,6.7 L17.7,5.2 A8.5,8.5 0 1,1 6.3,5.2 Z"
                );
            }
            return Geometry.Parse(
                "M3,17.5 L21,17.5 A1.5,1.5 0 0,1 21,20.5 L3,20.5 A1.5,1.5 0 0,1 3,17.5 Z " +
                "M11,4 L13,4 L13,11 L11,11 Z " +
                "M5.2,6.6 L6.8,5.4 L10.2,11.2 L8.6,12.4 Z " +
                "M18.8,6.6 L17.2,5.4 L13.8,11.2 L15.4,12.4 Z " +
                "M2.0,12.4 L3.0,10.8 L7.6,13.4 L6.6,15.0 Z " +
                "M22.0,12.4 L21.0,10.8 L16.4,13.4 L17.4,15.0 Z"
            );
        }

        private static OsdPreset ResolvePreset(string cat, string val)
        {
            string rawVal = (val ?? "").Trim();
            cat = (cat ?? "").Trim().ToLowerInvariant();
            val = rawVal.ToLowerInvariant();

            if (cat == "fan")
            {
                if (val == "silent") return new OsdPreset { Eyebrow = "FAN PROFILE", ShortCat = "FAN", Title = "Silent", Accent = Color.FromRgb(52, 211, 153), Level = 1, Steps = 3, IconType = "fan", SpinSec = 1.9 };
                if (val == "turbo") return new OsdPreset { Eyebrow = "FAN PROFILE", ShortCat = "FAN", Title = "Turbo", Accent = Color.FromRgb(255, 77, 79), Level = 3, Steps = 3, IconType = "fan", SpinSec = 0.42 };
                return new OsdPreset { Eyebrow = "FAN PROFILE", ShortCat = "FAN", Title = "Balanced", Accent = Color.FromRgb(0, 229, 255), Level = 2, Steps = 3, IconType = "fan", SpinSec = 0.95 };
            }
            if (cat == "power")
            {
                if (val == "minimal") return new OsdPreset { Eyebrow = "POWER PLAN", ShortCat = "POWER", Title = "Minimal Power", Accent = Color.FromRgb(52, 211, 153), Level = 1, Steps = 3, IconType = "power", SpinSec = 0 };
                if (val == "ultimate") return new OsdPreset { Eyebrow = "POWER PLAN", ShortCat = "POWER", Title = "Ultimate Power", Accent = Color.FromRgb(255, 179, 0), Level = 3, Steps = 3, IconType = "power", SpinSec = 0 };
                return new OsdPreset { Eyebrow = "POWER PLAN", ShortCat = "POWER", Title = "Balanced", Accent = Color.FromRgb(0, 229, 255), Level = 2, Steps = 3, IconType = "power", SpinSec = 0 };
            }
            if (cat == "kbd")
            {
                if (val == "0") return new OsdPreset { Eyebrow = "KEYBOARD LIGHT", ShortCat = "KBD", Title = "Off", Accent = Color.FromRgb(148, 163, 184), Level = 0, Steps = 3, IconType = "kbd", SpinSec = 0 };
                if (val == "1") return new OsdPreset { Eyebrow = "KEYBOARD LIGHT", ShortCat = "KBD", Title = "Low", Accent = Color.FromRgb(0, 229, 255), Level = 1, Steps = 3, IconType = "kbd", SpinSec = 0 };
                if (val == "2") return new OsdPreset { Eyebrow = "KEYBOARD LIGHT", ShortCat = "KBD", Title = "Medium", Accent = Color.FromRgb(255, 179, 0), Level = 2, Steps = 3, IconType = "kbd", SpinSec = 0 };
                return new OsdPreset { Eyebrow = "KEYBOARD LIGHT", ShortCat = "KBD", Title = "High", Accent = Color.FromRgb(255, 107, 53), Level = 3, Steps = 3, IconType = "kbd", SpinSec = 0 };
            }
            if (cat == "brightness")
            {
                int pct = 50;
                int.TryParse(val, out pct);
                pct = Math.Max(0, Math.Min(100, pct));
                int lvl = pct == 0 ? 0 : (pct <= 33 ? 1 : (pct <= 66 ? 2 : 3));
                return new OsdPreset
                {
                    Eyebrow = "BRIGHTNESS", ShortCat = "BRIGHT", Title = pct + "%",
                    Accent = Color.FromRgb(255, 196, 0), Level = lvl, Steps = 3,
                    IconType = "brightness", SpinSec = 0, Percent = pct
                };
            }
            if (cat == "volume")
            {
                if (val == "mute" || val == "muted")
                {
                    return new OsdPreset
                    {
                        Eyebrow = "VOLUME", ShortCat = "VOL", Title = "Muted",
                        Accent = Color.FromRgb(255, 77, 79), Level = 0, Steps = 3,
                        IconType = "mute", SpinSec = 0, Percent = 0
                    };
                }
                int pct = 50;
                int.TryParse(val, out pct);
                pct = Math.Max(0, Math.Min(100, pct));
                bool isZero = (pct == 0);
                int lvl = isZero ? 0 : (pct <= 33 ? 1 : (pct <= 66 ? 2 : 3));
                return new OsdPreset
                {
                    Eyebrow = "VOLUME", ShortCat = "VOL", Title = isZero ? "Muted" : (pct + "%"),
                    Accent = isZero ? Color.FromRgb(255, 77, 79) : Color.FromRgb(0, 229, 255),
                    Level = lvl, Steps = 3,
                    IconType = isZero ? "mute" : "volume", SpinSec = 0, Percent = pct
                };
            }
            if (cat == "mic")
            {
                bool muted = (val == "mute" || val == "muted" || val == "off" || val == "1" || val == "true");
                return new OsdPreset
                {
                    Eyebrow = "MICROPHONE", ShortCat = "MIC", Title = muted ? "Muted" : "Active",
                    Accent = muted ? Color.FromRgb(255, 77, 79) : Color.FromRgb(52, 211, 153),
                    Level = muted ? 0 : 3, Steps = 3,
                    IconType = muted ? "mic_mute" : "mic", SpinSec = 0
                };
            }
            if (cat == "night")
            {
                bool on = (val == "on" || val == "1" || val == "true" || val == "enabled");
                return new OsdPreset
                {
                    Eyebrow = "NIGHT LIGHT", ShortCat = "NIGHT", Title = on ? "Enabled" : "Disabled",
                    Accent = on ? Color.FromRgb(255, 179, 0) : Color.FromRgb(148, 163, 184),
                    Level = on ? 3 : 0, Steps = 3,
                    IconType = "night", SpinSec = 0
                };
            }
            if (cat == "output")
            {
                string devName = string.IsNullOrEmpty(rawVal) ? "Default Audio" : rawVal;
                if (devName.Length > 20) devName = devName.Substring(0, 20);
                return new OsdPreset
                {
                    Eyebrow = "AUDIO OUTPUT", ShortCat = "AUDIO", Title = devName,
                    Accent = Color.FromRgb(0, 229, 255),
                    Level = 3, Steps = 3,
                    IconType = "volume", SpinSec = 0
                };
            }
            if (cat == "project")
            {
                string title = "Extend";
                int lvl = 2;
                if (val == "internal" || val == "pc") { title = "PC Screen Only"; lvl = 1; }
                else if (val == "clone" || val == "duplicate") { title = "Duplicate"; lvl = 2; }
                else if (val == "external" || val == "second") { title = "Second Screen"; lvl = 3; }
                return new OsdPreset
                {
                    Eyebrow = "PROJECT DISPLAY", ShortCat = "PROJ", Title = title,
                    Accent = Color.FromRgb(0, 229, 255),
                    Level = lvl, Steps = 3,
                    IconType = "project", SpinSec = 0
                };
            }
            if (cat == "media")
            {
                string title = "Play / Pause";
                string ico = "media_play";
                int lvl = 2;
                if (val == "prev") { title = "Previous"; ico = "media_prev"; lvl = 1; }
                else if (val == "next") { title = "Next Track"; ico = "media_next"; lvl = 3; }
                return new OsdPreset
                {
                    Eyebrow = "MEDIA", ShortCat = "MEDIA", Title = title,
                    Accent = Color.FromRgb(192, 132, 252),
                    Level = lvl, Steps = 3,
                    IconType = ico, SpinSec = 0
                };
            }
            if (cat == "sys")
            {
                string title = string.IsNullOrEmpty(rawVal) ? "System" : rawVal;
                Color acc = Color.FromRgb(0, 229, 255);
                int lvl = 2;
                if (val == "disp_off") { title = "Display Off"; acc = Color.FromRgb(148, 163, 184); lvl = 0; }
                else if (val == "disp_on") { title = "Display Wake"; acc = Color.FromRgb(52, 211, 153); lvl = 3; }
                else if (val == "snip") { title = "Screenshot"; acc = Color.FromRgb(0, 229, 255); lvl = 3; }
                else if (val == "sleep") { title = "Sleeping..."; acc = Color.FromRgb(255, 77, 79); lvl = 0; }
                else if (val == "lock") { title = "Locking PC"; acc = Color.FromRgb(255, 179, 0); lvl = 1; }
                return new OsdPreset
                {
                    Eyebrow = "SYSTEM", ShortCat = "SYS", Title = title,
                    Accent = acc, Level = lvl, Steps = 3,
                    IconType = "sys", SpinSec = 0
                };
            }
            return new OsdPreset { Eyebrow = cat.ToUpperInvariant(), ShortCat = cat.ToUpperInvariant(), Title = rawVal, Accent = Color.FromRgb(0, 229, 255), Level = 2, Steps = 3, IconType = "power", SpinSec = 0 };
        }

        private Path CreateIconPath(OsdPreset p, double size, out RotateTransform spin)
        {
            spin = new RotateTransform(0, size * 0.5, size * 0.5);
            Path path = new Path();
            path.Width = size;
            path.Height = size;
            path.Stretch = Stretch.Uniform;
            path.Data = GetIconGeometry(p.IconType);
            path.Fill = new SolidColorBrush(p.Accent);
            path.HorizontalAlignment = HorizontalAlignment.Center;
            path.VerticalAlignment = VerticalAlignment.Center;
            path.RenderTransform = spin;
            return path;
        }

        // -------------------------------------------------------------------
        // STYLE 1: CAPSULE (Obsidian Glass Stadium Pill — Saved Original)
        // -------------------------------------------------------------------
        private UIElement BuildCapsule(OsdPreset p, out RotateTransform spin)
        {
            Border pill = new Border();
            pill.MinWidth = 232;
            pill.Height = 60;
            pill.CornerRadius = new CornerRadius(30);
            pill.BorderThickness = new Thickness(1);

            LinearGradientBrush bg = new LinearGradientBrush { StartPoint = new Point(0, 0), EndPoint = new Point(0, 1) };
            bg.GradientStops.Add(new GradientStop(Color.FromArgb(242, 22, 26, 36), 0.0));
            bg.GradientStops.Add(new GradientStop(Color.FromArgb(248, 10, 12, 18), 1.0));
            pill.Background = bg;

            LinearGradientBrush rim = new LinearGradientBrush { StartPoint = new Point(0, 0), EndPoint = new Point(0, 1) };
            rim.GradientStops.Add(new GradientStop(Color.FromArgb(52, 255, 255, 255), 0.0));
            rim.GradientStops.Add(new GradientStop(Color.FromArgb(14, 255, 255, 255), 1.0));
            pill.BorderBrush = rim;
            pill.Effect = new DropShadowEffect { Color = Colors.Black, BlurRadius = 26, ShadowDepth = 6, Direction = 270, Opacity = 0.62 };

            Grid inner = new Grid();
            inner.SizeChanged += (s, ev) =>
            {
                inner.Clip = new RectangleGeometry(new Rect(0, 0, inner.ActualWidth, inner.ActualHeight), 29.0, 29.0);
            };

            Ellipse glow = new Ellipse { Width = 128, Height = 128, HorizontalAlignment = HorizontalAlignment.Left, VerticalAlignment = VerticalAlignment.Center, Margin = new Thickness(-34, 0, 0, 0) };
            RadialGradientBrush gb = new RadialGradientBrush();
            gb.GradientStops.Add(new GradientStop(Color.FromArgb(68, p.Accent.R, p.Accent.G, p.Accent.B), 0.0));
            gb.GradientStops.Add(new GradientStop(Color.FromArgb(0, p.Accent.R, p.Accent.G, p.Accent.B), 1.0));
            glow.Fill = gb;
            inner.Children.Add(glow);

            Grid content = new Grid { Margin = new Thickness(10, 0, 20, 0) };
            content.ColumnDefinitions.Add(new ColumnDefinition { Width = GridLength.Auto });
            content.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });
            content.ColumnDefinitions.Add(new ColumnDefinition { Width = GridLength.Auto });

            Border badge = new Border
            {
                Width = 40, Height = 40, CornerRadius = new CornerRadius(20), BorderThickness = new Thickness(1),
                VerticalAlignment = VerticalAlignment.Center, Margin = new Thickness(0, 0, 13, 0),
                Background = new SolidColorBrush(Color.FromArgb(34, p.Accent.R, p.Accent.G, p.Accent.B)),
                BorderBrush = new SolidColorBrush(Color.FromArgb(95, p.Accent.R, p.Accent.G, p.Accent.B)),
                Child = CreateIconPath(p, 22, out spin)
            };
            Grid.SetColumn(badge, 0);
            content.Children.Add(badge);

            StackPanel texts = new StackPanel { VerticalAlignment = VerticalAlignment.Center, Margin = new Thickness(0, 0, 18, 0) };
            texts.Children.Add(new TextBlock
            {
                Text = p.Eyebrow, FontFamily = new FontFamily("Segoe UI Variable Text, Segoe UI"), FontSize = 9.5,
                FontWeight = FontWeights.SemiBold, Foreground = new SolidColorBrush(Color.FromArgb(200, 148, 163, 184)),
                Margin = new Thickness(0, 0, 0, 1)
            });
            texts.Children.Add(new TextBlock
            {
                Text = p.Title, FontFamily = new FontFamily("Segoe UI Variable Display, Segoe UI"), FontSize = 14.5,
                FontWeight = FontWeights.Bold, Foreground = new SolidColorBrush(Color.FromRgb(248, 250, 252))
            });
            Grid.SetColumn(texts, 1);
            content.Children.Add(texts);

            if (p.Percent >= 0)
            {
                double trackW = 84.0;
                Border track = new Border
                {
                    Width = trackW, Height = 6, CornerRadius = new CornerRadius(3),
                    VerticalAlignment = VerticalAlignment.Center,
                    Background = new SolidColorBrush(Color.FromArgb(42, 255, 255, 255)),
                    HorizontalAlignment = HorizontalAlignment.Left
                };
                Border fill = new Border
                {
                    Width = Math.Max(0, trackW * p.Percent / 100.0), Height = 6,
                    CornerRadius = new CornerRadius(3),
                    HorizontalAlignment = HorizontalAlignment.Left,
                    Background = new SolidColorBrush(p.Accent)
                };
                track.Child = fill;
                Grid.SetColumn(track, 2);
                content.Children.Add(track);
            }
            else
            {
                StackPanel dots = new StackPanel { Orientation = Orientation.Horizontal, VerticalAlignment = VerticalAlignment.Center };
                for (int i = 0; i < 3; i++)
                {
                    bool active = i < p.Level;
                    bool isCur = (i == p.Level - 1);
                    dots.Children.Add(new Border
                    {
                        Width = isCur ? 16 : 6, Height = 6, CornerRadius = new CornerRadius(3),
                        Margin = new Thickness(i == 0 ? 0 : 4.5, 0, 0, 0),
                        Background = active ? new SolidColorBrush(p.Accent) : new SolidColorBrush(Color.FromArgb(38, 255, 255, 255))
                    });
                }
                Grid.SetColumn(dots, 2);
                content.Children.Add(dots);
            }

            inner.Children.Add(content);
            pill.Child = inner;
            return pill;
        }

        // -------------------------------------------------------------------
        // STYLE 2: ROG (Cyberpunk Tactical HUD — Chamfered Glass + Neon Bar)
        // -------------------------------------------------------------------
        private UIElement BuildRog(OsdPreset p, out RotateTransform spin)
        {
            Grid host = new Grid { MinWidth = 264, Height = 64 };
            host.Effect = new DropShadowEffect { Color = Colors.Black, BlurRadius = 24, ShadowDepth = 6, Direction = 270, Opacity = 0.7 };

            // Chamfered 45-deg tactical card background + subtle neon border
            Path frame = new Path();
            LinearGradientBrush bg = new LinearGradientBrush { StartPoint = new Point(0, 0), EndPoint = new Point(1, 1) };
            bg.GradientStops.Add(new GradientStop(Color.FromArgb(245, 16, 19, 27), 0.0));
            bg.GradientStops.Add(new GradientStop(Color.FromArgb(248, 8, 10, 15), 1.0));
            frame.Fill = bg;
            frame.Stroke = new SolidColorBrush(Color.FromArgb(135, p.Accent.R, p.Accent.G, p.Accent.B));
            frame.StrokeThickness = 1.2;

            // Left glowing neon edge bar
            Border neonBar = new Border
            {
                Width = 4, Height = 36, CornerRadius = new CornerRadius(2),
                HorizontalAlignment = HorizontalAlignment.Left, VerticalAlignment = VerticalAlignment.Center,
                Margin = new Thickness(12, 0, 0, 0),
                Background = new SolidColorBrush(p.Accent),
                Effect = new DropShadowEffect { Color = p.Accent, BlurRadius = 14, ShadowDepth = 0, Opacity = 0.95 }
            };

            host.SizeChanged += (s, ev) =>
            {
                double w = host.ActualWidth;
                double h = host.ActualHeight;
                double cut = 13.0;
                PathFigure fig = new PathFigure { StartPoint = new Point(cut, 0), IsClosed = true };
                fig.Segments.Add(new LineSegment(new Point(w, 0), true));
                fig.Segments.Add(new LineSegment(new Point(w, h - cut), true));
                fig.Segments.Add(new LineSegment(new Point(w - cut, h), true));
                fig.Segments.Add(new LineSegment(new Point(0, h), true));
                fig.Segments.Add(new LineSegment(new Point(0, cut), true));
                PathGeometry geo = new PathGeometry();
                geo.Figures.Add(fig);
                frame.Data = geo;
            };

            host.Children.Add(frame);
            host.Children.Add(neonBar);

            Grid content = new Grid { Margin = new Thickness(26, 0, 20, 0) };
            content.ColumnDefinitions.Add(new ColumnDefinition { Width = GridLength.Auto });
            content.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });
            content.ColumnDefinitions.Add(new ColumnDefinition { Width = GridLength.Auto });

            Path icon = CreateIconPath(p, 25, out spin);
            icon.Margin = new Thickness(0, 0, 14, 0);
            icon.Effect = new DropShadowEffect { Color = p.Accent, BlurRadius = 10, ShadowDepth = 0, Opacity = 0.6 };
            Grid.SetColumn(icon, 0);
            content.Children.Add(icon);

            StackPanel texts = new StackPanel { VerticalAlignment = VerticalAlignment.Center, Margin = new Thickness(0, 0, 16, 0) };
            texts.Children.Add(new TextBlock
            {
                Text = "// " + p.Eyebrow, FontFamily = new FontFamily("Consolas, Segoe UI"), FontSize = 9.5,
                FontWeight = FontWeights.Bold, Foreground = new SolidColorBrush(p.Accent),
                Margin = new Thickness(0, 0, 0, 1)
            });
            texts.Children.Add(new TextBlock
            {
                Text = p.Title.ToUpperInvariant(), FontFamily = new FontFamily("Segoe UI Variable Display, Segoe UI"),
                FontSize = 14.5, FontWeight = FontWeights.Black, Foreground = new SolidColorBrush(Color.FromRgb(248, 250, 252))
            });
            Grid.SetColumn(texts, 1);
            content.Children.Add(texts);

            if (p.Percent >= 0)
            {
                double trackW = 86.0;
                Border track = new Border
                {
                    Width = trackW, Height = 7, CornerRadius = new CornerRadius(2),
                    VerticalAlignment = VerticalAlignment.Center,
                    Background = new SolidColorBrush(Color.FromArgb(38, 255, 255, 255))
                };
                track.Child = new Border
                {
                    Width = Math.Max(0, trackW * p.Percent / 100.0), Height = 7,
                    CornerRadius = new CornerRadius(2),
                    HorizontalAlignment = HorizontalAlignment.Left,
                    Background = new SolidColorBrush(p.Accent)
                };
                Grid.SetColumn(track, 2);
                content.Children.Add(track);
            }
            else
            {
                // Slanted tactical 3-bar gauge
                StackPanel bars = new StackPanel { Orientation = Orientation.Horizontal, VerticalAlignment = VerticalAlignment.Center };
                for (int i = 0; i < 3; i++)
                {
                    bool active = i < p.Level;
                    Border b = new Border
                    {
                        Width = 7, Height = 12 + i * 5, CornerRadius = new CornerRadius(1.5),
                        VerticalAlignment = VerticalAlignment.Bottom,
                        Margin = new Thickness(i == 0 ? 0 : 4, 0, 0, 0),
                        RenderTransform = new SkewTransform(-14, 0),
                        Background = active ? new SolidColorBrush(p.Accent) : new SolidColorBrush(Color.FromArgb(35, 255, 255, 255))
                    };
                    bars.Children.Add(b);
                }
                Grid.SetColumn(bars, 2);
                content.Children.Add(bars);
            }

            host.Children.Add(content);
            return host;
        }

        // -------------------------------------------------------------------
        // STYLE 3: MINIMAL (Apple / Windows 11 Clean Frosted Card)
        // -------------------------------------------------------------------
        private UIElement BuildMinimal(OsdPreset p, out RotateTransform spin)
        {
            Border card = new Border
            {
                MinWidth = 224, CornerRadius = new CornerRadius(16), BorderThickness = new Thickness(1),
                Padding = new Thickness(16, 12, 18, 12),
                Background = new SolidColorBrush(Color.FromArgb(236, 24, 26, 31)),
                BorderBrush = new SolidColorBrush(Color.FromArgb(44, 255, 255, 255)),
                Effect = new DropShadowEffect { Color = Colors.Black, BlurRadius = 28, ShadowDepth = 8, Direction = 270, Opacity = 0.55 }
            };

            StackPanel outer = new StackPanel();

            Grid row = new Grid();
            row.ColumnDefinitions.Add(new ColumnDefinition { Width = GridLength.Auto });
            row.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });

            Path icon = CreateIconPath(p, 22, out spin);
            icon.Margin = new Thickness(0, 0, 12, 0);
            Grid.SetColumn(icon, 0);
            row.Children.Add(icon);

            StackPanel texts = new StackPanel { VerticalAlignment = VerticalAlignment.Center };
            texts.Children.Add(new TextBlock
            {
                Text = p.Title, FontFamily = new FontFamily("Segoe UI Variable Display, Segoe UI"),
                FontSize = 14.0, FontWeight = FontWeights.SemiBold, Foreground = new SolidColorBrush(Color.FromRgb(245, 247, 250))
            });
            texts.Children.Add(new TextBlock
            {
                Text = p.Eyebrow.ToLowerInvariant().Replace("fan profile", "Fan Profile").Replace("power plan", "Power Plan").Replace("keyboard light", "Keyboard Backlight").Replace("brightness", "Brightness").Replace("volume", "Volume"),
                FontFamily = new FontFamily("Segoe UI Variable Text, Segoe UI"), FontSize = 10.5,
                Foreground = new SolidColorBrush(Color.FromArgb(185, 160, 170, 186))
            });
            Grid.SetColumn(texts, 1);
            row.Children.Add(texts);
            outer.Children.Add(row);

            if (p.Percent >= 0)
            {
                Border track = new Border
                {
                    Margin = new Thickness(0, 10, 0, 0), Height = 4, CornerRadius = new CornerRadius(2),
                    Background = new SolidColorBrush(Color.FromArgb(36, 255, 255, 255))
                };
                Grid fillGrid = new Grid();
                fillGrid.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(Math.Max(0.001, p.Percent), GridUnitType.Star) });
                fillGrid.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(Math.Max(0.001, 100 - p.Percent), GridUnitType.Star) });
                if (p.Percent > 0)
                {
                    Border fill = new Border { CornerRadius = new CornerRadius(2), Background = new SolidColorBrush(p.Accent) };
                    Grid.SetColumn(fill, 0);
                    fillGrid.Children.Add(fill);
                }
                track.Child = fillGrid;
                outer.Children.Add(track);
            }
            else
            {
                // Clean thin 3-segment Apple-style progress strip at bottom
                Grid barGrid = new Grid { Margin = new Thickness(0, 10, 0, 0), Height = 4 };
                for (int i = 0; i < 3; i++)
                {
                    barGrid.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });
                    bool active = i < p.Level;
                    Border seg = new Border
                    {
                        CornerRadius = new CornerRadius(2),
                        Margin = new Thickness(i == 0 ? 0 : 4, 0, 0, 0),
                        Background = active ? new SolidColorBrush(p.Accent) : new SolidColorBrush(Color.FromArgb(36, 255, 255, 255))
                    };
                    Grid.SetColumn(seg, i);
                    barGrid.Children.Add(seg);
                }
                outer.Children.Add(barGrid);
            }

            card.Child = outer;
            return card;
        }

        // -------------------------------------------------------------------
        // STYLE 4: NOTCH (Slim Top-Center Dynamic Island)
        // -------------------------------------------------------------------
        private UIElement BuildNotch(OsdPreset p, out RotateTransform spin)
        {
            Border pill = new Border
            {
                Height = 42, CornerRadius = new CornerRadius(21), BorderThickness = new Thickness(1),
                Padding = new Thickness(12, 0, 16, 0),
                Background = new SolidColorBrush(Color.FromArgb(248, 6, 7, 10)),
                BorderBrush = new SolidColorBrush(Color.FromArgb(46, 255, 255, 255)),
                Effect = new DropShadowEffect { Color = Colors.Black, BlurRadius = 22, ShadowDepth = 5, Direction = 270, Opacity = 0.7 }
            };

            StackPanel row = new StackPanel { Orientation = Orientation.Horizontal, VerticalAlignment = VerticalAlignment.Center };

            Path icon = CreateIconPath(p, 18, out spin);
            icon.Margin = new Thickness(0, 0, 9, 0);
            row.Children.Add(icon);

            row.Children.Add(new TextBlock
            {
                Text = p.ShortCat, FontFamily = new FontFamily("Segoe UI Variable Text, Segoe UI"),
                FontSize = 10.5, FontWeight = FontWeights.Bold, VerticalAlignment = VerticalAlignment.Center,
                Foreground = new SolidColorBrush(Color.FromArgb(185, 148, 163, 184)),
                Margin = new Thickness(0, 0, 7, 0)
            });

            row.Children.Add(new Ellipse
            {
                Width = 3.5, Height = 3.5, VerticalAlignment = VerticalAlignment.Center,
                Fill = new SolidColorBrush(Color.FromArgb(110, 255, 255, 255)),
                Margin = new Thickness(0, 0, 7, 0)
            });

            row.Children.Add(new TextBlock
            {
                Text = p.Title, FontFamily = new FontFamily("Segoe UI Variable Display, Segoe UI"),
                FontSize = 13.0, FontWeight = FontWeights.Bold, VerticalAlignment = VerticalAlignment.Center,
                Foreground = new SolidColorBrush(Color.FromRgb(248, 250, 252)),
                Margin = new Thickness(0, 0, 12, 0)
            });

            if (p.Percent >= 0)
            {
                double trackW = 58.0;
                Border track = new Border
                {
                    Width = trackW, Height = 5, CornerRadius = new CornerRadius(2.5),
                    VerticalAlignment = VerticalAlignment.Center,
                    Background = new SolidColorBrush(Color.FromArgb(42, 255, 255, 255))
                };
                track.Child = new Border
                {
                    Width = Math.Max(0, trackW * p.Percent / 100.0), Height = 5,
                    CornerRadius = new CornerRadius(2.5),
                    HorizontalAlignment = HorizontalAlignment.Left,
                    Background = new SolidColorBrush(p.Accent)
                };
                row.Children.Add(track);
            }
            else
            {
                // Glowing status dot
                row.Children.Add(new Ellipse
                {
                    Width = 7, Height = 7, VerticalAlignment = VerticalAlignment.Center,
                    Fill = new SolidColorBrush(p.Accent),
                    Effect = new DropShadowEffect { Color = p.Accent, BlurRadius = 8, ShadowDepth = 0, Opacity = 0.9 }
                });
            }

            pill.Child = row;
            return pill;
        }

        public void ShowPreset(string cat, string val, string styleOverride)
        {
            if (!string.IsNullOrEmpty(styleOverride))
            {
                SetStyle(styleOverride);
            }

            OsdPreset p = ResolvePreset(cat, val);

            // Stop previous fan spin
            if (_activeSpin != null)
            {
                _activeSpin.BeginAnimation(RotateTransform.AngleProperty, null);
                _activeSpin = null;
            }

            RotateTransform spin;
            if (_currentStyle == "rog")
                _cardHost.Child = BuildRog(p, out spin);
            else if (_currentStyle == "minimal")
                _cardHost.Child = BuildMinimal(p, out spin);
            else if (_currentStyle == "notch")
                _cardHost.Child = BuildNotch(p, out spin);
            else
                _cardHost.Child = BuildCapsule(p, out spin);

            if (p.SpinSec > 0 && spin != null)
            {
                _activeSpin = spin;
                DoubleAnimation spinAnim = new DoubleAnimation(0, 360, TimeSpan.FromSeconds(p.SpinSec));
                spinAnim.RepeatBehavior = RepeatBehavior.Forever;
                _activeSpin.BeginAnimation(RotateTransform.AngleProperty, spinAnim);
            }

            PositionWindow();

            double startY = (_currentStyle == "notch") ? -16.0 : 14.0;

            if (!_isShowing || _isHiding)
            {
                _isShowing = true;
                _isHiding = false;
                if (Visibility != Visibility.Visible)
                {
                    _cardHost.BeginAnimation(OpacityProperty, null);
                    _cardHost.Opacity = 0.0;
                    Show();
                    PositionWindow();
                }
                IntPtr hwnd = new WindowInteropHelper(this).Handle;
                SetWindowPos(hwnd, HWND_TOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_SHOWWINDOW);

                CubicEase easeOut = new CubicEase { EasingMode = EasingMode.EaseOut };
                BackEase springOut = new BackEase { EasingMode = EasingMode.EaseOut, Amplitude = 0.22 };

                _cardHost.BeginAnimation(OpacityProperty, new DoubleAnimation(0.0, 1.0, TimeSpan.FromMilliseconds(180)) { EasingFunction = easeOut });
                _scale.BeginAnimation(ScaleTransform.ScaleXProperty, new DoubleAnimation(0.88, 1.0, TimeSpan.FromMilliseconds(240)) { EasingFunction = springOut });
                _scale.BeginAnimation(ScaleTransform.ScaleYProperty, new DoubleAnimation(0.88, 1.0, TimeSpan.FromMilliseconds(240)) { EasingFunction = springOut });
                _slide.BeginAnimation(TranslateTransform.YProperty, new DoubleAnimation(startY, 0.0, TimeSpan.FromMilliseconds(240)) { EasingFunction = easeOut });
            }
            else
            {
                IntPtr hwnd = new WindowInteropHelper(this).Handle;
                SetWindowPos(hwnd, HWND_TOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_SHOWWINDOW);
                DoubleAnimationUsingKeyFrames pulse = new DoubleAnimationUsingKeyFrames();
                pulse.KeyFrames.Add(new EasingDoubleKeyFrame(1.04, KeyTime.FromTimeSpan(TimeSpan.FromMilliseconds(75)), new SineEase { EasingMode = EasingMode.EaseOut }));
                pulse.KeyFrames.Add(new EasingDoubleKeyFrame(1.0, KeyTime.FromTimeSpan(TimeSpan.FromMilliseconds(180)), new SineEase { EasingMode = EasingMode.EaseInOut }));
                _scale.BeginAnimation(ScaleTransform.ScaleXProperty, pulse);
                _scale.BeginAnimation(ScaleTransform.ScaleYProperty, pulse);
            }

            _hideTimer.Stop();
            _hideTimer.Start();
        }

        private void OnHideTimerTick(object sender, EventArgs e)
        {
            _hideTimer.Stop();
            _isHiding = true;

            CubicEase easeIn = new CubicEase { EasingMode = EasingMode.EaseIn };
            Duration dur = new Duration(TimeSpan.FromMilliseconds(220));
            double exitY = (_currentStyle == "notch") ? -12.0 : 10.0;

            DoubleAnimation animOp = new DoubleAnimation(0.0, dur) { EasingFunction = easeIn };
            animOp.Completed += (s, ev) =>
            {
                if (_isHiding)
                {
                    _isShowing = false;
                    _isHiding = false;
                    if (_activeSpin != null)
                    {
                        _activeSpin.BeginAnimation(RotateTransform.AngleProperty, null);
                        _activeSpin = null;
                    }
                    Hide();
                }
            };

            _cardHost.BeginAnimation(OpacityProperty, animOp);
            _scale.BeginAnimation(ScaleTransform.ScaleXProperty, new DoubleAnimation(0.92, dur) { EasingFunction = easeIn });
            _scale.BeginAnimation(ScaleTransform.ScaleYProperty, new DoubleAnimation(0.92, dur) { EasingFunction = easeIn });
            _slide.BeginAnimation(TranslateTransform.YProperty, new DoubleAnimation(exitY, dur) { EasingFunction = easeIn });
        }
    }

    public static class Program
    {
        private const int UDP_PORT = 8789;

        [STAThread]
        public static void Main(string[] args)
        {
            bool createdNew;
            using (Mutex mutex = new Mutex(true, "Local\\MSIDashGpuOsdHost", out createdNew))
            {
                if (!createdNew)
                    return;

                Application app = new Application();
                app.ShutdownMode = ShutdownMode.OnExplicitShutdown;

                OsdWindow win = new OsdWindow();
                win.Left = -10000;
                win.Top = -10000;
                win.Show();
                win.Hide();

                Thread udpThread = new Thread(() =>
                {
                    UdpClient client = null;
                    try
                    {
                        client = new UdpClient(new IPEndPoint(IPAddress.Loopback, UDP_PORT));
                        IPEndPoint remote = new IPEndPoint(IPAddress.Any, 0);
                        while (true)
                        {
                            byte[] data = client.Receive(ref remote);
                            string msg = Encoding.UTF8.GetString(data).Trim();
                            if (msg == "quit")
                            {
                                app.Dispatcher.BeginInvoke(DispatcherPriority.Send, new Action(() => app.Shutdown()));
                                break;
                            }
                            string[] parts = msg.Split(new char[] { ':' });
                            if (parts.Length >= 2)
                            {
                                if (parts[0] == "style")
                                {
                                    string st = parts[1];
                                    app.Dispatcher.BeginInvoke(DispatcherPriority.Send, new Action(() => win.SetStyle(st)));
                                }
                                else
                                {
                                    string cat = parts[0];
                                    string val = parts[1];
                                    string styleOv = parts.Length >= 3 ? parts[2] : "";
                                    app.Dispatcher.BeginInvoke(DispatcherPriority.Send, new Action(() => win.ShowPreset(cat, val, styleOv)));
                                }
                            }
                        }
                    }
                    catch { }
                    finally
                    {
                        if (client != null) client.Close();
                    }
                });
                udpThread.IsBackground = true;
                udpThread.Start();

                app.Run();
            }
        }
    }
}
