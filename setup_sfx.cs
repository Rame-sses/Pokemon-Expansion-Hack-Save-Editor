// 单文件启动器：payload 内嵌，运行时解到用户目录（不经过 TEMP），隐藏依赖并启动。
// 目标目录有多级回退：%LOCALAPPDATA%\Programs → %LOCALAPPDATA% → %APPDATA% → exe 同级 → %TEMP%
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Text;
using System.Windows.Forms;

[assembly: AssemblyTitle("Pokémon Expansion 存档编辑器")]
[assembly: AssemblyProduct("Pokémon Expansion 存档编辑器")]
[assembly: AssemblyCompany("Rame")]
[assembly: AssemblyFileVersion("1.0.0.0")]
[assembly: AssemblyVersion("1.0.0.0")]

static class Setup
{
    const string APP_NAME = "Pokémon Expansion 存档编辑器 V1.0.0";
    const string EXE_NAME = "Pokémon Expansion 存档编辑器 V1.0.0.exe";
    const string VERSION = "1.0.1J";

    [STAThread]
    static int Main()
    {
        List<string> tried = new List<string>();
        try
        {
            string forced = Environment.GetEnvironmentVariable("PESE_TARGET");
            string target = null;

            if (!string.IsNullOrEmpty(forced))
            {
                target = forced;
                Extract(target);
                return Launch(target, tried);
            }

            foreach (string cand in Candidates())
            {
                tried.Add(cand);
                if (!CanWrite(cand)) continue;
                try
                {
                    if (!IsInstalled(cand))
                        Extract(cand);
                    if (!Verify(cand))
                        throw new Exception("安装不完整：" + cand);
                    HidePayload(cand, Path.Combine(cand, EXE_NAME));
                    CreateShortcuts(Path.Combine(cand, EXE_NAME), cand);
                }
                catch
                {
                    continue;   // 这个位置写不进去，换下一个
                }
                target = cand;
                break;
            }
            if (target == null)
                throw new Exception("没有可写入的安装位置。已尝试：\r\n" + string.Join("\r\n", tried.ToArray()));
            return Launch(target, tried);
        }
        catch (Exception ex)
        {
            StringBuilder sb = new StringBuilder();
            sb.AppendLine("启动失败：");
            sb.AppendLine();
            sb.AppendLine(ex.Message);
            if (tried.Count > 0)
            {
                sb.AppendLine();
                sb.AppendLine("已尝试的安装位置：");
                foreach (string t in tried) sb.AppendLine("  " + t);
            }
            sb.AppendLine();
            sb.AppendLine("常见原因：安全软件/组策略拦截了向用户目录写文件。");
            sb.AppendLine("可以先关闭杀软再试，或把本 exe 放到一个可写的文件夹里再运行。");
            MessageBox.Show(sb.ToString(), "Pokémon Expansion 存档编辑器",
                MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 1;
        }
    }

    static int Launch(string target, List<string> tried)
    {
        string exePath = Path.Combine(target, EXE_NAME);
        if (!File.Exists(exePath))
            throw new Exception("安装后找不到主程序：\r\n" + exePath);

        HidePayload(target, exePath);
        CreateShortcuts(exePath, target);

        ProcessStartInfo psi = new ProcessStartInfo(exePath);
        psi.WorkingDirectory = target;
        psi.UseShellExecute = true;
        Process.Start(psi);
        return 0;
    }

    static IEnumerable<string> Candidates()
    {
        string local = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
        string roaming = Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData);
        string exeDir = Path.GetDirectoryName(Application.ExecutablePath);

        yield return Path.Combine(local, "Programs", APP_NAME);
        yield return Path.Combine(local, APP_NAME);
        yield return Path.Combine(roaming, APP_NAME);
        yield return Path.Combine(exeDir, APP_NAME);
        yield return Path.Combine(Path.GetTempPath(), APP_NAME);
    }

    static bool CanWrite(string dir)
    {
        try
        {
            Directory.CreateDirectory(dir);
            string probe = Path.Combine(dir, ".probe");
            File.WriteAllText(probe, "x");
            File.Delete(probe);
            // 目录已存在但缺主程序 → 认为可修复
            return true;
        }
        catch
        {
            return false;
        }
    }

    static bool Verify(string target)
    {
        try
        {
            if (!File.Exists(Path.Combine(target, EXE_NAME))) return false;
            if (!File.Exists(Path.Combine(target, "python37.dll"))) return false;
            string plugins = Path.Combine(target, "PyQt5", "Qt", "plugins", "platforms");
            if (!Directory.Exists(plugins)) return false;
            if (Directory.GetFiles(plugins, "*windows*.dll").Length == 0) return false;
            int count = Directory.GetFiles(target, "*", SearchOption.AllDirectories).Length;
            return count >= 150;
        }
        catch { return false; }
    }

    static bool IsInstalled(string target)    {
        string exePath = Path.Combine(target, EXE_NAME);
        string verFile = Path.Combine(target, ".version");
        try
        {
            return File.Exists(exePath) && File.Exists(verFile)
                   && File.ReadAllText(verFile).Trim() == VERSION;
        }
        catch { return false; }
    }

    static void Extract(string target)
    {
        // 版本变化时先清掉旧目录，避免旧文件带着「低完整性」标签继续被继承
        try
        {
            string marker = Path.Combine(target, ".version");
            if (File.Exists(marker))
                Directory.Delete(target, true);
        }
        catch { }

        Assembly asm = Assembly.GetExecutingAssembly();
        using (Stream s = asm.GetManifestResourceStream("payload.zip"))
        {
            if (s == null) throw new Exception("程序包损坏：找不到内置数据。");
            using (ZipArchive zip = new ZipArchive(s, ZipArchiveMode.Read))
            {
                string root = Path.GetFullPath(target) + Path.DirectorySeparatorChar;
                foreach (ZipArchiveEntry e in zip.Entries)
                {
                    string dest = Path.GetFullPath(Path.Combine(target, e.FullName));
                    if (!dest.StartsWith(root, StringComparison.OrdinalIgnoreCase)
                        && dest + Path.DirectorySeparatorChar != root)
                        continue;
                    if (e.FullName.EndsWith("/"))
                    {
                        EnsureDir(dest);
                        continue;
                    }
                    EnsureDir(Path.GetDirectoryName(dest));
                    // 已存在就先去掉隐藏/只读，避免覆盖被拒绝
                    if (File.Exists(dest))
                    {
                        try { File.SetAttributes(dest, FileAttributes.Normal); } catch { }
                    }
                    e.ExtractToFile(dest, true);
                }
            }
        }
        File.WriteAllText(Path.Combine(target, ".version"), VERSION);
        RelabelMedium(target);
    }

    static void RelabelMedium(string target)
    {
        // 关键：如果这些文件是从低完整性环境解出来的，Windows 会把它们当 Low 运行，
        // 低完整性进程写不了普通文件夹 —— 这里统一把整目录标成 Medium。
        try
        {
            ProcessStartInfo psi = new ProcessStartInfo("icacls");
            psi.Arguments = "\"" + target + "\" /setintegritylevel (OI)(CI)M /T /C /Q";
            psi.UseShellExecute = false;
            psi.CreateNoWindow = true;
            psi.RedirectStandardOutput = true;
            psi.RedirectStandardError = true;
            Process p = Process.Start(psi);
            p.WaitForExit(60000);
        }
        catch { }
    }

    static void EnsureDir(string dir)
    {
        // 之前被隐藏过的目录：先恢复属性再创建，避免个别环境下访问被拒绝
        try
        {
            if (Directory.Exists(dir))
                File.SetAttributes(dir, FileAttributes.Directory);
        }
        catch { }
        Directory.CreateDirectory(dir);
    }

    static void HidePayload(string target, string exePath)
    {
        // 1) 先把所有文件/目录的「隐藏」清掉。
        //    注意：不能递归隐藏 PyQt5\Qt5\plugins 里的 dll，Qt 枚举插件目录时
        //    会跳过隐藏文件，结果就是 "no Qt platform plugin could be initialized"。
        try
        {
            foreach (string f in Directory.GetFiles(target, "*", SearchOption.AllDirectories))
            {
                try { File.SetAttributes(f, File.GetAttributes(f) & ~FileAttributes.Hidden); }
                catch { }
            }
            foreach (string d in Directory.GetDirectories(target, "*", SearchOption.AllDirectories))
            {
                try { File.SetAttributes(d, File.GetAttributes(d) & ~FileAttributes.Hidden); }
                catch { }
            }
        }
        catch { }

        // 2) 只隐藏安装目录的顶层条目；子目录本身被隐藏，里面的东西自然看不见。
        try
        {
            foreach (string f in Directory.GetFiles(target))
            {
                if (string.Equals(f, exePath, StringComparison.OrdinalIgnoreCase)) continue;
                try { File.SetAttributes(f, File.GetAttributes(f) | FileAttributes.Hidden); }
                catch { }
            }
            foreach (string d in Directory.GetDirectories(target))
            {
                try { File.SetAttributes(d, File.GetAttributes(d) | FileAttributes.Hidden); }
                catch { }
            }
            if (File.Exists(exePath))
                File.SetAttributes(exePath, File.GetAttributes(exePath) & ~FileAttributes.Hidden);
        }
        catch { }
    }

    static void CreateShortcuts(string exePath, string workDir)
    {
        try
        {
            WriteShortcut(Path.Combine(
                Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory),
                "Pokémon Expansion 存档编辑器.lnk"), exePath, workDir);
            string startMenu = Path.Combine(
                Environment.GetFolderPath(Environment.SpecialFolder.Programs), "Rame");
            Directory.CreateDirectory(startMenu);
            WriteShortcut(Path.Combine(startMenu, "Pokémon Expansion 存档编辑器.lnk"), exePath, workDir);
        }
        catch { }
    }

    static void WriteShortcut(string lnkPath, string target, string workDir)
    {
        Type shellType = Type.GetTypeFromProgID("WScript.Shell");
        object shell = Activator.CreateInstance(shellType);
        object lnk = shellType.InvokeMember("CreateShortcut",
            BindingFlags.InvokeMethod, null, shell, new object[] { lnkPath });
        Type lnkType = lnk.GetType();
        lnkType.InvokeMember("TargetPath", BindingFlags.SetProperty, null, lnk, new object[] { target });
        lnkType.InvokeMember("WorkingDirectory", BindingFlags.SetProperty, null, lnk, new object[] { workDir });
        lnkType.InvokeMember("IconLocation", BindingFlags.SetProperty, null, lnk, new object[] { target });
        lnkType.InvokeMember("Description", BindingFlags.SetProperty, null, lnk,
            new object[] { "Pokémon Expansion 存档编辑器" });
        lnkType.InvokeMember("Save", BindingFlags.InvokeMethod, null, lnk, new object[] { });
    }
}

































