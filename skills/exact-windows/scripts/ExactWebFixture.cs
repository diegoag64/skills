// Local Phase 5F test fixture. The host signs the executable and its embedded inputs together.
using System;
using System.Diagnostics;
using System.IO;
using System.IO.Compression;
using System.Net;
using System.Reflection;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Web.Script.Serialization;

class WebFixture {
    static readonly JavaScriptSerializer Json = new JavaScriptSerializer();
    static readonly UTF8Encoding Utf8 = new UTF8Encoding(false, true);
    static readonly string Root = Path.Combine(Environment.CurrentDirectory, "Exact web " + Guid.NewGuid().ToString("N"));
    static string Cli { get { return Path.Combine(Root, "exact.exe"); } }
    static void Require(bool ok, string detail) {
        if (!ok) throw new InvalidDataException(detail);
    }
    static string Hash(string path) {
        using (var f = File.OpenRead(path))
        using (var h = SHA256.Create()) return BitConverter.ToString(h.ComputeHash(f)).Replace("-", "").ToLowerInvariant();
    }
    static void Extract() {
        using (var s = Assembly.GetExecutingAssembly().GetManifestResourceStream("web"))
        using (var r = new BinaryReader(new GZipStream(s, CompressionMode.Decompress))) {
            int count = r.ReadInt32();
            Require(count >= 5 && count <= 128, "fixture count");
            for (int i=0;i<count;i++) {
                int n=r.ReadInt32(), size=r.ReadInt32();
                Require(n>0 && n<160 && size>=0 && size<=134217728, "fixture length");
                string name=Utf8.GetString(r.ReadBytes(n));
                Require(name=="exact.exe" || Regex.IsMatch(name,@"\A(hello|shop)/(data/)?[a-zA-Z0-9_-]+\.(json|contract)\z"), "fixture path");
                string path=Path.Combine(Root,name);
                Directory.CreateDirectory(Path.GetDirectoryName(path));
                byte[] bytes=r.ReadBytes(size);
                Require(bytes.Length==size,"truncated fixture");
                using(var f=new FileStream(path,FileMode.CreateNew,FileAccess.Write)) f.Write(bytes,0,size);
            }
            Require(r.BaseStream.ReadByte()==-1,"trailing bytes");
        }
    }
    static Process Start(string app,string args) {
        var info=new ProcessStartInfo(Cli,args) {
            WorkingDirectory=Path.Combine(Root,app), UseShellExecute=false,CreateNoWindow=true,
            RedirectStandardOutput=true,RedirectStandardError=true,RedirectStandardInput=true
        };
        info.EnvironmentVariables.Clear();
        info.EnvironmentVariables["SystemRoot"]=Environment.GetEnvironmentVariable("SystemRoot");
        info.EnvironmentVariables["PATH"]=Environment.SystemDirectory;
        foreach (var name in new[]{"USERPROFILE","TEMP","TMP","LOCALAPPDATA","APPDATA"})
            info.EnvironmentVariables[name]=Root;
        var p=Process.Start(info);
        p.StandardInput.Close();
        return p;
    }
    static void Stop(Process p) {
        if (!p.HasExited) {
            try { p.Kill(); } catch (InvalidOperationException) { if (!p.HasExited) throw; }
            Require(p.WaitForExit(3000),"server cleanup");
        }
    }
    static void Content(string app,string html) {
        Require(html.Contains("<html") && html.Contains("</html>"),app+" incomplete page");
        if(app=="hello") Require(html.Contains("Hello world"),"Hello text absent");
        else Require(html.Contains("Alder &amp; Spindle") && html.Contains("Cart") && html.Contains("search-input"),"Shop content absent");
    }
    static string Publish(string app) {
        string site=Path.Combine(Root,app+"-static");
        using(var p=Start(app,"--static-web build . --out \""+site+"\" --json")) {
            try {
                var output=p.StandardOutput.ReadToEndAsync();
                var error=p.StandardError.ReadToEndAsync();
                Require(p.WaitForExit(18000),app+" publish timed out");
                Require(p.ExitCode==0,app+" publish exit "+p.ExitCode+" "+error.Result+" "+output.Result.Substring(0,Math.Min(400,output.Result.Length)));
                var env=Json.Deserialize<System.Collections.Generic.Dictionary<string,object>>(output.Result);
                Require((string)env["verdict"]=="pass" && (int)env["exit_code"]==0 && (string)env["verb"]=="build","publish verdict");
            } finally { Stop(p); }
        }
        string index=Path.Combine(site,"index.html");
        Content(app,File.ReadAllText(index,Utf8));
        if(app=="shop") Content(app,File.ReadAllText(Path.Combine(site,"cart","index.html"),Utf8));
        return Hash(index);
    }
    static string Fetch(string url) {
        var req=(HttpWebRequest)WebRequest.Create(url);
        req.Proxy=null;
        req.AllowAutoRedirect=false;
        req.Timeout=3000;
        req.ReadWriteTimeout=3000;
        req.KeepAlive=false;
        using(var res=(HttpWebResponse)req.GetResponse())
        using(var r=new StreamReader(res.GetResponseStream(),Utf8)) {
            Require(res.StatusCode==HttpStatusCode.OK && res.ContentType.StartsWith("text/html"),"HTTP response");
            return r.ReadToEnd();
        }
    }
    static object Live(string app) {
        using(var p=Start(app,"dev --no-interactive --port 0"))
        using(var wake=new AutoResetEvent(false)) {
            string url=null;
            int builds=0;
            var notes=new StringBuilder();
            p.ErrorDataReceived+=(o,e)=>{
                if(e.Data==null)return;
                lock(notes) {
                    if(notes.Length<600)notes.AppendLine(e.Data);
                    var m=Regex.Match(e.Data,@"^exact dev: serving (http://127\.0\.0\.1:[0-9]+/)$");
                    if(m.Success)url=m.Groups[1].Value;
                    if(e.Data.StartsWith("exact dev: built ("))builds++;
                }
                wake.Set();
            };
            p.BeginErrorReadLine();
            p.BeginOutputReadLine();
            try {
                var clock=Stopwatch.StartNew();
                for(;;) {
                    lock(notes) {
                        if(url!=null && builds>0)break;
                        Require(!p.HasExited && clock.ElapsedMilliseconds<12000,app+" server startup "+notes);
                    }
                    wake.WaitOne(150);
                }
                Content(app,Fetch(url));
                if(app=="shop") Content(app,Fetch(url+"cart/"));
                else {
                    string src=Path.Combine(Root,app,"app.contract");
                    string original=File.ReadAllText(src,Utf8);
                    Require(original.Contains("Hello world"),"missing edit anchor");
                    File.WriteAllText(src,original.Replace("Hello world","Hello live rebuild"),Utf8);
                    for(;;) {
                        Require(!p.HasExited && clock.ElapsedMilliseconds<20000,"Hello edit not served");
                        wake.WaitOne(200);
                        if(Fetch(url).Contains("Hello live rebuild"))break;
                    }
                }
                return new {port=new Uri(url).Port, home=200, cart=app=="shop"?200:0, rebuilt=app=="hello"};
            } finally {
                Stop(p);
                p.WaitForExit();
            }
        }
    }
    static object Check(string app) {
        string index=Publish(app);
        return new {index=index, live=Live(app)};
    }
    static int Main() {
        try {
            Directory.CreateDirectory(Root);
            try {
                Extract();
                string cli=Hash(Cli);
                var hello=Check("hello");
                var shop=Check("shop");
                Console.WriteLine(Json.Serialize(new {suite="web-v1",cli=cli,hello=hello,shop=shop}));
            } finally {
                for(int i=0;;i++) {
                    try { Directory.Delete(Root,true);break; }
                    catch(IOException){ if(i==4)throw;Thread.Sleep(200); }
                }
            }
            return 0;
        } catch(Exception e) {
            Console.Error.WriteLine(e.Message.Substring(0,Math.Min(1000,e.Message.Length)));
            return 1;
        }
    }
}
