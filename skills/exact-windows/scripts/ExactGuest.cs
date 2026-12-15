// .NET Framework 4.x. Only the test build has a local pipe server.
using System;
using System.IO;
using System.IO.Compression;
using System.IO.Ports;
using System.Text;
using System.Diagnostics;
using System.Threading;
using System.Security.Cryptography;
using System.Security.Principal;
using System.Runtime.InteropServices;
using System.Web.Script.Serialization;
using Microsoft.Win32;

class ExactGuest {
    const string PublicKey = "PUBLIC_KEY_XML";
    const string Target = "x86_64-pc-windows-msvc";
    static readonly JavaScriptSerializer Json = new JavaScriptSerializer();
    static Stream port;
    static int read, end;
    static byte[] buffer = new byte[8192];

    static void Require(bool ok, string reason) {
        if (!ok) throw new InvalidDataException(reason);
    }
    static string Hash(byte[] bytes) {
        using (var h = SHA256.Create())
            return BitConverter.ToString(h.ComputeHash(bytes)).Replace("-", "").ToLowerInvariant();
    }
    static void Send(string line) {
        var b = Encoding.ASCII.GetBytes(line + "\n");
        port.Write(b, 0, b.Length);
        port.Flush();
    }
    static string Line() {
        var b = new StringBuilder();
        while (b.Length < 9000) {
            if (read == end) {
                read = 0;
                end = port.Read(buffer, 0, buffer.Length);
                if (end == 0) throw new EndOfStreamException();
            }
            char c = (char)buffer[read++];
            if (c == '\n') return b.ToString();
            b.Append(c);
        }
        throw new InvalidDataException("Frame too long");
    }
    static string RandomId() {
        var b = new byte[24];
        using (var gen = RandomNumberGenerator.Create()) gen.GetBytes(b);
        return Convert.ToBase64String(b);
    }
    static byte[] Receive(int size, string digest, string id) {
        var data = new MemoryStream();
        int next = 0;
        var clock = Stopwatch.StartNew();
        while (data.Length < size) {
            Require(clock.Elapsed.TotalMinutes < 10, "Transfer expired");
            string[] f = Line().Split(' ');
            if (f[0] == "HELLO") throw new IOException("Restart");
            if (f.Length != 4 || f[0] != id || f[1] != next.ToString()) {
                Send("RETRY " + id + " " + next);
                continue;
            }
            byte[] bytes;
            try { bytes = Convert.FromBase64String(f[3]); }
            catch (FormatException) { bytes = null; }
            if (bytes == null || bytes.Length == 0 || Hash(bytes) != f[2]) {
                Send("RETRY " + id + " " + next);
                continue;
            }
            Require(data.Length + bytes.Length <= size, "Excess data");
            data.Write(bytes, 0, bytes.Length);
            Send("ACK " + id + " " + next++);
        }
        byte[] b = data.ToArray();
        Require(Hash(b) == digest, "Bundle hash");
        return b;
    }

    [DllImport("kernel32.dll")] static extern uint SetErrorMode(uint mode);
    static string Sys(string name) { return Path.Combine(Environment.SystemDirectory, name); }
    static string Run(string path, string args, string dir, int timeout) {
        var info = new ProcessStartInfo(path, args) {
            WorkingDirectory = dir, UseShellExecute = false, CreateNoWindow = true,
            RedirectStandardOutput = true, RedirectStandardError = true
        };
        info.EnvironmentVariables["TEMP"] = info.EnvironmentVariables["TMP"] = dir;
        info.EnvironmentVariables["PATH"] = Environment.SystemDirectory;
        using (var p = Process.Start(info)) {
            var stdout = p.StandardOutput.ReadToEndAsync();
            var stderr = p.StandardError.ReadToEndAsync();
            if (!p.WaitForExit(timeout)) {
                using (var kill = Process.Start(new ProcessStartInfo(Sys("taskkill.exe"),
                    "/PID " + p.Id + " /T /F") {UseShellExecute=false, CreateNoWindow=true}))
                    kill.WaitForExit(5000);
                throw new TimeoutException(Path.GetFileName(path));
            }
            Require(stdout.Wait(3000) && stderr.Wait(3000), "Unclosed output");
            string output = stdout.Result + stderr.Result;
            if (p.ExitCode != 0) throw new IOException(Path.GetFileName(path) + " exit " + p.ExitCode + " " + output.Substring(0, Math.Min(1200,output.Length)));
            return stdout.Result;
        }
    }
    static object Suite(byte[] data) {
        byte[] boot, test;
        using (var r = new BinaryReader(new GZipStream(new MemoryStream(data), CompressionMode.Decompress))) {
            int a = r.ReadInt32(), b = r.ReadInt32();
            Require(a > 0 && b > 0 && a <= 33554432 && b <= 33554432, "Bundle size");
            boot = r.ReadBytes(a);
            test = r.ReadBytes(b);
            Require(boot.Length == a && test.Length == b && r.BaseStream.ReadByte() == -1, "Bundle layout");
        }
#if LOOPBACK
        return new { status="simulated", boot=Hash(boot), test=Hash(test) };
#else
        Require(!Array.Exists(DriveInfo.GetDrives(), d => d.Name.StartsWith("F:", StringComparison.OrdinalIgnoreCase)), "F: in use");
        string dir = Directory.CreateDirectory(Path.Combine(Path.GetTempPath(), "Exact-" + Guid.NewGuid().ToString("N"))).FullName;
        bool mapped = false;
        try {
            string folder = Directory.CreateDirectory(Path.Combine(dir, @"Code\.exact-dev\cache\msvc",Target,"release")).FullName;
            string exe = Path.Combine(folder,"exact-bootstrap.exe"), tests = Path.Combine(dir,"windows_cache.exe");
            File.WriteAllBytes(exe, boot);
            File.WriteAllBytes(tests, test);
            Run(Sys("subst.exe"), "F: \"" + dir + "\"", dir, 5000);
            mapped = true;
            string target = Run(exe,"target",dir,10000).Trim();
            Require(target == Target, "Wrong bootstrap target");
            string output = Run(tests,"--test-threads=1",dir,90000);
            Require(output.Length < 8192, "Oversized result");
            return new {status="completed", target=target, stdout=output, boot=Hash(boot), test=Hash(test)};
        } finally {
            try { if (mapped) Run(Sys("subst.exe"),"F: /D",dir,5000); }
            finally {
                for (int i=0;;i++) {
                    try { Directory.Delete(dir,true); break; }
                    catch (IOException) { if (i>=4) throw; Thread.Sleep(250); }
                }
            }
        }
#endif
    }
    static void Session(string id) {
        string nonce = RandomId();
        Send("READY " + id + " " + nonce);
        string[] h = Line().Split(' ');
        Require(h.Length == 6 && (h[0]=="bench" || h[0]=="signed-cache") && h[1]==id && h[2]==nonce, "Header");
        int size = int.Parse(h[3]);
        Require(size > 0 && size <= 33554432, "Size");
        using (var key = new RSACryptoServiceProvider()) {
            key.PersistKeyInCsp=false;
            key.FromXmlString(PublicKey);
            Require(key.VerifyData(Encoding.ASCII.GetBytes(String.Join(" ",h,0,5)), "SHA256", Convert.FromBase64String(h[5])), "Signature");
        }
        Send("GO " + id);
        byte[] bytes = Receive(size,h[4],id);
        var dll = Array.FindAll(new[]{"vcruntime140.dll","vcruntime140_1.dll","msvcp140.dll"}, x => File.Exists(Sys(x)));
        object outcome = h[0]=="bench" ? (object)new {status="bench"} : Suite(bytes);
        const string version = @"HKEY_LOCAL_MACHINE\SOFTWARE\Microsoft\Windows NT\CurrentVersion";
        var result = new { id=id, sha256=h[4], runtime=dll, build=Registry.GetValue(version,"CurrentBuildNumber","unknown"),
            revision=Registry.GetValue(version,"UBR",0), elevated=false, utc=DateTime.UtcNow.ToString("o"), result=outcome };
        Send("RESULT " + id + " " + Convert.ToBase64String(Encoding.UTF8.GetBytes(Json.Serialize(result))));
        Console.WriteLine(id + " complete");
    }
    static void Listen() {
        read = end = 0;
        for (;;) {
            string id = "unknown";
            try {
                string start = Line();
                if (!System.Text.RegularExpressions.Regex.IsMatch(start, "^HELLO [a-f0-9]{32}$")) continue;
                id = start.Substring(6);
                Session(id);
                return;
            } catch (TimeoutException e) {
                if (id != "unknown") { Send("ERROR " + id + " " + e.Message); return; }
            } catch (EndOfStreamException) { throw; }
            catch (Exception e) {
                Console.WriteLine(e.Message);
                Send("ERROR " + id + " " + Convert.ToBase64String(Encoding.UTF8.GetBytes(e.Message)));
                return;
            }
        }
    }
    static void Main(string[] args) {
#if LOOPBACK
        using (var p = new System.IO.Pipes.NamedPipeServerStream(args[0])) {
            p.WaitForConnection(); port=p; Listen();
        }
#else
        Require(!new WindowsPrincipal(WindowsIdentity.GetCurrent()).IsInRole(WindowsBuiltInRole.Administrator), "Use standard user");
        Require(Convert.ToString(Registry.GetValue(@"HKEY_LOCAL_MACHINE\HARDWARE\DESCRIPTION\System\BIOS","SystemManufacturer","")).StartsWith("VMware"), "VMware guest only");
        SetErrorMode(0x8003);
        Console.WriteLine("Exact3 offline test runner. Close to stop.");
        for (;;) {
            try {
                using (var serial = new SerialPort("COM2",115200)) {
                    serial.ReadBufferSize=65536;
                    serial.ReadTimeout=20000;
                    serial.WriteTimeout=5000;
                    serial.Open();
                    port=serial.BaseStream;
                    Console.WriteLine("COM2 ready");
                    for (;;) Listen();
                }
            } catch(Exception e) { Console.WriteLine(e.Message); Thread.Sleep(3000); }
        }
#endif
    }
}
