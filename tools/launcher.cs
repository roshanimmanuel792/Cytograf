// OmniEvidence.exe: double-click launcher that runs OmniEvidence.cmd from the same folder.
// Build (no extra tools; the .NET Framework compiler ships with Windows): tools\build-exe.cmd
using System.Diagnostics;
using System.IO;
using System.Reflection;

class Launcher {
    static void Main() {
        string dir = Path.GetDirectoryName(Assembly.GetExecutingAssembly().Location);
        Process.Start(new ProcessStartInfo("cmd.exe", "/c \"\"" + Path.Combine(dir, "OmniEvidence.cmd") + "\"\"") {
            WorkingDirectory = dir, UseShellExecute = false });
    }
}
