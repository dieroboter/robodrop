// RoboDrop portable launcher: starts the bundled pythonw.exe with
// "-B -m robodrop", forwarding any arguments. Compiled by
// make_release.ps1 with the C# compiler that ships with Windows
// (csc.exe), so building the portable needs no extra toolchain.
using System;
using System.Diagnostics;
using System.IO;
using System.Text;
using System.Windows.Forms;

internal static class Launcher
{
    private static string Quote(string arg)
    {
        // Standard Windows quoting: backslashes before a quote (or
        // at the end, before the closing quote) must be doubled.
        var sb = new StringBuilder();
        sb.Append('"');
        int backslashes = 0;
        foreach (char c in arg)
        {
            if (c == '\\')
            {
                backslashes++;
                continue;
            }
            if (c == '"')
            {
                sb.Append('\\', backslashes * 2 + 1);
                sb.Append('"');
            }
            else
            {
                sb.Append('\\', backslashes);
                sb.Append(c);
            }
            backslashes = 0;
        }
        sb.Append('\\', backslashes * 2);
        sb.Append('"');
        return sb.ToString();
    }

    [STAThread]
    private static int Main(string[] args)
    {
        string dir = AppDomain.CurrentDomain.BaseDirectory;
        string pythonw = Path.Combine(dir, "pythonw.exe");
        if (!File.Exists(pythonw))
        {
            MessageBox.Show(
                "pythonw.exe not found next to RoboDrop.exe.\n" +
                "Keep all files of the portable folder together.",
                "RoboDrop", MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 1;
        }

        var arguments = new StringBuilder("-B -m robodrop");
        foreach (string arg in args)
        {
            arguments.Append(' ');
            arguments.Append(Quote(arg));
        }

        var start = new ProcessStartInfo
        {
            FileName = pythonw,
            Arguments = arguments.ToString(),
            WorkingDirectory = dir,
            UseShellExecute = false,
        };
        try
        {
            using (Process process = Process.Start(start))
            {
                process.WaitForExit();
                return process.ExitCode;
            }
        }
        catch (Exception ex)
        {
            MessageBox.Show(
                "Failed to start the bundled Python runtime.\n" + ex.Message,
                "RoboDrop", MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 1;
        }
    }
}
