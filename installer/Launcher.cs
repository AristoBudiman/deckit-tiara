// DecKit.exe: menjalankan Python bawaan di folder runtime, tanpa jendela konsol.
using System;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Windows.Forms;

static class Launcher
{
    [DllImport("kernel32", CharSet = CharSet.Unicode, SetLastError = true)] static extern IntPtr LoadLibraryEx(string path, IntPtr zero, uint flags);
    [DllImport("kernel32", CharSet = CharSet.Ansi)] static extern IntPtr GetProcAddress(IntPtr module, string name);
    [UnmanagedFunctionPointer(CallingConvention.Cdecl)] delegate int PyMain(int count, IntPtr[] args);

    [STAThread]
    static int Main(string[] args)
    {
        string root = AppDomain.CurrentDomain.BaseDirectory, runtime = Path.Combine(root, "runtime");
        try
        {
            string dll = Directory.GetFiles(runtime, "python3*.dll").OrderByDescending(f => f.Length).First();
            IntPtr module = LoadLibraryEx(dll, IntPtr.Zero, 0x8); // cari DLL pendamping di folder runtime
            var main = (PyMain)Marshal.GetDelegateForFunctionPointer(GetProcAddress(module, "Py_Main"), typeof(PyMain));
            IntPtr[] list = new[] { Application.ExecutablePath, "-m", "deck" }.Concat(args).Select(Marshal.StringToHGlobalUni).ToArray();
            int code = main(list.Length, list);
            if (code != 0) Fail("kode " + code);
            return code;
        }
        catch (Exception e) { Fail(e.Message); return 1; }
    }

    static void Fail(string why)
    {
        MessageBox.Show("DecKit tidak bisa dibuka (" + why + ").\nCoba pasang ulang DecKit.", "DecKit", MessageBoxButtons.OK, MessageBoxIcon.Error);
    }
}
