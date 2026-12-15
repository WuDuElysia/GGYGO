// @file EdenPreview.cs
// @brief 星庭原生窗口测试只使用独立 Win32 桌面。保留交换链，不切换桌面或占用玩家输入。
using System;
using System.ComponentModel;
using System.Diagnostics;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using Microsoft.Win32.SafeHandles;

public sealed class EdenPreview : SafeHandleZeroOrMinusOneIsInvalid
{
    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
    private struct Startup
    {
        public int Size;
        public string Reserved, Desktop, Title;
        public int X, Y, Width, Height, Columns, Rows, Fill, Flags;
        public short Show, ReservedSize;
        public IntPtr Data, Input, Output, Error;
    }

    [StructLayout(LayoutKind.Sequential)]
    private struct Child
    {
        public IntPtr Process, Thread;
        public int Id, ThreadId;
    }

    [DllImport("user32", CharSet = CharSet.Unicode, SetLastError = true)]
    private static extern IntPtr CreateDesktop(string name, IntPtr device, IntPtr mode, int flags, int access, IntPtr security);
    [DllImport("user32")]
    private static extern bool CloseDesktop(IntPtr desktop);
    [DllImport("kernel32", CharSet = CharSet.Unicode, SetLastError = true)]
    private static extern bool CreateProcess(string path, StringBuilder args, IntPtr process, IntPtr thread,
        bool inherit, int flags, IntPtr environment, string cwd, ref Startup startup, out Child child);
    [DllImport("kernel32")]
    private static extern bool CloseHandle(IntPtr value);

    private readonly string name = "GGYGO_Eden_" + Guid.NewGuid().ToString("N");

    public EdenPreview() : base(true)
    {
        // 只允许读写桌面对象、创建窗口与菜单、枚举。不请求切换桌面的权限。
        SetHandle(CreateDesktop(name, IntPtr.Zero, IntPtr.Zero, 0, 0x01 | 0x02 | 0x04 | 0x40 | 0x80, IntPtr.Zero));
        if (IsInvalid) throw new Win32Exception(Marshal.GetLastWin32Error());
    }

    protected override bool ReleaseHandle() { return CloseDesktop(handle); }

    public Process StartEditor(string engine, string arguments, string project)
    {
        string exe = Path.GetFullPath(Path.Combine(engine, "Engine", "Binaries", "Win64", "UnrealEditor.exe"));
        var line = new StringBuilder("\"" + exe + "\" " + arguments);
        var info = new Startup { Size = Marshal.SizeOf<Startup>(), Desktop = name, Flags = 1, Show = 0 };
        Child editor;
        if (!CreateProcess(exe, line, IntPtr.Zero, IntPtr.Zero, false, 0, IntPtr.Zero, project, ref info, out editor))
            throw new Win32Exception(Marshal.GetLastWin32Error());
        try
        {
            var result = Process.GetProcessById(editor.Id);
            // 启动脚本需等待这个 PID 并读取退出码，保留托管句柄。
            var handleForExit = result.Handle;
            return result;
        }
        finally
        {
            CloseHandle(editor.Thread);
            CloseHandle(editor.Process);
        }
    }
}
