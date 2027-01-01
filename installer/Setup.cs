// Pemasang dan penghapus DecKit. Dipasang per pengguna, jadi tidak butuh admin kecuali untuk izin Wi-Fi.
// Dengan payload.zip di dalamnya menjadi pemasang; tanpa itu menjadi Uninstall.exe.
using System;
using System.Diagnostics;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Reflection;
using System.Text.RegularExpressions;
using System.Threading;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Controls.Primitives;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Media.Animation;
using System.Windows.Media.Imaging;
using System.Windows.Shapes;
using Microsoft.Win32;
using Path = System.IO.Path;

static class Work
{
    public static readonly string Version = Assembly.GetExecutingAssembly().GetName().Version.ToString(3);
    static readonly string Local = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
    public static string Data = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData), "DecKit");
    static readonly string StartMenu = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Programs), "DecKit.lnk");
    static readonly string Desktop = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory), "DecKit.lnk");
    const string RunKey = @"Software\Microsoft\Windows\CurrentVersion\Run";
    const string AppKey = @"Software\Microsoft\Windows\CurrentVersion\Uninstall\DecKit";
    public static string Target = Path.Combine(Local, @"Programs\DecKit");
    public static string Exe { get { return Path.Combine(Target, "DecKit.exe"); } }
    public static bool Isolated; // uji: jangan sentuh firewall

    public static Stream Payload() { return Assembly.GetExecutingAssembly().GetManifestResourceStream("payload.zip"); }

    public static void Install(bool autostart, bool desktop, Action<double> progress)
    {
        StopRunning();
        foreach (string part in new[] { "app", "runtime", "licenses" }) Remove(Path.Combine(Target, part));
        Directory.CreateDirectory(Target);
        using (var zip = new ZipArchive(Payload()))
        {
            int n = 0;
            foreach (ZipArchiveEntry entry in zip.Entries)
            {
                string path = Path.Combine(Target, entry.FullName.Replace('/', '\\'));
                Directory.CreateDirectory(Path.GetDirectoryName(path));
                entry.ExtractToFile(path, true);
                progress(++n / (double)zip.Entries.Count);
            }
        }
        Shortcut(StartMenu);
        if (desktop) Shortcut(Desktop); else File.Delete(Desktop);
        using (RegistryKey run = Registry.CurrentUser.CreateSubKey(RunKey))
            if (autostart) run.SetValue("DecKit", "\"" + Exe + "\" --no-browser"); else run.DeleteValue("DecKit", false);
        using (RegistryKey key = Registry.CurrentUser.CreateSubKey(AppKey))
        {
            key.SetValue("DisplayName", "DecKit"); key.SetValue("DisplayVersion", Version); key.SetValue("Publisher", "Tiara");
            key.SetValue("DisplayIcon", Exe); key.SetValue("InstallLocation", Target);
            key.SetValue("UninstallString", "\"" + Path.Combine(Target, "Uninstall.exe") + "\"");
            key.SetValue("NoModify", 1); key.SetValue("NoRepair", 1);
            key.SetValue("EstimatedSize", (int)(new DirectoryInfo(Target).GetFiles("*", SearchOption.AllDirectories).Sum(f => f.Length) / 1024));
        }
    }

    static void StopRunning()
    {
        foreach (Process p in Process.GetProcessesByName("DecKit"))
            try { if (string.Equals(p.MainModule.FileName, Exe, StringComparison.OrdinalIgnoreCase)) { p.Kill(); p.WaitForExit(5000); } } catch { }
    }

    static void Shortcut(string path)
    {
        dynamic shell = Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell"));
        dynamic link = shell.CreateShortcut(path);
        link.TargetPath = Exe; link.WorkingDirectory = Target; link.Description = "Kendalikan laptop dari HP"; link.Save();
    }

    static int Hidden(string file, string args, bool admin)
    {
        var info = new ProcessStartInfo(file, args) { WindowStyle = ProcessWindowStyle.Hidden, UseShellExecute = admin, CreateNoWindow = true };
        if (admin) info.Verb = "runas";
        try { using (Process p = Process.Start(info)) { p.WaitForExit(); return p.ExitCode; } } catch { return -1; } // izin ditolak
    }

    // Izinkan HP masuk lewat Wi-Fi. Hanya jaringan Private, hanya DecKit.exe. Windows bertanya sekali.
    public static void AllowPhone()
    {
        if (Isolated || Hidden("netsh", "advfirewall firewall show rule name=\"DecKit (Wi-Fi)\"", false) == 0) return;
        int port = 5577;
        try { port = int.Parse(Regex.Match(File.ReadAllText(Path.Combine(Data, "config.json")), "\"port\"\\s*:\\s*(\\d+)").Groups[1].Value); } catch { }
        string script = Path.Combine(Target, @"app\installer\firewall.ps1");
        Hidden("powershell", "-NoProfile -ExecutionPolicy Bypass -File \"" + script + "\" -Port " + port + " -Program \"" + Exe + "\"", true);
    }

    public static void Open() { Process.Start(new ProcessStartInfo(Exe) { WorkingDirectory = Target }); }

    public static void Uninstall(bool keep)
    {
        Target = AppDomain.CurrentDomain.BaseDirectory.TrimEnd('\\');
        if (!File.Exists(Exe) || !Directory.Exists(Path.Combine(Target, @"app\deck"))) throw new Exception("Folder DecKit tidak ditemukan");
        StopRunning();
        foreach (string part in new[] { "app", "runtime", "licenses" }) Remove(Path.Combine(Target, part));
        File.Delete(Exe); File.Delete(StartMenu); File.Delete(Desktop);
        using (RegistryKey run = Registry.CurrentUser.CreateSubKey(RunKey)) run.DeleteValue("DecKit", false);
        Registry.CurrentUser.DeleteSubKeyTree(AppKey, false);
        if (!keep) Remove(Data);
        if (!Isolated && Hidden("netsh", "advfirewall firewall show rule name=\"DecKit (Wi-Fi)\"", false) == 0)
            Hidden("powershell", "-NoProfile -Command \"Remove-NetFirewallRule -Group DecKit\"", true);
        // Program ini tidak bisa menghapus dirinya sendiri selagi berjalan. rmdir hanya berhasil kalau foldernya sudah kosong.
        Process.Start(new ProcessStartInfo("cmd", "/c timeout /t 2 /nobreak >nul & del \"" + Path.Combine(Target, "Uninstall.exe") + "\" & rmdir \"" + Target + "\"")
            { CreateNoWindow = true, UseShellExecute = false, WorkingDirectory = Path.GetTempPath() });
    }

    static void Remove(string folder)
    {
        for (int i = 0; Directory.Exists(folder); i++)
            try { Directory.Delete(folder, true); }
            catch
            {
                // Folder kosong yang masih dipegang program lain tidak menghalangi: isinya tetap bisa diganti.
                if (i > 2 && Directory.Exists(folder) && !Directory.EnumerateFiles(folder, "*", SearchOption.AllDirectories).Any()) return;
                if (i > 10) throw;
                Thread.Sleep(300); // berkas bisa masih dilepas
            }
    }
}

class Wizard : Window
{
    static readonly Brush Ground = Paint("#EFF3F2"), Ink = Paint("#0B2C3A"), Soft = Paint("#4B6672"), Line = Paint("#CFDCDD"), Ocean = Paint("#0A6683"), Pearl = Paint("#EBA99A");
    static Brush Paint(string hex) { return (Brush)new BrushConverter().ConvertFromString(hex); }
    readonly StackPanel body = new StackPanel { VerticalAlignment = VerticalAlignment.Center, Width = 330 };
    readonly bool removing;
    bool busy;

    public Wizard(bool uninstall)
    {
        removing = uninstall;
        Title = "DecKit"; Width = 480; Height = 560; WindowStyle = WindowStyle.None; AllowsTransparency = true; Background = Brushes.Transparent;
        ResizeMode = ResizeMode.CanMinimize; WindowStartupLocation = WindowStartupLocation.CenterScreen; FontFamily = new FontFamily("Segoe UI Variable Text, Segoe UI"); Foreground = Ink;
        var close = new Button { Content = "\uE8BB", FontFamily = new FontFamily("Segoe Fluent Icons, Segoe MDL2 Assets"), FontSize = 12, Width = 44, Height = 44, HorizontalAlignment = HorizontalAlignment.Right, VerticalAlignment = VerticalAlignment.Top, Margin = new Thickness(0, 10, 10, 0), Template = Rounded(Brushes.Transparent, 14), Foreground = Soft, ToolTip = "Tutup" };
        close.Click += delegate { Close(); };
        var grid = new Grid(); grid.Children.Add(body); grid.Children.Add(close);
        Content = new Border { CornerRadius = new CornerRadius(32), Background = Ground, BorderBrush = Line, BorderThickness = new Thickness(1), Child = grid };
        MouseLeftButtonDown += delegate { DragMove(); };
        Closing += (s, e) => e.Cancel = busy;
        if (uninstall) AskRemove(); else Welcome();
    }

    static ControlTemplate Rounded(Brush back, double radius)
    {
        var border = new FrameworkElementFactory(typeof(Border)); border.SetValue(Border.BackgroundProperty, back); border.SetValue(Border.CornerRadiusProperty, new CornerRadius(radius));
        var inside = new FrameworkElementFactory(typeof(ContentPresenter)); inside.SetValue(HorizontalAlignmentProperty, HorizontalAlignment.Center); inside.SetValue(VerticalAlignmentProperty, VerticalAlignment.Center);
        border.AppendChild(inside);
        var template = new ControlTemplate(typeof(Button)) { VisualTree = border };
        var over = new Trigger { Property = IsMouseOverProperty, Value = true }; over.Setters.Add(new Setter(OpacityProperty, 0.88)); template.Triggers.Add(over);
        return template;
    }

    static UIElement Logo()
    {
        var canvas = new Canvas { Width = 80, Height = 80 };
        foreach (double angle in new double[] { -74, 74, -37, 37, 0 })
        {
            var turn = new RotateTransform(angle, 24.5, 40);
            canvas.Children.Add(new System.Windows.Shapes.Path { Data = Geometry.Parse("M38.5,39 L60.5,33 Q62.5,40 60.5,47 L38.5,41 Z"), Fill = Ocean, Stroke = Ocean, StrokeThickness = 5, StrokeLineJoin = PenLineJoin.Round, RenderTransform = turn });
            turn.BeginAnimation(RotateTransform.AngleProperty, new DoubleAnimation(0, angle, TimeSpan.FromMilliseconds(900)) { EasingFunction = new BackEase { Amplitude = 0.5, EasingMode = EasingMode.EaseOut } });
        }
        var dot = new Ellipse { Width = 15, Height = 15, Fill = Pearl }; Canvas.SetLeft(dot, 17); Canvas.SetTop(dot, 32.5); canvas.Children.Add(dot);
        return new Viewbox { Child = canvas, Width = 132, Height = 132 };
    }

    void Show(string title, string text, params UIElement[] rest)
    {
        body.Children.Clear();
        body.Children.Add(Logo());
        body.Children.Add(new TextBlock { Text = title, FontSize = 31, FontWeight = FontWeights.SemiBold, TextAlignment = TextAlignment.Center, TextWrapping = TextWrapping.Wrap, Margin = new Thickness(0, 6, 0, 4) });
        if (text != null) body.Children.Add(new TextBlock { Text = text, FontSize = 15, Foreground = Soft, TextAlignment = TextAlignment.Center, TextWrapping = TextWrapping.Wrap });
        foreach (UIElement item in rest) body.Children.Add(item);
    }

    Button Big(string text, RoutedEventHandler click)
    {
        var b = new Button { Content = text, Height = 54, FontSize = 16, FontWeight = FontWeights.SemiBold, Foreground = Brushes.White, Margin = new Thickness(0, 22, 0, 0), Cursor = Cursors.Hand, Template = Rounded(Ocean, 18), IsDefault = true };
        b.Click += click; return b;
    }

    static CheckBox Option(string text, bool on, double top)
    {
        // Sakelar yang sama bentuknya dengan di dalam aplikasi.
        var template = (ControlTemplate)System.Windows.Markup.XamlReader.Parse(@"<ControlTemplate xmlns='http://schemas.microsoft.com/winfx/2006/xaml/presentation' xmlns:x='http://schemas.microsoft.com/winfx/2006/xaml' TargetType='CheckBox'>
<Grid Background='Transparent' Height='42'><ContentPresenter VerticalAlignment='Center'/><Border x:Name='t' HorizontalAlignment='Right' VerticalAlignment='Center' Width='46' Height='28' CornerRadius='14' Background='#CFDCDD'>
<Ellipse x:Name='k' Width='20' Height='20' Fill='White' HorizontalAlignment='Left' Margin='4,0'/></Border></Grid>
<ControlTemplate.Triggers><Trigger Property='IsChecked' Value='True'><Setter TargetName='t' Property='Background' Value='#0A6683'/><Setter TargetName='k' Property='HorizontalAlignment' Value='Right'/><Setter TargetName='k' Property='Fill' Value='#EBA99A'/></Trigger></ControlTemplate.Triggers></ControlTemplate>");
        return new CheckBox { Content = text, IsChecked = on, FontSize = 15, Foreground = Ink, Cursor = Cursors.Hand, Template = template, Margin = new Thickness(0, top, 0, 0) };
    }

    void Run(string title, Action<Action<double>> work, Action done)
    {
        busy = true;
        var fill = new Border { Background = Ocean, CornerRadius = new CornerRadius(4), HorizontalAlignment = HorizontalAlignment.Left, Width = 0 };
        Show(title, null, new Border { Background = Line, CornerRadius = new CornerRadius(4), Height = 8, Margin = new Thickness(0, 26, 0, 0), Child = fill });
        var thread = new Thread(() =>
        {
            Exception error = null;
            try { work(p => Dispatcher.BeginInvoke((Action)(() => fill.Width = 330 * p))); } catch (Exception e) { error = e; }
            Dispatcher.Invoke((Action)(() => { busy = false; if (error == null) done(); else Show("Belum berhasil", error.Message, Big("Coba lagi", delegate { if (removing) AskRemove(); else Welcome(); })); }));
        });
        thread.SetApartmentState(ApartmentState.STA); thread.Start();
    }

    void Welcome()
    {
        CheckBox auto = Option("Nyalakan saat Windows mulai", true, 18), desk = Option("Ikon di Desktop", true, 0);
        Show("DecKit", File.Exists(Work.Exe) ? "Perbarui ke versi " + Work.Version : "Kendalikan laptop dari HP", auto, desk, Big(File.Exists(Work.Exe) ? "Perbarui" : "Pasang", delegate
        {
            bool a = auto.IsChecked == true, d = desk.IsChecked == true;
            Run("Memasang…", p => { Work.Install(a, d, p); Work.AllowPhone(); }, () => { Show("Siap dipakai", null, Big("Buka DecKit", delegate { Work.Open(); Close(); })); });
        }));
    }

    void AskRemove()
    {
        CheckBox keep = Option("Simpan susunan tombolku", true, 18);
        Show("Hapus DecKit?", null, keep, Big("Hapus", delegate { bool k = keep.IsChecked == true; Run("Menghapus…", p => Work.Uninstall(k), () => Show("DecKit sudah dihapus", null, Big("Tutup", delegate { Close(); }))); }));
    }

    [STAThread]
    static int Main(string[] args)
    {
        bool uninstall = Work.Payload() == null;
        Work.Isolated = args.Contains("/isolated");
        if (args.Contains("/silent"))
        {
            try { if (uninstall) Work.Uninstall(!args.Contains("/purge")); else { Work.Install(args.Contains("/autostart"), false, p => { }); Work.AllowPhone(); } return 0; }
            catch (Exception e) { File.WriteAllText(Path.Combine(Path.GetTempPath(), "DecKit-setup.log"), e.ToString()); return 1; }
        }
        new Application().Run(new Wizard(uninstall));
        return 0;
    }
}
