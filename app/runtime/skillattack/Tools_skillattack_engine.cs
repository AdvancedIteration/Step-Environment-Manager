// Tools_skillattack.ps1 が Add-Type で読み込む集計エンジン(→ docs/skill-attack.md「サーバーに負荷をかけない取得」)。
// Windows PowerShell 5.1 の Add-Type は .NET Framework の C# 5 コンパイラで通すので、
// 文字列補間 $"..." / ?. / out var / 式形式メンバーは使わないこと。
//
// データの置き場(Save/SkillAttack/db/):
//   score_<DDR-CODE>.txt  SA の個人データ(http://skillattack.com/sa4/data/dancer/<code>/score_<code>.txt)と同じ形式。
//                         TSV: index, style(0 SP / 1 DP), sequence(0..4), code, 日時(YYMMDDHHMM), score, fc, title, ""
//                         **更新履歴**(同じ譜面が更新のたびに 1 行ずつ増える。日時の昇順)。集計では Collapse で譜面ごとに 1 行にする。
//                         取得したものは受け取ったバイト列をそのまま保存。曲別ページのキャッシュから作った「種」は
//                         譜面ごとに 1 行で、日時と title が空。
//   1 行 = 1 譜面。曲別ページ(PHP)を叩かずに、1 人ぶんの静的ファイルだけで全国 1 位 / エリア 1 位を手元で計算する。

using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Text;
using System.Text.RegularExpressions;

public class SaRow
{
    public int Idx;      // SA の曲 index
    public int Col;      // 0..4 = SP BEGINNER..CHALLENGE / 5..8 = DP BASIC..CHALLENGE
    public long Score;
    public int Fc;       // 0 なし / 1 FC / 2 PFC / 3 MFC
    public string Date;  // "YYYY/MM/DD HH:MM"。分からなければ ""
}

public class SaRecord
{
    public string Kind;   // "national" / "area" / "rival"
    public string Key;    // area のキー(SA のエリア名)/ rival のコード / national は ""
    public int Idx;
    public int Col;
    public long Score;
    public string Code;
    public int Fc;
    public int Ties;
    public string Date;
}

public static class SaEngine
{
    static readonly Encoding Sjis = Encoding.GetEncoding(932);
    static long K(int idx, int col) { return (long)idx * 16L + (long)col; }

    // ------------------------------------------------------------ txt
    static string ConvDate(string s)
    {
        s = (s ?? "").Trim();
        if (s.Length == 10)
        {
            bool ok = true;
            foreach (char ch in s) { if (ch < '0' || ch > '9') { ok = false; break; } }
            if (ok)
                return "20" + s.Substring(0, 2) + "/" + s.Substring(2, 2) + "/" + s.Substring(4, 2) + " " + s.Substring(6, 2) + ":" + s.Substring(8, 2);
        }
        return "";
    }

    // 1 人ぶんの txt を読む。形式が想定と違えば null(呼び出し側はその人のデータを書き換えない)。
    public static List<SaRow> ParseTxt(byte[] bytes, string code, out string error)
    {
        error = "";
        var rows = new List<SaRow>();
        if (bytes == null || bytes.Length == 0) { return rows; }
        string text = Sjis.GetString(bytes);
        // HTML が返ってきた(エラーページ等)なら受け付けない
        string head = text.Length > 200 ? text.Substring(0, 200) : text;
        if (head.IndexOf("<html", StringComparison.OrdinalIgnoreCase) >= 0 || head.IndexOf("<!DOCTYPE", StringComparison.OrdinalIgnoreCase) >= 0)
        {
            error = "html";
            return null;
        }
        int bad = 0, lineNo = 0;
        foreach (string raw in text.Split('\n'))
        {
            string line = raw.TrimEnd('\r');
            if (line.Length == 0) continue;
            lineNo++;
            string[] f = line.Split('\t');
            if (f.Length < 7) { bad++; continue; }
            int idx, style, seq, fc; long score;
            if (!int.TryParse(f[0], out idx) || !int.TryParse(f[1], out style) || !int.TryParse(f[2], out seq)
                || !long.TryParse(f[5].Replace(",", ""), out score)) { bad++; continue; }
            if (!int.TryParse(f[6], out fc)) fc = 0;
            if (f[3].Trim() != code) { bad++; continue; }
            int col;
            if (style == 0 && seq >= 0 && seq <= 4) col = seq;
            else if (style == 1 && seq >= 1 && seq <= 4) col = 4 + seq;
            else continue;
            if (score < 0 || score > 1000000) { bad++; continue; }
            if (fc < 0 || fc > 3) fc = 0;
            var r = new SaRow();
            r.Idx = idx; r.Col = col; r.Score = score; r.Fc = fc; r.Date = ConvDate(f[4]);
            rows.Add(r);
        }
        if (lineNo > 0 && bad * 2 > lineNo)
        {
            error = "format (" + bad + "/" + lineNo + " lines unreadable)";
            return null;
        }
        return rows;
    }

    // txt は更新履歴(同じ譜面が更新のたびに 1 行ずつ増える。2019 年の実物で 258 行中 57 譜面が重複)。
    // 譜面ごとに 1 行へまとめる: 点数 = 最大 / FC = 最大(1,000,000 点は MFC)/ 日時 = 最大点の行のうち最も新しいもの。
    public static List<SaRow> Collapse(List<SaRow> rows)
    {
        var map = new Dictionary<long, SaRow>();
        var order = new List<long>();
        foreach (var r in rows)
        {
            long k = K(r.Idx, r.Col);
            string d = r.Date ?? "";
            SaRow b;
            if (!map.TryGetValue(k, out b))
            {
                b = new SaRow();
                b.Idx = r.Idx; b.Col = r.Col; b.Score = r.Score; b.Fc = r.Fc; b.Date = d;
                map[k] = b; order.Add(k);
                continue;
            }
            if (r.Fc > b.Fc) b.Fc = r.Fc;
            if (r.Score > b.Score) { b.Score = r.Score; b.Date = d; }
            else if (r.Score == b.Score && string.CompareOrdinal(d, b.Date) > 0) b.Date = d;
        }
        var outList = new List<SaRow>(order.Count);
        foreach (long k in order)
        {
            SaRow b = map[k];
            if (b.Score >= 1000000 && b.Fc < 3) b.Fc = 3;
            outList.Add(b);
        }
        return outList;
    }

    // 集計用(譜面ごとに 1 行)。保存は受け取った履歴のまま。
    public static List<SaRow> LoadDancer(string path, string code)
    {
        if (!File.Exists(path)) return new List<SaRow>();
        string err;
        var rows = ParseTxt(File.ReadAllBytes(path), code, out err);
        return rows == null ? new List<SaRow>() : Collapse(rows);
    }

    // 取り直した txt を保存する前に、同じ点数なら前のデータの FC の段を残す
    // (SA の txt の fc 列が 0/1 しか持たない場合に、曲別ページ由来の PFC/MFC を失わないため。未確認の保険)。
    public static byte[] MergeKeepFc(byte[] fetched, string oldPath, string code, out int kept)
    {
        kept = 0;
        string err;
        var neu = ParseTxt(fetched, code, out err);
        if (neu == null || !File.Exists(oldPath)) return fetched;
        var old = LoadDancer(oldPath, code);     // 譜面ごとの最大点・最大 FC
        var oldMap = new Dictionary<long, SaRow>();
        foreach (var r in old) oldMap[K(r.Idx, r.Col)] = r;
        bool changed = false;
        foreach (var r in neu)
        {
            SaRow o;
            if (oldMap.TryGetValue(K(r.Idx, r.Col), out o) && o.Score == r.Score && o.Fc > r.Fc)
            {
                r.Fc = o.Fc; changed = true; kept++;
            }
        }
        if (!changed) return fetched;
        return Sjis.GetBytes(FormatTxt(code, neu));
    }

    public static string FormatTxt(string code, List<SaRow> rows)
    {
        var sb = new StringBuilder();
        foreach (var r in rows)
        {
            int style = r.Col <= 4 ? 0 : 1;
            int seq = r.Col <= 4 ? r.Col : r.Col - 4;
            string d = "";
            if (!string.IsNullOrEmpty(r.Date) && r.Date.Length == 16)
                d = r.Date.Substring(2, 2) + r.Date.Substring(5, 2) + r.Date.Substring(8, 2) + r.Date.Substring(11, 2) + r.Date.Substring(14, 2);
            sb.Append(r.Idx).Append('\t').Append(style).Append('\t').Append(seq).Append('\t').Append(code).Append('\t')
              .Append(d).Append('\t').Append(r.Score).Append('\t').Append(r.Fc).Append('\t').Append('\t').Append('\n');
        }
        return sb.ToString();
    }

    // ------------------------------------------------------------ 曲別ページのキャッシュ → 種
    static string HtmlDecode(string s) { return System.Net.WebUtility.HtmlDecode(s); }

    static readonly Regex TokenRe = new Regex("'(?:[^'\\\\]|\\\\.)*'|\"(?:[^\"\\\\]|\\\\.)*\"|[^,]+", RegexOptions.Compiled);
    static readonly Regex BoundaryRe = new Regex("^((?:'(?:[^'\\\\]|\\\\.)*'|\"(?:[^\"\\\\]|\\\\.)*\"|[^()'\"])*)\\)", RegexOptions.Compiled | RegexOptions.Singleline);
    static readonly Regex UnescRe = new Regex("\\\\(.)", RegexOptions.Compiled);

    // Tools_skillattack.ps1 の Get-JsArray と同じ規則(最後の宣言を採る / クォートは外す / 空は捨てる)
    public static List<string> JsArray(string text, string name)
    {
        var ms = Regex.Matches(text, "\\b" + Regex.Escape(name) + "\\s*=\\s*new Array\\(");
        if (ms.Count == 0) return null;
        Match m = ms[ms.Count - 1];
        string rest = text.Substring(m.Index + m.Length);
        Match b = BoundaryRe.Match(rest);
        if (!b.Success) return null;
        var res = new List<string>();
        foreach (Match t in TokenRe.Matches(b.Groups[1].Value))
        {
            string raw = t.Value;
            if (raw.Length >= 2 && raw[0] == raw[raw.Length - 1] && (raw[0] == '\'' || raw[0] == '"'))
                res.Add(HtmlDecode(UnescRe.Replace(raw.Substring(1, raw.Length - 2), "$1")));
            else
            {
                string tok = raw.Trim();
                if (tok.Length == 0) continue;
                res.Add(tok);
            }
        }
        return res;
    }

    static string DecodeHtml(byte[] bytes)
    {
        string probe = Encoding.ASCII.GetString(bytes, 0, Math.Min(bytes.Length, 4096)).ToLowerInvariant();
        Encoding enc = Sjis;
        if (probe.Contains("charset=utf-8") || probe.Contains("charset=\"utf-8\"")) enc = Encoding.UTF8;
        else if (probe.Contains("euc-jp")) { try { enc = Encoding.GetEncoding("euc-jp"); } catch { } }
        return enc.GetString(bytes);
    }

    static readonly string[] Cols = { "Gsp", "Bsp", "Dsp", "Esp", "Csp", "Bdp", "Ddp", "Edp", "Cdp" };

    // cacheDir の music_<idx>.html をすべて読み、dbDir に score_<code>.txt(日時なし)を書く。戻り値 = 書いた人数。
    // 既にある score_<code>.txt は上書きしない(取得済みのデータを古い種で潰さない)。
    public static int SeedFromMusicCache(string cacheDir, string dbDir, Action<string> log)
    {
        Directory.CreateDirectory(dbDir);
        var map = new Dictionary<string, List<long>>();   // code → packed(idx<<32 | col<<28 | fc<<24 | score)
        string[] files = Directory.GetFiles(cacheDir, "music_*.html");
        int n = 0;
        foreach (string path in files)
        {
            n++;
            string nm = Path.GetFileNameWithoutExtension(path);
            int idx;
            if (!int.TryParse(nm.Substring(6), out idx)) continue;
            string text = DecodeHtml(File.ReadAllBytes(path));
            var codes = JsArray(text, "dsDdrcode");
            if (codes == null) continue;
            var scoreCols = new List<string>[9];
            var fcCols = new List<string>[9];
            for (int c = 0; c < 9; c++)
            {
                scoreCols[c] = JsArray(text, "dsScore" + Cols[c]) ?? new List<string>();
                fcCols[c] = JsArray(text, "ddFc" + Cols[c]) ?? new List<string>();
            }
            for (int i = 0; i < codes.Count; i++)
            {
                string code = codes[i];
                List<long> lst = null;
                for (int c = 0; c < 9; c++)
                {
                    if (i >= scoreCols[c].Count) continue;
                    string s = scoreCols[c][i].Replace(",", "").Trim();
                    long score;
                    if (!long.TryParse(s, out score) || score < 0 || score > 1000000) continue;
                    int fc = 0;
                    if (i < fcCols[c].Count) int.TryParse(fcCols[c][i], out fc);
                    if (fc < 0 || fc > 3) fc = 0;
                    if (lst == null && !map.TryGetValue(code, out lst)) { lst = new List<long>(); map[code] = lst; }
                    lst.Add((long)idx * 4294967296L + (long)c * 268435456L + (long)fc * 16777216L + score);
                }
            }
            if (log != null && n % 100 == 0) log("  seed " + n + "/" + files.Length);
        }
        int written = 0;
        foreach (var kv in map)
        {
            string outPath = Path.Combine(dbDir, "score_" + kv.Key + ".txt");
            if (File.Exists(outPath)) continue;
            var rows = new List<SaRow>();
            foreach (long p in kv.Value)
            {
                var r = new SaRow();
                r.Idx = (int)(p >> 32); r.Col = (int)((p >> 28) & 0xF); r.Fc = (int)((p >> 24) & 0xF); r.Score = p & 0xFFFFFF; r.Date = "";
                rows.Add(r);
            }
            rows.Sort(delegate (SaRow a, SaRow bb) { int x = a.Idx.CompareTo(bb.Idx); return x != 0 ? x : a.Col.CompareTo(bb.Col); });
            File.WriteAllBytes(outPath, Encoding.ASCII.GetBytes(FormatTxt(kv.Key, rows)));
            written++;
        }
        return written;
    }

    // ------------------------------------------------------------ 集計
    class Cand { public string Code; public int Fc; public string Date; public string Sort1; public double Skill; }

    class Best
    {
        public long Score = -1;
        public List<Cand> Tied = new List<Cand>();
        public void Offer(long score, Cand c)
        {
            if (score > Score) { Score = score; Tied.Clear(); Tied.Add(c); }
            else if (score == Score) Tied.Add(c);
        }
    }

    // 同点の決め方(ユーザー判断 2026-09-16):その譜面の更新日時が新しい人 → 分からなければその人の最終更新日 → スキルポイント
    static Cand Pick(List<Cand> tied)
    {
        Cand best = tied[0];
        for (int i = 1; i < tied.Count; i++)
        {
            Cand c = tied[i];
            int x = string.CompareOrdinal(c.Sort1, best.Sort1);
            if (x > 0 || (x == 0 && c.Skill > best.Skill)) best = c;
        }
        return best;
    }

    // codes: 登録者(トップページにいる人だけ集計に入れる)。areas: SA のエリア名(集計したいもの)。rivals: コード。
    public static List<SaRecord> Compute(string dbDir, string[] codes, string[] codeArea, string[] codeUpdate, double[] codeSkill,
                                         string[] wantAreas, string[] rivals, HashSet<int> wantIdx, Action<string> log)
    {
        var national = new Dictionary<long, Best>();
        var areaBest = new Dictionary<string, Dictionary<long, Best>>();
        foreach (string a in wantAreas) if (!areaBest.ContainsKey(a)) areaBest[a] = new Dictionary<long, Best>();
        var rivalSet = new HashSet<string>(rivals);
        var outList = new List<SaRecord>();
        int loaded = 0, rowsTotal = 0;
        for (int i = 0; i < codes.Length; i++)
        {
            string code = codes[i];
            string path = Path.Combine(dbDir, "score_" + code + ".txt");
            if (!File.Exists(path)) continue;
            var rows = LoadDancer(path, code);
            loaded++; rowsTotal += rows.Count;
            Dictionary<long, Best> ab = null;
            if (!string.IsNullOrEmpty(codeArea[i])) areaBest.TryGetValue(codeArea[i], out ab);
            bool isRival = rivalSet.Contains(code);
            foreach (var r in rows)
            {
                if (wantIdx != null && !wantIdx.Contains(r.Idx)) continue;
                long key = K(r.Idx, r.Col);
                var c = new Cand();
                c.Code = code; c.Fc = r.Fc; c.Date = r.Date;
                c.Sort1 = !string.IsNullOrEmpty(r.Date) ? r.Date : (codeUpdate[i] ?? "");
                c.Skill = codeSkill[i];
                Best b;
                if (!national.TryGetValue(key, out b)) { b = new Best(); national[key] = b; }
                b.Offer(r.Score, c);
                if (ab != null)
                {
                    Best b2;
                    if (!ab.TryGetValue(key, out b2)) { b2 = new Best(); ab[key] = b2; }
                    b2.Offer(r.Score, c);
                }
                if (isRival)
                {
                    var rec = new SaRecord();
                    rec.Kind = "rival"; rec.Key = code; rec.Idx = r.Idx; rec.Col = r.Col; rec.Score = r.Score;
                    rec.Code = code; rec.Fc = r.Fc; rec.Ties = 1; rec.Date = r.Date;
                    outList.Add(rec);
                }
            }
        }
        if (log != null) log("  db: " + loaded + " dancers, " + rowsTotal + " rows");
        foreach (var kv in national) outList.Add(MakeRec("national", "", kv.Key, kv.Value));
        foreach (var akv in areaBest)
            foreach (var kv in akv.Value) outList.Add(MakeRec("area", akv.Key, kv.Key, kv.Value));
        return outList;
    }

    static SaRecord MakeRec(string kind, string key, long chart, Best b)
    {
        Cand w = Pick(b.Tied);
        var rec = new SaRecord();
        rec.Kind = kind; rec.Key = key; rec.Idx = (int)(chart >> 4); rec.Col = (int)(chart & 0xF);
        rec.Score = b.Score; rec.Code = w.Code; rec.Fc = w.Fc; rec.Ties = b.Tied.Count;
        rec.Date = !string.IsNullOrEmpty(w.Date) ? w.Date : w.Sort1;
        return rec;
    }
}
