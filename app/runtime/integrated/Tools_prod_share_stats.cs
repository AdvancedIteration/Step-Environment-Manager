// Tools_prod_share.ps1 が Add-Type で読み込む。OutFox の Stats.xml の読み書きと、2 つの版の記録の合わせ込み。
// 書き方はエンジンと同じ(1 要素 1 行、CRLF、属性は '…'、& < > " ' を文字参照)。読んで書き戻すと元と同じバイト列になることを
// 開発機の全 Stats.xml で確かめてある(Tools_prod_share.ps1 -SelfTest / 検証/ProfileImport)。
using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Text;
using System.Xml;

public static class ProdShareStats
{
    public static int MaxScores = 3;   // プロフィールは 3、筐体(MachineProfile)は 10(Preferences の MaxHighScoresPerList*)

    static readonly HashSet<string> CounterLeaves = new HashSet<string> {
        "NumTotalSongsPlayed", "TotalSessions", "TotalSessionSeconds", "TotalGameplaySeconds", "TotalCaloriesBurned",
        "TotalDancePoints", "TotalTapsAndHolds", "TotalJumps", "TotalHolds", "TotalRolls", "TotalMines", "TotalHands",
        "TotalLifts", "NumExtraStagesPassed", "NumExtraStagesFailed", "NumToasties" };

    // UserTable(テーマがエンジンに保存させる Lua の表)はエンジンが空行入りの独自の書き方をするので、中身を触らず元の文字列のまま持ち回す
    static readonly List<string> RawBlocks = new List<string>();

    public static XmlDocument Load(string text)
    {
        text = text.TrimStart('﻿');
        var sb = new StringBuilder();
        int pos = 0;
        while (true)
        {
            int s = text.IndexOf("<UserTable>", pos, StringComparison.Ordinal);
            if (s < 0) break;
            int e = text.IndexOf("</UserTable>", s, StringComparison.Ordinal);
            if (e < 0) break;
            e += "</UserTable>".Length;
            sb.Append(text, pos, s - pos);
            RawBlocks.Add(text.Substring(s, e - s));
            sb.Append("<UserTable RawBlock='").Append(RawBlocks.Count - 1).Append("'/>");
            pos = e;
        }
        sb.Append(text, pos, text.Length - pos);
        var d = new XmlDocument();
        d.PreserveWhitespace = false;
        d.LoadXml(sb.ToString());
        return d;
    }

    static string Esc(string s)
    {
        return s.Replace("&", "&amp;").Replace("<", "&lt;").Replace(">", "&gt;").Replace("\"", "&quot;").Replace("'", "&apos;");
    }

    public static string Serialize(XmlDocument d)
    {
        var sb = new StringBuilder("<?xml version=\"1.0\" encoding=\"UTF-8\" ?>\r\n\r\n");
        Write(sb, d.DocumentElement);
        return sb.ToString();
    }

    static List<XmlElement> Kids(XmlElement e)
    {
        var l = new List<XmlElement>();
        if (e == null) return l;
        foreach (XmlNode n in e.ChildNodes) { var x = n as XmlElement; if (x != null) l.Add(x); }
        return l;
    }

    static void Write(StringBuilder sb, XmlElement e)
    {
        if (e.Name == "UserTable" && e.HasAttribute("RawBlock")) { sb.Append(RawBlocks[int.Parse(e.GetAttribute("RawBlock"))]).Append("\r\n"); return; }
        sb.Append('<').Append(e.Name);
        foreach (XmlAttribute a in e.Attributes) sb.Append(' ').Append(a.Name).Append("='").Append(Esc(a.Value)).Append('\'');
        if (e.IsEmpty) { sb.Append("/>\r\n"); return; }
        var kids = Kids(e);
        if (kids.Count == 0) { sb.Append('>').Append(Esc(e.InnerText)).Append("</").Append(e.Name).Append(">\r\n"); return; }
        sb.Append(">\r\n");
        foreach (var k in kids) Write(sb, k);
        sb.Append("</").Append(e.Name).Append(">\r\n");
    }

    static string Key(XmlElement e)
    {
        var sb = new StringBuilder(e.Name);
        foreach (XmlAttribute a in e.Attributes) sb.Append('|').Append(a.Name).Append('=').Append(a.Value);
        return sb.ToString();
    }

    static Dictionary<string, XmlElement> ByKey(XmlElement e)
    {
        var d = new Dictionary<string, XmlElement>();
        foreach (var k in Kids(e)) { var key = Key(k); if (!d.ContainsKey(key)) d[key] = k; }
        return d;
    }

    static XmlElement Child(XmlElement e, string key)
    {
        if (e == null) return null;
        XmlElement r;
        return ByKey(e).TryGetValue(key, out r) ? r : null;
    }

    static double Num(XmlElement e, out bool ok)
    {
        double v;
        ok = e != null && double.TryParse(e.InnerText, NumberStyles.Float, CultureInfo.InvariantCulture, out v);
        return ok ? double.Parse(e.InnerText, NumberStyles.Float, CultureInfo.InvariantCulture) : 0;
    }

    // a + b - base(前回合わせた値)。base が無い(初回)ときは大きい方。どちらより小さくはしない。
    static void Numeric3(XmlElement x, XmlElement y, XmlElement z)
    {
        bool oa, ob, oz;
        double a = Num(x, out oa), b = Num(y, out ob), c = Num(z, out oz);
        if (!oa || !ob) return;
        double r = oz ? a + b - c : Math.Max(a, b);
        if (r < Math.Max(a, b)) r = Math.Max(a, b);
        string t = x.InnerText;
        int dot = t.IndexOf('.');
        x.InnerText = dot < 0 ? Math.Round(r).ToString("0", CultureInfo.InvariantCulture)
                              : r.ToString("F" + (t.Length - dot - 1), CultureInfo.InvariantCulture);
    }

    static void MergeNumeric(XmlElement x, XmlElement y, XmlElement z)
    {
        var kx = Kids(x);
        if (kx.Count == 0 && Kids(y).Count == 0) { Numeric3(x, y, z); return; }
        var bx = ByKey(x); var bz = z == null ? null : ByKey(z);
        foreach (var c in Kids(y))
        {
            var key = Key(c);
            XmlElement cx;
            if (bx.TryGetValue(key, out cx))
            {
                XmlElement cz = null;
                if (bz != null) bz.TryGetValue(key, out cz);
                MergeNumeric(cx, c, cz);
            }
            else x.AppendChild(x.OwnerDocument.ImportNode(c, true));
        }
    }

    static void Replace(XmlElement x, XmlElement y)
    {
        var n = (XmlElement)x.OwnerDocument.ImportNode(y, true);
        x.ParentNode.ReplaceChild(n, x);
    }

    // GeneralData の子は名前で 1 つずつ(最後に遊んだ曲 <Song Dir=…/> のように属性が違っても同じ項目)
    static void MergeGeneral(XmlElement x, XmlElement y, XmlElement z, bool bNewer)
    {
        foreach (var c in Kids(y))
        {
            var cx = x[c.Name];
            if (cx == null) { x.AppendChild(x.OwnerDocument.ImportNode(c, true)); continue; }
            var cz = z == null ? null : z[c.Name];
            if (CounterLeaves.Contains(c.Name) || c.Name.StartsWith("NumSongsPlayedBy") || c.Name.StartsWith("NumStagesPassedBy"))
                MergeNumeric(cx, c, cz);
            else if (bNewer) Replace(cx, c);
        }
    }

    static int GradeRank(string g)
    {
        int n;
        if (g.StartsWith("Tier") && int.TryParse(g.Substring(4), out n)) return n;
        return 99;
    }

    static void MergeScoreList(XmlElement x, XmlElement y, XmlElement z)
    {
        var doc = x.OwnerDocument;
        XmlElement played = null, last = null, grade = null;
        var scores = new List<Tuple<long, string, XmlElement>>();
        var seen = new HashSet<string>();
        var others = new List<XmlElement>();
        foreach (var src in new[] { x, y })
        {
            foreach (var c in Kids(src))
            {
                if (c.Name == "HighScore")
                {
                    var sc = c["Score"]; var dt = c["DateTime"];
                    long s = 0; if (sc != null) long.TryParse(sc.InnerText, out s);
                    string d = dt == null ? "" : dt.InnerText;
                    if (seen.Add(s + "|" + d)) scores.Add(Tuple.Create(s, d, src == x ? c : (XmlElement)doc.ImportNode(c, true)));
                }
                else if (src == x && c.Name != "NumTimesPlayed" && c.Name != "LastPlayed" && c.Name != "HighGrade") others.Add(c);
            }
        }
        played = x["NumTimesPlayed"];
        var yp = y["NumTimesPlayed"];
        if (played != null && yp != null) Numeric3(played, yp, z == null ? null : z["NumTimesPlayed"]);
        else if (played == null && yp != null) played = (XmlElement)doc.ImportNode(yp, true);
        last = x["LastPlayed"]; var yl = y["LastPlayed"];
        if (last == null && yl != null) last = (XmlElement)doc.ImportNode(yl, true);
        else if (last != null && yl != null && string.CompareOrdinal(yl.InnerText, last.InnerText) > 0) last.InnerText = yl.InnerText;
        grade = x["HighGrade"]; var yg = y["HighGrade"];
        if (grade == null && yg != null) grade = (XmlElement)doc.ImportNode(yg, true);
        else if (grade != null && yg != null && GradeRank(yg.InnerText) < GradeRank(grade.InnerText)) grade.InnerText = yg.InnerText;
        scores.Sort((p, q) => { int c = q.Item1.CompareTo(p.Item1); return c != 0 ? c : string.CompareOrdinal(p.Item2, q.Item2); });
        while (x.FirstChild != null) x.RemoveChild(x.FirstChild);
        if (played != null) x.AppendChild(played);
        if (last != null) x.AppendChild(last);
        if (grade != null) x.AppendChild(grade);
        foreach (var o in others) x.AppendChild(o);
        for (int i = 0; i < scores.Count && i < MaxScores; i++) x.AppendChild(scores[i].Item3);
    }

    static void MergeTree(XmlElement x, XmlElement y, XmlElement z)
    {
        if (x.Name == "HighScoreList") { MergeScoreList(x, y, z); return; }
        var bx = ByKey(x); var bz = z == null ? null : ByKey(z);
        foreach (var c in Kids(y))
        {
            var key = Key(c);
            XmlElement cx;
            if (!bx.TryGetValue(key, out cx)) { x.AppendChild(x.OwnerDocument.ImportNode(c, true)); continue; }
            if (Kids(cx).Count == 0 && Kids(c).Count == 0) continue;
            if (cx.IsEmpty && !c.IsEmpty) { Replace(cx, c); continue; }
            XmlElement cz = null;
            if (bz != null) bz.TryGetValue(key, out cz);
            MergeTree(cx, c, cz);
        }
    }

    // a と b(同じ書き方・同じ曲の場所の書き方にそろえたもの)を合わせる。baseDoc は前回合わせた結果(初回は null)。
    // bNewer = b の方が新しく遊ばれた(名前・オプション等の記録は新しい方を使う)。
    public static XmlDocument Merge(XmlDocument a, XmlDocument b, XmlDocument baseDoc, bool bNewer)
    {
        var r = (XmlDocument)a.Clone();
        var ra = r.DocumentElement; var eb = b.DocumentElement;
        var ez = baseDoc == null ? null : baseDoc.DocumentElement;
        var bra = ByKey(ra);
        foreach (var y in Kids(eb))
        {
            var key = Key(y);
            XmlElement x;
            if (!bra.TryGetValue(key, out x)) { ra.AppendChild(r.ImportNode(y, true)); continue; }
            var z = Child(ez, key);
            switch (y.Name)
            {
                case "GeneralData": MergeGeneral(x, y, z, bNewer); break;
                case "SongScores": case "CourseScores": case "CategoryScores": MergeTree(x, y, z); break;
                case "CalorieData": MergeNumeric(x, y, z); break;
                default: if (bNewer) Replace(x, y); break;
            }
        }
        return r;
    }

    static string OldType(string t)
    {
        if (t.StartsWith("StepsType_")) t = t.Substring(10).ToLowerInvariant().Replace('_', '-');
        return t;
    }

    static string NewType(string old)
    {
        var parts = old.Split('-');
        for (int i = 0; i < parts.Length; i++) if (parts[i].Length > 0) parts[i] = char.ToUpperInvariant(parts[i][0]) + parts[i].Substring(1).ToLowerInvariant();
        return "StepsType_" + string.Join("_", parts);
    }

    // ---- 譜面ファイルの識別子 ----------------------------------------------------------
    // 0.5.0 の MD5Hash と 0.4.19 の OnlineHash は、どちらも譜面の矢印データ部分(.sm は #NOTES の 6 番目の欄、
    // .ssc は #NOTES)の前後空白を除いた文字列から作る。MD5 / CRC32(2^31 以上は 2147483647)。
    public class Chart { public string Type, Diff, Desc, Md5, Online; }

    static readonly Dictionary<string, List<Chart>> ChartCache = new Dictionary<string, List<Chart>>();
    static readonly uint[] CrcTable = MakeCrc();
    static uint[] MakeCrc() { var t = new uint[256]; for (uint i = 0; i < 256; i++) { uint c = i; for (int k = 0; k < 8; k++) c = (c & 1) != 0 ? 0xEDB88320u ^ (c >> 1) : c >> 1; t[i] = c; } return t; }
    static string OnlineHash(byte[] b) { uint c = 0xFFFFFFFFu; foreach (byte x in b) c = CrcTable[(c ^ x) & 0xFF] ^ (c >> 8); c ^= 0xFFFFFFFFu; return c >= 2147483648u ? "2147483647" : c.ToString(CultureInfo.InvariantCulture); }
    static string Md5(byte[] b) { using (var m = System.Security.Cryptography.MD5.Create()) return BitConverter.ToString(m.ComputeHash(b)).Replace("-", "").ToLowerInvariant(); }

    public static void ClearCache() { ChartCache.Clear(); }

    static Chart MakeChart(string type, string diff, string desc, string notes, bool ssc = false)
    {
        var b = Encoding.UTF8.GetBytes(ssc ? notes : notes.Trim());
        return new Chart { Type = type.Trim(), Diff = diff.Trim(), Desc = desc.Trim(), Md5 = Md5(b), Online = OnlineHash(b) };
    }

    // 曲フォルダ(グループ/曲/)の譜面一覧。曲フォルダが見つからなければ null
    public static List<Chart> Charts(string[] roots, string rel)
    {
        List<Chart> r;
        if (ChartCache.TryGetValue(rel, out r)) return r;
        string dir = null;
        foreach (var root in roots ?? new string[0])
        {
            if (string.IsNullOrEmpty(root)) continue;
            var p = System.IO.Path.Combine(root, rel.TrimEnd('/').Replace('/', '\\'));
            if (System.IO.Directory.Exists(p)) { dir = p; break; }
        }
        if (dir != null)
        {
            r = new List<Chart>();
            var files = System.IO.Directory.GetFiles(dir).OrderBy(f => f, StringComparer.OrdinalIgnoreCase).ToList();
            var file = files.FirstOrDefault(f => f.EndsWith(".ssc", StringComparison.OrdinalIgnoreCase)) ?? files.FirstOrDefault(f => f.EndsWith(".sm", StringComparison.OrdinalIgnoreCase));
            if (file != null)
            {
                var txt = Encoding.UTF8.GetString(System.IO.File.ReadAllBytes(file));
                if (file.EndsWith(".ssc", StringComparison.OrdinalIgnoreCase))
                {
                    var blocks = txt.Split(new[] { "#NOTEDATA:" }, StringSplitOptions.None);
                    for (int i = 1; i < blocks.Length; i++)
                    {
                        var n = System.Text.RegularExpressions.Regex.Match(blocks[i], "#NOTES2?:(.*?);", System.Text.RegularExpressions.RegexOptions.Singleline);
                        if (!n.Success) continue;
                        Func<string, string> g = k => { var m = System.Text.RegularExpressions.Regex.Match(blocks[i], "#" + k + ":([^;]*);"); return m.Success ? m.Groups[1].Value : ""; };
                        r.Add(MakeChart(g("STEPSTYPE"), g("DIFFICULTY"), g("DESCRIPTION"), n.Groups[1].Value, true));
                    }
                }
                else
                {
                    var blocks = System.Text.RegularExpressions.Regex.Split(txt, "#NOTES:");
                    for (int i = 1; i < blocks.Length; i++)
                    {
                        var p = blocks[i].Split(';')[0].Split(':');
                        if (p.Length < 6) continue;
                        r.Add(MakeChart(p[0], p[2], p[1], p[5]));
                    }
                }
            }
        }
        ChartCache[rel] = r;
        return r;
    }

    // ---- 曲・コースの場所の書き方(Songs/ か AdditionalSongs/) ---------------------------
    static bool InRoots(string[] roots, string rel, bool isFile)
    {
        if (roots == null) return false;
        var p = rel.TrimEnd('/').Replace('/', '\\');
        foreach (var r in roots)
        {
            if (string.IsNullOrEmpty(r)) continue;
            var full = System.IO.Path.Combine(r, p);
            if (isFile ? System.IO.File.Exists(full) : System.IO.Directory.Exists(full)) return true;
        }
        return false;
    }

    static string FixPrefix(string value, string kind, string[] main, string[] add)
    {
        string addName = "Additional" + kind + "/", mainName = kind + "/";
        bool isFile = kind == "Courses";
        string prefix, rel;
        if (value.StartsWith(addName)) { prefix = addName; rel = value.Substring(addName.Length); }
        else if (value.StartsWith(mainName)) { prefix = mainName; rel = value.Substring(mainName.Length); }
        else return value;
        if (prefix == mainName && InRoots(main, rel, isFile)) return value;
        if (prefix == addName && InRoots(add, rel, isFile)) return value;
        if (prefix == mainName && InRoots(add, rel, isFile)) return addName + rel;
        if (prefix == addName && InRoots(main, rel, isFile)) return mainName + rel;
        return value;
    }

    static XmlElement NewElem(XmlDocument d, string name, params string[] attrs)
    {
        var e = d.CreateElement(name);
        for (int i = 0; i + 1 < attrs.Length; i += 2) e.SetAttribute(attrs[i], attrs[i + 1]);
        return e;
    }

    // 同じ見出しになった記録(HighScoreList)を 1 つにまとめる
    static XmlElement Combine(XmlDocument d, XmlElement head, List<XmlElement> items)
    {
        XmlElement acc = null;
        foreach (var it in items)
        {
            var hsl = it["HighScoreList"];
            if (hsl == null) continue;
            if (acc == null) acc = (XmlElement)d.ImportNode(hsl, true);
            else MergeScoreList(acc, hsl, null);
        }
        if (acc != null) head.AppendChild(acc);
        else foreach (var it in items) foreach (var k in Kids(it)) head.AppendChild(d.ImportNode(k, true));
        return head;
    }

    // 版の書き方("05" か "04")と曲の場所の書き方をそろえ、同じ譜面の記録を 1 つにまとめた複製を返す。
    // 譜面が分かるものは今の譜面の識別子(MD5Hash / OnlineHash)を付ける。往復しても同じ形に戻る。
    // 曲フォルダが見つからない記録は、書き方だけ変えて残す(識別子は 0.5.0 なら ''、0.4.19 なら 2147483647)。
    public static XmlDocument Normalize(XmlDocument src, string fmt, string[] songRoots,
        string[] songs, string[] addSongs, string[] courses, string[] addCourses)
    {
        var d = (XmlDocument)src.Clone();
        foreach (XmlElement e in d.GetElementsByTagName("Song")) if (e.HasAttribute("Dir")) e.SetAttribute("Dir", FixPrefix(e.GetAttribute("Dir"), "Songs", songs, addSongs));
        foreach (XmlElement e in d.GetElementsByTagName("Course")) if (e.HasAttribute("Path")) e.SetAttribute("Path", FixPrefix(e.GetAttribute("Path"), "Courses", courses, addCourses));
        bool to05 = fmt == "05";

        var ss = d.DocumentElement["SongScores"];
        if (ss != null)
        {
            var songOrder = new List<string>(); var songItems = new Dictionary<string, List<XmlElement>>();
            foreach (var song in Kids(ss))
            {
                var dir = song.GetAttribute("Dir");
                if (!songItems.ContainsKey(dir)) { songOrder.Add(dir); songItems[dir] = new List<XmlElement>(); }
                songItems[dir].AddRange(Kids(song));
            }
            while (ss.FirstChild != null) ss.RemoveChild(ss.FirstChild);
            foreach (var dir in songOrder)
            {
                int cut = dir.IndexOf("Songs/");
                var rel = cut >= 0 ? dir.Substring(cut + 6) : dir;
                var charts = Charts(songRoots, rel);
                var order = new List<string>(); var heads = new Dictionary<string, XmlElement>(); var items = new Dictionary<string, List<XmlElement>>();
                foreach (var st in songItems[dir])
                {
                    if (st.Name != "Steps") continue;
                    string type = OldType(st.GetAttribute("StepsType")), diff = st.GetAttribute("Difficulty");
                    string md5 = st.GetAttribute("MD5Hash"), desc = st.GetAttribute("OnlineDescription");
                    bool is05 = st.HasAttribute("MD5Hash") || st.GetAttribute("StepsType").StartsWith("StepsType_");
                    Chart c = null;
                    if (charts != null)
                    {
                        var cands = charts.Where(x => x.Type == type && string.Equals(x.Diff, diff, StringComparison.OrdinalIgnoreCase)).ToList();
                        if (cands.Count == 1) c = cands[0];
                        else if (cands.Count > 1) c = cands.FirstOrDefault(x => is05 ? x.Md5 == md5 : x.Desc == desc);
                    }
                    XmlElement head;
                    if (to05)
                    {
                        string hash = c != null ? c.Md5 : (is05 ? md5 : "");
                        head = NewElem(d, "Steps", "ChartType", type.Replace('-', '_'), "Difficulty", diff, "MD5Hash", hash, "StepsType", NewType(type));
                    }
                    else
                    {
                        string online = c != null ? c.Online : (is05 ? "2147483647" : st.GetAttribute("OnlineHash"));
                        string dsc = c != null ? c.Desc : (is05 ? "" : desc);
                        head = NewElem(d, "Steps", "Difficulty", diff, "OnlineDescription", dsc, "OnlineHash", online, "StepsType", type);
                    }
                    var key = Key(head);
                    if (!heads.ContainsKey(key)) { order.Add(key); heads[key] = head; items[key] = new List<XmlElement>(); }
                    items[key].Add(st);
                }
                var songEl = NewElem(d, "Song", "Dir", dir);
                foreach (var key in order) songEl.AppendChild(Combine(d, heads[key], items[key]));
                ss.AppendChild(songEl);
            }
        }

        var cs = d.DocumentElement["CourseScores"];
        if (cs != null)
        {
            var cOrder = new List<string>(); var cHeads = new Dictionary<string, XmlElement>(); var cItems = new Dictionary<string, List<XmlElement>>();
            foreach (var course in Kids(cs))
            {
                var key = Key(course);
                if (!cItems.ContainsKey(key)) { cOrder.Add(key); cHeads[key] = course; cItems[key] = new List<XmlElement>(); }
                cItems[key].AddRange(Kids(course));
            }
            while (cs.FirstChild != null) cs.RemoveChild(cs.FirstChild);
            foreach (var ck in cOrder)
            {
                var src0 = cHeads[ck];
                var courseEl = d.CreateElement("Course");
                foreach (XmlAttribute a in src0.Attributes) courseEl.SetAttribute(a.Name, a.Value);
                if (cItems[ck].Count == 0) { cs.AppendChild(courseEl); continue; }   // <Course …/> のまま
                var order = new List<string>(); var heads = new Dictionary<string, XmlElement>(); var items = new Dictionary<string, List<XmlElement>>();
                foreach (var tr in cItems[ck])
                {
                    if (tr.Name != "Trail") continue;
                    string type = OldType(tr.GetAttribute("StepsType")), cd = tr.GetAttribute("CourseDifficulty");
                    var head = to05 ? NewElem(d, "Trail", "ChartType", type.Replace('-', '_'), "CourseDifficulty", cd, "StepsType", NewType(type))
                                    : NewElem(d, "Trail", "CourseDifficulty", cd, "StepsType", type);
                    var key = Key(head);
                    if (!heads.ContainsKey(key)) { order.Add(key); heads[key] = head; items[key] = new List<XmlElement>(); }
                    items[key].Add(tr);
                }
                foreach (var key in order) courseEl.AppendChild(Combine(d, heads[key], items[key]));
                cs.AppendChild(courseEl);
            }
        }
        return d;
    }

    // 譜面 / コースごとの自己ベスト(書き方・曲の場所の書き方・識別子の違いは無視)。合わせた後に下がっていないかの検査用。
    public static Dictionary<string, long> Bests(XmlDocument d)
    {
        var r = new Dictionary<string, long>();
        foreach (var sec in new[] { "SongScores", "CourseScores" })
        {
            var s = d.DocumentElement[sec];
            if (s == null) continue;
            foreach (var item in Kids(s))
            {
                string id = item.GetAttribute("Dir") + item.GetAttribute("Path") + item.GetAttribute("FullTitle");
                int i = id.IndexOf("Songs/"); if (i < 0) i = id.IndexOf("Courses/");
                if (i >= 0) id = id.Substring(i);
                if (id.StartsWith("Additional")) id = id.Substring(10);
                foreach (var st in Kids(item))
                {
                    string key = sec + "|" + id + "|" + OldType(st.GetAttribute("StepsType")) + "|" + st.GetAttribute("Difficulty") + st.GetAttribute("CourseDifficulty");
                    long best = 0;
                    var hsl = st["HighScoreList"];
                    if (hsl != null) foreach (var h in Kids(hsl)) if (h.Name == "HighScore" && h["Score"] != null) { long v; if (long.TryParse(h["Score"].InnerText, out v) && v > best) best = v; }
                    long prev;
                    if (!r.TryGetValue(key, out prev) || best > prev) r[key] = best;
                }
            }
        }
        return r;
    }
}
