// The existing runner authenticates this executable and its embedded manifest
// together. Never use disc-provided paths or execute files from the drive.
using System;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Security.Cryptography;
using System.Text;
using System.Threading;
using System.Web.Script.Serialization;

class ExactDvd {
    const string Target = "x86_64-pc-windows-msvc";
    public class Entry {
        public long size { get; set; }
        public string sha256 { get; set; }
    }
    public class Manifest {
        public string id { get; set; }
        public string suite { get; set; }
        public Entry boot { get; set; }
        public Entry test { get; set; }
        public Entry core { get; set; }
        public Entry rust { get; set; }
        public Entry bake { get; set; }
        public Entry data { get; set; }
    }

    static string Hash(Stream stream) {
        using (var sha = SHA256.Create())
            return BitConverter.ToString(sha.ComputeHash(stream)).Replace("-", "").ToLowerInvariant();
    }

    static string FindDisc(string digest, long size) {
        var timer = Stopwatch.StartNew();
        do {
            foreach (DriveInfo drive in DriveInfo.GetDrives()) {
                if (drive.DriveType != DriveType.CDRom) continue;
                try {
                    if (!drive.IsReady || drive.VolumeLabel != "EXACT_DVD") continue;
                    using (var file = File.OpenRead(drive.Name + "RUN.JSON"))
                        if (file.Length == size && Hash(file) == digest) return drive.Name;
                } catch (IOException) { }
            }
            Thread.Sleep(100);
        } while (timer.ElapsedMilliseconds < 10000);
        throw new IOException("Missing DVD or stale run manifest");
    }

    static long copyMs, hashMs;
    static void Copy(string source, string local, Entry entry) {
        var timer = Stopwatch.StartNew();
        using (var input = File.OpenRead(source))
        using (var output = new FileStream(local, FileMode.CreateNew, FileAccess.Write, FileShare.None)) {
            if (input.Length != entry.size) throw new IOException("DVD size mismatch");
            input.CopyTo(output, 1024 * 1024);
            output.Flush(true);
        }
        copyMs += timer.ElapsedMilliseconds;
        timer.Restart();
        using (var file = File.OpenRead(local))
            if (file.Length != entry.size || Hash(file) != entry.sha256)
                throw new IOException("DVD SHA-256 mismatch");
        hashMs += timer.ElapsedMilliseconds;
    }

    static string Run(string exe, string args) {
        var info = new ProcessStartInfo(exe, args) {
            UseShellExecute=false, CreateNoWindow=true, RedirectStandardOutput=true,
            RedirectStandardError=true, WorkingDirectory=Environment.CurrentDirectory
        };
        using (var p = Process.Start(info)) {
            var stdout = p.StandardOutput.ReadToEndAsync();
            var stderr = p.StandardError.ReadToEndAsync();
            p.WaitForExit(); // The enclosing runner owns the deadline and process tree.
            if (p.ExitCode != 0) {
                string msg = stdout.Result + stderr.Result;
                throw new IOException("Fixture exit " + p.ExitCode + " " + msg.Substring(0, Math.Min(900,msg.Length)));
            }
            return stdout.Result;
        }
    }

    static int Main(string[] args) {
        try {
            // V1 invokes the same signed loader twice. Replace the first copy
            // only after it exits, then query the real bootstrap at its final path.
            if (args.Length == 1 && args[0] == "target") { Console.WriteLine(Target); return 0; }
            if (args.Length != 1 || args[0] != "--test-threads=1") throw new IOException("Unexpected invocation");
            string digest, drive;
            Manifest m;
            using (var data = Assembly.GetExecutingAssembly().GetManifestResourceStream("manifest")) {
                digest = Hash(data);
                data.Position = 0;
                drive = FindDisc(digest, data.Length);
                using (var reader = new StreamReader(data, Encoding.ASCII))
                    m = new JavaScriptSerializer().Deserialize<Manifest>(reader.ReadToEnd());
            }
            string result = "";
            if (m.suite == "bench") {
                Copy(drive+"DATA.BIN", "bench.bin", m.data);
            } else {
                string boot = Path.GetFullPath(@"Code\.exact-dev\cache\msvc\" + Target + @"\release\exact-bootstrap.exe");
                string test = Path.GetFullPath("fixture.exe");
                Copy(drive+"BOOT.BIN", boot+".new", m.boot);
                Copy(drive+"TEST.BIN", test, m.test);
                if (m.suite == "managed-rust") {
                    Copy(drive+"CORE.BIN", "core.bin", m.core);
                    Copy(drive+"RUST.BIN", "rust.bin", m.rust);
                    Copy(drive+"BAKE.BIN", "bake.bin", m.bake);
                }
                File.Replace(boot+".new", boot, null);
                if (Run(boot,"target").Trim() != Target) throw new IOException("Wrong bootstrap target");
                var clock = Stopwatch.StartNew();
                result = Run(test,args[0]);
                if (m.suite == "managed-rust") {
                    Console.WriteLine("DVD2 {0} {1} {2} {3} {4}",m.id,digest,copyMs,hashMs,clock.ElapsedMilliseconds);
                    Console.Write(result);
                    return 0;
                }
            }
            Console.WriteLine("DVD1 {0} {1} {2} {3}",m.id,digest,copyMs,hashMs);
            Console.Write(result);
            return 0;
        } catch (Exception e) { Console.Error.WriteLine(e.Message); return 1; }
    }
}
