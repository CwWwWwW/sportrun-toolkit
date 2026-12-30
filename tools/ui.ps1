
param([string]$Action = "shot", [int]$X = 0, [int]$Y = 0, [int]$W = 0, [int]$H = 0, [string]$Out = "work\screen_ui.png", [string]$Title = "", [string]$Text = "")

Add-Type -AssemblyName System.Windows.Forms, System.Drawing
Add-Type @"
using System;
using System.Text;
using System.Collections.Generic;
using System.Runtime.InteropServices;
public class W32 {
    [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
    [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr hWnd);
    [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr hWnd, int nCmdShow);
    [DllImport("user32.dll")] public static extern bool SetCursorPos(int X, int Y);
    [DllImport("user32.dll")] public static extern void mouse_event(uint dwFlags, uint dx, uint dy, uint dwData, UIntPtr dwExtraInfo);
    [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr hWnd, out RECT rect);
    [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern int GetWindowText(IntPtr hWnd, StringBuilder text, int count);
    [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr hWnd);
    [DllImport("user32.dll")] public static extern bool EnumWindows(EnumProc lpEnumFunc, IntPtr lParam);
    [DllImport("user32.dll")] public static extern int GetWindowTextLength(IntPtr hWnd);
    [DllImport("user32.dll")] public static extern bool SetWindowPos(IntPtr hWnd, IntPtr after, int X, int Y, int cx, int cy, uint flags);
    [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr hWnd, out uint pid);
    [DllImport("user32.dll")] public static extern bool AttachThreadInput(uint idAttach, uint idAttachTo, bool fAttach);
    [DllImport("user32.dll")] public static extern void keybd_event(byte vk, byte scan, uint flags, UIntPtr extra);
    public delegate bool EnumProc(IntPtr hWnd, IntPtr lParam);
    [StructLayout(LayoutKind.Sequential)] public struct RECT { public int Left, Top, Right, Bottom; }
    public static List<string> Windows() {
        var list = new List<string>();
        EnumWindows((h, l) => {
            if (!IsWindowVisible(h)) return true;
            int len = GetWindowTextLength(h);
            if (len == 0) return true;
            var sb = new StringBuilder(len + 1);
            GetWindowText(h, sb, sb.Capacity);
            RECT r; GetWindowRect(h, out r);
            list.Add(h.ToInt64() + "|" + r.Left + "," + r.Top + "," + r.Right + "," + r.Bottom + "|" + sb.ToString());
            return true;
        }, IntPtr.Zero);
        return list;
    }
}
"@
[W32]::SetProcessDPIAware() | Out-Null

function Shot([string]$path) {
    $b = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
    $bmp = New-Object System.Drawing.Bitmap $b.Width, $b.Height
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $g.CopyFromScreen($b.Location, [System.Drawing.Point]::Empty, $b.Size)
    New-Item -ItemType Directory -Force -Path (Split-Path $path) | Out-Null
    $bmp.Save($path, [System.Drawing.Imaging.ImageFormat]::Png)
    $g.Dispose(); $bmp.Dispose()
    Write-Output ("shot saved " + $path + " bounds=" + $b.Width + "x" + $b.Height)
}

function Click-At([int]$x, [int]$y) {
    [W32]::SetCursorPos($x, $y) | Out-Null
    Start-Sleep -Milliseconds 150
    [W32]::mouse_event(0x0002, 0, 0, 0, [UIntPtr]::Zero)
    Start-Sleep -Milliseconds 60
    [W32]::mouse_event(0x0004, 0, 0, 0, [UIntPtr]::Zero)
    Write-Output ("clicked " + $x + "," + $y)
}

function Find-Window([string]$t) {
    $hit = [W32]::Windows() | Where-Object { $_ -like "*|*|*" + $t + "*" } | Select-Object -First 1
    if (-not $hit) { return $null }
    $parts = $hit.Split("|")
    return @{ hwnd = [IntPtr][int64]$parts[0]; info = $hit }
}

function Force-Foreground([IntPtr]$h) {
    $fg = [W32]::GetForegroundWindow()
    if ($fg -eq $h) { return }
    $fgPid = 0; $fgThread = [W32]::GetWindowThreadProcessId($fg, [ref]$fgPid)
    $tPid = 0; $tThread = [W32]::GetWindowThreadProcessId($h, [ref]$tPid)
    [W32]::keybd_event(0x12, 0, 0, [UIntPtr]::Zero) | Out-Null
    [W32]::AttachThreadInput($fgThread, $tThread, $true) | Out-Null
    [W32]::ShowWindow($h, 9) | Out-Null
    [W32]::SetForegroundWindow($h) | Out-Null
    [W32]::SetWindowPos($h, [IntPtr]::Zero, 0,0,0,0, 0x0001 -bor 0x0002 -bor 0x0040) | Out-Null
    [W32]::AttachThreadInput($fgThread, $tThread, $false) | Out-Null
    [W32]::keybd_event(0x12, 0, 2, [UIntPtr]::Zero) | Out-Null
    Start-Sleep -Milliseconds 400
}

function Focus-Title([string]$t) {
    $w = Find-Window $t
    if (-not $w) { Write-Output "window not found: $t"; return }
    Force-Foreground $w.hwnd
    Write-Output ("focused " + $w.info + " (fg now=" + [W32]::GetForegroundWindow() + ")")
}

switch ($Action) {
    "list" { [W32]::Windows() | ForEach-Object { Write-Output $_ } }
    "shot" { if ($Title) { Focus-Title $Title }; Shot $Out }
    "click" { Click-At $X $Y }
    "clickshot" { Click-At $X $Y; Start-Sleep -Milliseconds 1500; Shot $Out }
    "focus" { Focus-Title $Title }
    "type" { [System.Windows.Forms.SendKeys]::SendWait($Text); Write-Output ("typed " + $Text) }
    "movewin" {
        $w = Find-Window $Title
        if ($w) {
            if ($W -eq 0) { $r = New-Object W32+RECT; [W32]::GetWindowRect($w.hwnd, [ref]$r) | Out-Null; $W = $r.Right - $r.Left; $H = $r.Bottom - $r.Top }
            [W32]::SetWindowPos($w.hwnd, [IntPtr]::new(-1), $X, $Y, $W, $H, 0x0040) | Out-Null
            Write-Output ("moved " + $w.info + " -> " + $X + "," + $Y + " " + $W + "x" + $H)
        }
    }
}
