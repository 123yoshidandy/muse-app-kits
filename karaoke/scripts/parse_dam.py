"""DAM★とも生データ（raw/YYYY-MM-DD_dam_<種類>.md）をスペース取り込み形式へ変換する。

使い方:
  python3 parse_dam.py [生データのフォルダ] [出力先] [--date YYYY-MM-DD] [--since YYYY-MM-DD]
    フォルダの既定値はスクリプトと同じ場所の raw/、出力先の既定値はスクリプトと同じ場所
    --date  変換する取得日。省略すると最新の取得日
    --since この日より前のカロリーりれき・みんなのりれきを使わない。
            2回目以降の取得では前回の取得日を指定する（取り込み済みの採点は今回の生データに
            ないため、指定しないと「採点なし」として二重に作られる）
  エラーがあれば終了コード1（dam_parse_report.json を確認してから取り込む）

入力の種類（書式は ../samples/README.md。ない種類は飛ばす）:
  ai / dxg / dx / ii / ranking_million / savedlists / partial / myhistory / calorie
  件数が多いときは _001-100 のような範囲を付けて分割できる（例: 2026-01-03_dam_dxg_001-100.md）

出力:
  - dam_{ai,dxg,dx,ii,ranking,million,saved_extra,unscored}_records.json（importrecords 用）
  - dam_registered_items.json（importregistereditems 用）
  - dam_parse_report.json（件数・照合結果）

任意の入力:
  - raw/dam_saved_links.json（一覧だけでは対応付けできない保存リストの指定）
    {"ai":  [{"sungAt": "2026-01-02T20:00", "title": "曲名", "score": 85.0}],
     "dxg": [{"sungAt": "2026-01-02T20:00", "title": "曲名"}]}
    ai は日付・曲名・点数、dxg は日時（分まで）・曲名で照合する。

方針:
  - 数値は表示値のみ。算出値は使わない。
  - ランキングバトルとDXの同一歌唱は、スペース側の統合（歌唱日時＋曲名）に任せる。
  - みんなのりれきは、ほかの記録に同日同曲がないDAM★とも録音だけを取り込む（重複回避）。
  - ミリオンの総合点は100万点台のため score には入れず details に記録する。
"""

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

RAW_DIR = Path(__file__).parent / "raw"
OUT_DIR = Path(__file__).parent
DATE = ""

FILE_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})_dam_([a-z_]+?)(?:_\d+-\d+)?\.md$")
KINDS = {"ai", "dxg", "dx", "ii", "ranking_million", "savedlists", "partial", "myhistory", "calorie"}


def latest_date():
    dates = [m.group(1) for m in (FILE_RE.match(p.name) for p in RAW_DIR.glob("*.md"))
             if m and m.group(2) in KINDS]
    return max(dates, default=None)


def read_lines(kind):
    """対象の取得日・種類の全ファイルを、名前順に (ファイル名, 行) で返す。"""
    for path in sorted(RAW_DIR.glob(f"{DATE}_dam_*.md")):
        m = FILE_RE.match(path.name)
        if m and m.group(2) == kind:
            for line in path.read_text(encoding="utf-8").splitlines():
                yield path.name, line.strip()


ANALYSIS_CODE_RE = re.compile(r"^- (A\d+)「(.+)」$")

# 例（架空）: #1 2026/01/02 20:00 曲名/アーティスト名 85.000 2.000 84.000 80% 70 70 10 5 0 70 LT3.0 VB1 2秒3回 ボックス形(A-1) 安定性7/10 リズム中央 レ〜ソ A1
AI_LINE_RE = re.compile(
    r"^#(\d+) (\d{4})/(\d{2})/(\d{2}) (\d{2}):(\d{2}) (.+?) "
    r"(\d+\.\d{3}) (\d+\.\d{3}) (全国平均0\.000（表示どおり）|\d+\.\d{3}) "
    r"(\d+)% (\d+) (\d+) (\d+) (\d+) (\d+) (\d+) "
    r"LT([\d.]+) VB([\d.]+) (\d+)秒(\d+)回 (\S+) 安定性(\S+) リズム(\S+) (\S+) (A\d+)$"
)


def parse_ai():
    codes = {}
    records = []
    errors = []
    for fname, line in read_lines("ai"):
        m = ANALYSIS_CODE_RE.match(line.strip())
        if m:
            codes[m.group(1)] = m.group(2)
            continue
        if not re.match(r"^#\d+ ", line):
            continue
        m = AI_LINE_RE.match(line.strip())
        if not m:
            errors.append({"file": fname, "line": line[:120]})
            continue
        (num, y, mo, d, hh, mm, title_artist, score, bonus, national,
         pitch, expression, dynamics, shakuri, kobushi, fall, ai_sense,
         lt, vb, vib_sec, vib_count, vib_type, stability, rhythm, voice_range, code) = m.groups()
        if "/" in title_artist:
            title, artist = title_artist.rsplit("/", 1)
        else:
            title, artist = title_artist, ""
        details = {
            "Ai感性ボーナス": float(bonus),
            "音程正解率": int(pitch),
            "表現力": int(expression),
            "抑揚": int(dynamics),
            "しゃくり": int(shakuri),
            "こぶし": int(kobushi),
            "フォール": int(fall),
            "Ai感性": int(ai_sense),
            "ロングトーン上手さ": float(lt),
            "ビブラート上手さ": float(vb),
            "ビブラート合計秒数": int(vib_sec),
            "ビブラート回数": int(vib_count),
            "ビブラートタイプ": vib_type,
            "安定性": f"{stability}（目視読み取り）",
            "リズム": f"{rhythm}（目視読み取り）",
            "声域": voice_range,
            "分析レポート": codes.get(code, code),
            "グラフ表示のみ": "レーダーチャート・音程グラフ・Ai感性グラフ",
            "表示なし": "全国順位・参加人数・自己ベスト・機種名・キー",
        }
        if national.startswith("全国平均"):
            details["全国平均"] = "0.000（表示どおり）"
        else:
            details["全国平均"] = float(national)
        records.append({
            "sungAt": f"{y}-{mo}-{d}T{hh}:{mm}:00+09:00",
            "title": title,
            "artist": artist,
            "method": "精密採点Ai",
            "score": float(score),
            "source": "DAM★とも",
            "details": details,
            "_num": int(num),
        })
    return records, codes, errors


G_CODE_RE = re.compile(r"^(G\d+) (.+)$")


def add_gauges(details, gauges):
    """安定性・リズムの列（任意）。列がなければ推測せず、項目を付けない。"""
    for name, value in zip(("安定性", "リズム"), gauges):
        details[name] = f"{value}（目視読み取り）"


def parse_dxg():
    codes = {}
    records = []
    errors = []
    for fname, line in read_lines("dxg"):
        m = G_CODE_RE.match(line)
        if m and "｜" not in line:
            codes[m.group(1)] = m.group(2)
            continue
        if not re.match(r"^#\d+｜", line):
            continue
        parts = line.split("｜")
        if len(parts) not in (20, 22):
            errors.append({"file": fname, "line": line[:120], "parts": len(parts)})
            continue
        parts, gauges = parts[:20], parts[20:]
        (num, dt, title, artist, score, key, bonus, national, pitch,
         expression, dynamics, shakuri, kobushi, fall, lt, vb,
         vib_sec, vib_count, vib_type, code) = parts
        dm = re.match(r"(\d{4})/(\d{2})/(\d{2}) (\d{2}):(\d{2})", dt)
        y, mo, d, hh, mm = dm.groups()
        details = {
            "キー変更": int(key),
            "全国平均": float(national),
            "音程正確率": int(pitch),
            "表現力": int(expression),
            "抑揚": int(dynamics),
            "しゃくり": int(shakuri),
            "こぶし": int(kobushi),
            "フォール": int(fall),
            "ロングトーン上手さ": float(lt),
            "ビブラート上手さ": float(vb),
            "ビブラート合計秒数": float(vib_sec.replace("秒", "")),
            "ビブラート回数": int(vib_count.replace("回", "")),
            "ビブラートタイプ": vib_type,
            "声域": "鍵盤の色分け表示のみ（音名ラベルなし）",
            "分析レポート": codes.get(code, code),
            "グラフ表示のみ": "レーダーチャート・音程グラフ・表現力グラフ",
            "表示なし": "全国順位・参加人数・自己ベスト・機種名",
        }
        add_gauges(details, gauges)
        if bonus == "表示なし":
            details["ボーナス"] = "表示なし"
        else:
            bm = re.match(r"(.+ボーナス)([\d.]+)", bonus)
            details["ボーナス種別"] = bm.group(1)
            details["ボーナス"] = float(bm.group(2))
        records.append({
            "sungAt": f"{y}-{mo}-{d}T{hh}:{mm}:00+09:00",
            "title": title,
            "artist": artist,
            "method": "精密採点DX-G",
            "score": float(score),
            "source": "DAM★とも",
            "details": details,
            "_num": int(num[1:]),
        })
    return records, codes, errors


def parse_dx():
    records = []
    errors = []
    for fname, line in read_lines("dx"):
        if not re.match(r"^#\d+｜", line):
            continue
        parts = line.split("｜")
        if len(parts) != 15:
            errors.append({"file": fname, "line": line[:120], "parts": len(parts)})
            continue
        (num, dt, title, artist, score, pitch, stability, dynamics,
         kobushi, shakuri, fall, lt, vb, vib_type, vib_sec) = parts
        dm = re.match(r"(\d{4})/(\d{2})/(\d{2}) (\d{2}):(\d{2}):(\d{2})", dt)
        y, mo, d, hh, mm, ss = dm.groups()
        records.append({
            "sungAt": f"{y}-{mo}-{d}T{hh}:{mm}:{ss}+09:00",
            "title": title,
            "artist": artist,
            "method": "精密採点DX",
            "score": float(score),
            "source": "DAM★とも",
            "details": {
                "音程": int(pitch),
                "安定性": int(stability),
                "抑揚": int(dynamics),
                "こぶし": int(kobushi),
                "しゃくり": int(shakuri),
                "フォール": int(fall),
                "ロングトーンのうまさ": int(lt),
                "ビブラートのうまさ": int(vb),
                "ビブラートタイプ": vib_type,
                "ビブラート合計秒数": float(vib_sec.replace("秒", "")),
                "表示なし": "全国平均・順位・キー変更・分析レポート文（リスト表示のみ）",
            },
            "_num": int(num[1:]),
        })
    return records, errors


def parse_ii():
    records = []
    errors = []
    for _, line in read_lines("ii"):
        if not re.match(r"^#\d+｜", line):
            continue
        parts = line.split("｜")
        if len(parts) != 17:
            errors.append({"line": line[:120], "parts": len(parts)})
            continue
        (num, dt, title, artist, score, key, vib_sec, vib_type, vib_rank,
         shakuri, pitch, rhythm, dynamics, pitch_marks, kobushi, fall, lt_rank) = parts
        dm = re.match(r"(\d{4})/(\d{2})/(\d{2}) (\d{2}):(\d{2}):(\d{2})", dt)
        y, mo, d, hh, mm, ss = dm.groups()
        marks = re.match(r"高音(◎|○|△) 低音(◎|○|△)", pitch_marks)
        records.append({
            "sungAt": f"{y}-{mo}-{d}T{hh}:{mm}:{ss}+09:00",
            "title": title,
            "artist": artist,
            "method": "精密採点II",
            "score": float(score),
            "source": "DAM★とも",
            "details": {
                "キー変更": int(key),
                "ビブラート秒数": float(vib_sec.replace("秒", "")),
                "ビブラートタイプ": vib_type,
                "ビブラートランク": vib_rank,
                "しゃくり": int(shakuri.replace("回", "")),
                "音程": pitch,
                "リズム": rhythm,
                "抑揚": dynamics,
                "高音記号": marks.group(1) if marks else pitch_marks,
                "低音記号": marks.group(2) if marks else "",
                "こぶし": int(kobushi.replace("回", "")),
                "フォール": int(fall.replace("回", "")),
                "ロングトーンランク": lt_rank,
                "表示なし": "全国平均・順位・分析レポート文。星・バーは目視読み取り",
            },
            "_num": int(num[1:]),
        })
    records.sort(key=lambda r: r["_num"])
    for r in records:
        r.pop("_num", None)
    return records, errors


def parse_ranking_million():
    ranking = []
    million = []
    errors = []
    section = None
    for _, line in read_lines("ranking_million"):
        if line.startswith("## ランキングバトル"):
            section = "ranking"
            continue
        if line.startswith("## 精密採点DXミリオン"):
            section = "million"
            continue
        if not re.match(r"^#\d+｜", line):
            continue
        parts = line.split("｜")
        if section == "ranking":
            if len(parts) != 6:
                errors.append({"ranking_line": line[:120], "parts": len(parts)})
                continue
            num, dt, title, artist, rank, score = parts
            dm = re.match(r"(\d{4})/(\d{2})/(\d{2}) (\d{2}):(\d{2}):(\d{2})", dt)
            y, mo, d, hh, mm, ss = dm.groups()
            ranking.append({
                "sungAt": f"{y}-{mo}-{d}T{hh}:{mm}:{ss}+09:00",
                "title": title,
                "artist": artist,
                "method": "ランキングバトルONLINE",
                "score": float(score.replace("点", "")),
                "source": "DAM★とも",
                "details": {
                    "順位": rank,
                    "表示なし": "参加人数・項目別評価（リスト表示のみ。印刷画面の詳細はサイトのサーバメンテナンス表示で取得不可）",
                },
            })
        elif section == "million":
            if len(parts) != 15:
                errors.append({"million_line": line[:120], "parts": len(parts)})
                continue
            (num, dt, title, artist, total, pitch_s, combo_s, max_combo,
             great, good, bad, shakuri, kobushi, fall, vib) = parts
            dm = re.match(r"(\d{4})/(\d{2})/(\d{2}) (\d{2}):(\d{2})", dt)
            y, mo, d, hh, mm = dm.groups()

            def numv(s):
                return int(s.replace("点", "").replace("回", "").replace(",", ""))
            million.append({
                "sungAt": f"{y}-{mo}-{d}T{hh}:{mm}:00+09:00",
                "title": title,
                "artist": artist,
                "method": "精密採点DXミリオン",
                "score": None,
                "source": "DAM★とも",
                "details": {
                    "総合スコア": numv(total),
                    "音程スコア": numv(pitch_s),
                    "コンボ/テクニックスコア": numv(combo_s),
                    "最大コンボ": numv(max_combo),
                    "GREAT回数": numv(great),
                    "GOOD回数": numv(good),
                    "BAD回数": numv(bad),
                    "しゃくり": numv(shakuri),
                    "こぶし": numv(kobushi),
                    "フォール": numv(fall),
                    "ビブラート回数": numv(vib),
                    "注記": "採点日時は分までの表示（秒の表示なし）。総合スコアは100点満点の採点とは別体系のためscoreには入れていない",
                },
            })
    return ranking, million, errors


def parse_saved_lists():
    """DX保存リストとDX-G保存リストの詳細を読む。"""
    dx_saved = []
    dxg_saved = []
    errors = []
    section = None
    for _, line in read_lines("savedlists"):
        if line.startswith("## 精密採点DX保存リスト"):
            section = "dx"
            continue
        if line.startswith("## DX-G保存リスト"):
            section = "dxg"
            continue
        if line.startswith("## "):
            section = None
            continue
        if section == "dx" and re.match(r"^#\d+｜", line):
            parts = line.split("｜")
            if len(parts) != 15:
                errors.append({"dx_saved_line": line[:120], "parts": len(parts)})
                continue
            (num, dt, title, artist, score, pitch, stability, dynamics,
             kobushi, shakuri, fall, lt, vb, vib_type, vib_sec) = parts
            dm = re.match(r"(\d{4})/(\d{2})/(\d{2}) (\d{2}):(\d{2}):(\d{2})", dt)
            y, mo, d, hh, mm, ss = dm.groups()
            dx_saved.append({
                "sungAt": f"{y}-{mo}-{d}T{hh}:{mm}:{ss}+09:00",
                "title": title,
                "artist": artist,
                "method": "精密採点DX",
                "score": float(score),
                "source": "DAM★とも",
                "details": {
                    "音程": int(pitch),
                    "安定性": int(stability),
                    "抑揚": int(dynamics),
                    "こぶし": int(kobushi),
                    "しゃくり": int(shakuri),
                    "フォール": int(fall),
                    "ロングトーンのうまさ": int(lt),
                    "ビブラートのうまさ": int(vb),
                    "ビブラートタイプ": vib_type,
                    "ビブラート合計秒数": float(vib_sec.replace("秒", "")),
                    "保存リスト": "精密採点DX保存リスト",
                },
            })
        if section == "dxg" and re.match(r"^S\d+｜", line):
            parts = line.split("｜")
            if len(parts) not in (20, 22):
                errors.append({"dxg_saved_line": line[:120], "parts": len(parts)})
                continue
            parts, gauges = parts[:20], parts[20:]
            (num, dt, title, artist, score, key, bonus, avg, pitch, expr,
             dynamics, shakuri, kobushi, fall, lt, vb, vib_sec, vib_count,
             vib_type, analysis) = parts
            dm = re.match(r"(\d{4})/(\d{2})/(\d{2}) (\d{2}):(\d{2})", dt)
            y, mo, d, hh, mm = dm.groups()
            dxg_saved.append({
                "sungAt": f"{y}-{mo}-{d}T{hh}:{mm}:00+09:00",
                "title": title,
                "artist": artist,
                "method": "精密採点DX-G",
                "score": float(score),
                "source": "DAM★とも",
                "details": {
                    "キー": int(key),
                    "ボーナス": bonus,
                    "全国平均": float(avg),
                    "音程正確率": int(pitch),
                    "表現力": int(expr),
                    "抑揚": int(dynamics),
                    "しゃくり": int(shakuri),
                    "こぶし": int(kobushi),
                    "フォール": int(fall),
                    "ロングトーン上手さ": float(lt),
                    "ビブラート上手さ": float(vb),
                    "ビブラート合計秒数": float(vib_sec.replace("秒", "")),
                    "ビブラート回数": int(vib_count.replace("回", "")),
                    "ビブラートタイプ": vib_type,
                    "分析レポート": analysis,
                    "声域": "鍵盤の色分け表示のみ（音名ラベルなし）",
                    "保存リスト": "精密採点DX-G保存リスト",
                    "注記": "採点日時は分までの表示（秒の表示なし）",
                },
            })
            add_gauges(dxg_saved[-1]["details"], gauges)
    return dx_saved, dxg_saved, errors


def load_saved_links():
    """保存リストの手動対応付け（任意）。個人の歌唱記録なのでコードには書かない。"""
    path = RAW_DIR / "dam_saved_links.json"
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def merge_saved_lists(ai_records, dxg_records, dx_records):
    """保存リストをりれき記録へ統合し、りれきにない分は新規記録として返す。"""
    extra = []
    matched = {"dx": 0, "dxg": 0, "ai": 0}
    dx_saved, dxg_saved, errors = parse_saved_lists()

    dx_by_key = {(r["sungAt"], r["title"]): r for r in dx_records}
    for s in dx_saved:
        hit = dx_by_key.get((s["sungAt"], s["title"]))
        if hit:
            hit["details"]["保存リスト"] = "精密採点DX保存リスト"
            matched["dx"] += 1
        else:
            s["details"]["出典"] = "保存リスト（今回取得したりれきにない記録）"
            extra.append(s)

    dxg_by_key = {(r["sungAt"][:16], r["title"]): r for r in dxg_records}
    for s in dxg_saved:
        hit = dxg_by_key.get((s["sungAt"][:16], s["title"]))
        if hit:
            hit["details"]["保存リスト"] = "精密採点DX-G保存リスト"
            matched["dxg"] += 1
        else:
            s["details"]["出典"] = "保存リスト（今回取得したりれきにない記録）"
            extra.append(s)
    links = load_saved_links()
    for link in links.get("dxg", []):
        hit = dxg_by_key.get((link["sungAt"][:16], link["title"]))
        if hit:
            hit["details"]["保存リスト"] = "精密採点DX-G保存リスト"
            matched["dxg"] += 1

    for link in links.get("ai", []):
        for r in ai_records:
            if (r["title"] == link["title"] and r["score"] == link["score"]
                    and r["sungAt"].startswith(link["sungAt"][:10])):
                r["details"]["保存リスト"] = "精密採点Ai保存リスト"
                matched["ai"] += 1
                break

    return extra, matched, errors


def key_value(s):
    s = s.strip()
    if s == "0":
        return 0
    if s.startswith("♯"):
        return int(s[1:])
    if s.startswith("♭"):
        return -int(s[1:])
    return None


def parse_lists_and_history():
    """MYリスト / みんなのりれき（partial）、MYりれき、カロリーりれきを読む。"""
    text = "\n".join(line for _, line in read_lines("partial"))

    def section(title):
        m = re.search(rf"^## {re.escape(title)}(?!\d).*?\n\n(.*?)(?=\n## |\Z)", text, re.S | re.M)
        return m.group(1).strip() if m else ""

    def split_items(s):
        """「、」区切りを分ける。曲名やアーティスト名の「、」では切らず、キーか回数の直後だけで切る。"""
        return re.sub(r"(\s(?:♯\d+|♭\d+|0)|/\d+回)、", r"\1\n", s).split("\n")

    def split_entries(s):
        s = re.sub(r"（[^）]*）\s*$", "", s.strip().rstrip("。"))
        out = []
        for e in split_items(s):
            e = e.strip()
            if not e:
                continue
            m = re.match(r"(.+?)/(.+?)\s+(♯\d+|♭\d+|0)$", e)
            if m:
                out.append({"title": m.group(1), "artist": m.group(2), "key": key_value(m.group(3))})
            else:
                out.append({"title": e, "artist": "", "key": None})
        return out

    mylist = []
    mylist_errors = []
    for num, heading in re.findall(r"^## MYリスト(\d+)(.*)$", text, re.M):
        body = re.split(r"MYリスト\d+", section(f"MYリスト{num}"))[0]
        entries = split_entries(body)
        stated = re.search(r"全(\d+)曲", heading)
        if stated and int(stated.group(1)) != len(entries):
            mylist_errors.append(f"MYリスト{num}: 見出し{stated.group(1)}曲、変換{len(entries)}曲")
        mylist += [{**e, "kind": f"MYリスト{num}"} for e in entries]

    my_history = []
    for _, line in read_lines("myhistory"):
        m = re.match(r"^(\d+)｜(.+)｜(.+)｜(.+)$", line)
        if m:
            my_history.append({
                "title": m.group(2), "artist": m.group(3),
                "key": key_value(m.group(4)),
            })
    if not my_history:
        my_history = split_entries(section("MYりれき"))

    minna = []
    for line in section("みんなのりれき").splitlines():
        m = re.match(r"^- (\d{4})/(\d{2})/(\d{2})(?:\((\d)\))? \d+曲: (.+)$", line.strip())
        if not m:
            continue
        date = f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
        session = m.group(4) or ""
        body = re.sub(r"（[^）]*）\s*$", "", m.group(5).strip().rstrip("。"))
        for e in split_items(body):
            em = re.match(r"(.+?)/(.+?)/(.+?)/(\d+)回$", e.strip())
            if em:
                minna.append({
                    "date": date, "session": session,
                    "title": em.group(1), "artist": em.group(2),
                    "content": em.group(3), "count": int(em.group(4)),
                })

    calorie = parse_calorie_file()

    return mylist, mylist_errors, my_history, minna, calorie


def parse_calorie_file():
    """カロリーりれきを読む。"""
    days = []
    date = None
    total = None
    for _, line in read_lines("calorie"):
        m = re.match(r"^■(\d{4})/(\d{2})/(\d{2})｜合計([\d.]+)Kcal｜(\d+)曲$", line)
        if m:
            date = f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
            total = float(m.group(4))
            days.append({"date": date, "total": total, "entries": []})
            continue
        if date and re.match(r"^\d+ ", line):
            for e in line.split("／"):
                em = re.match(r"\d+ (.+?)/(.+?) ([\d.]+)Kcal$", e.strip())
                if em:
                    days[-1]["entries"].append({
                        "date": date, "title": em.group(1),
                        "artist": em.group(2), "kcal": float(em.group(3)),
                    })
    return days


def build_unscored_and_attachments(scored, my_history, minna, calorie_days):
    """カロリーりれき（全歌唱記録）を軸に採点なし歌唱を作り、Kcalとキーを対応付ける。"""
    scored_by_date_title = {}
    for r in scored:
        scored_by_date_title.setdefault((r["sungAt"][:10], r["title"]), []).append(r)
    for v in scored_by_date_title.values():
        v.sort(key=lambda r: r["sungAt"], reverse=True)

    unscored = []
    cal_attached = 0
    cal_total_entries = 0
    cal_day_checks = []
    covered = Counter()  # (date,title) -> 記録済み歌唱数（採点あり＋カロリー由来の採点なし）

    for day in calorie_days:
        entries = day["entries"]
        cal_total_entries += len(entries)
        s = round(sum(e["kcal"] for e in entries), 1)
        cal_day_checks.append({
            "date": day["date"], "stated_total": day["total"],
            "sum": s, "count": len(entries),
            "match": abs(s - day["total"]) < 0.05,
        })
        used = Counter()
        for e in entries:
            key = (e["date"], e["title"])
            cands = scored_by_date_title.get(key, [])
            idx = used[key]
            if idx < len(cands):
                cands[idx]["details"]["カロリーKcal"] = e["kcal"]
                used[key] += 1
                cal_attached += 1
            else:
                unscored.append({
                    "sungAt": e["date"],
                    "title": e["title"],
                    "artist": e["artist"],
                    "method": "通常曲",
                    "source": "DAM★とも",
                    "details": {
                        "カロリーKcal": e["kcal"],
                        "出典": "カロリーりれき（採点なし歌唱）",
                    },
                })
            covered[key] += 1

    # みんなのりれき: ほかの記録に同日同曲がないDAM★とも録音だけを追加する。
    minna_added = 0
    for mn in minna:
        key = (mn["date"], mn["title"])
        if mn["content"] != "DAM★とも録音" or covered[key] or key in scored_by_date_title:
            continue
        details = {
            "みんなのりれき": f"{mn['date']} セッション({mn['session']})" if mn["session"] else mn["date"],
        }
        unscored.append({
            "sungAt": mn["date"],
            "title": mn["title"],
            "artist": mn["artist"],
            "method": "DAM★とも録音",
            "source": "DAM★とも",
            "details": details,
        })
        minna_added += 1

    # MYりれきのキー対応付け: 正規化タイトルで候補を集め、新しい歌唱から順に対応
    def norm_title(t):
        t = re.sub(r"[（(][^）)]*[）)]", "", t)
        return re.sub(r"\s+", "", t)

    all_records = scored + unscored
    by_norm = {}
    for r in all_records:
        by_norm.setdefault(norm_title(r["title"]), []).append(r)
    for v in by_norm.values():
        v.sort(key=lambda r: r["sungAt"], reverse=True)

    # 古い歌唱に付けないよう、新しい方から数えて異なる曲がN曲そろう日付までに限る。
    # 同じ曲の繰り返しがあるため、歌唱の件数では数えない（範囲が狭くなり対応付けが漏れる）。
    oldest = ""
    seen_titles = set()
    for r in sorted(all_records, key=lambda r: r["sungAt"], reverse=True):
        seen_titles.add(norm_title(r["title"]))
        oldest = r["sungAt"][:10]
        if len(seen_titles) >= len(my_history):
            break

    key_attached = 0
    key_mismatches = []
    key_unmatched = []
    used_ids = set()
    for mh in my_history:
        cands = [r for r in by_norm.get(norm_title(mh["title"]), [])
                 if id(r) not in used_ids and r["sungAt"][:10] >= oldest]
        if not cands:
            key_unmatched.append(mh["title"])
            continue
        # キーが既知の候補（DX-G）はキー一致を優先
        rec = None
        for c in cands:
            existing = c["details"].get("キー変更", c["details"].get("キー"))
            if existing is not None and mh["key"] is not None and existing == mh["key"]:
                rec = c
                break
        if rec is None:
            rec = cands[0]
        used_ids.add(id(rec))
        if mh["key"] is None:
            continue
        existing = rec["details"].get("キー変更", rec["details"].get("キー"))
        if existing is None:
            rec["details"]["キー変更"] = mh["key"]
            rec["details"]["キー変更の出典"] = "MYりれきのキー表示値"
            key_attached += 1
        elif existing != mh["key"]:
            key_mismatches.append({
                "title": mh["title"], "sungAt": rec["sungAt"],
                "existing": existing, "my_history": mh["key"],
            })

    stats = {
        "calorie_days": len(calorie_days),
        "calorie_entries": cal_total_entries,
        "calorie_attached": cal_attached,
        "calorie_day_checks": cal_day_checks,
        "minna_added": minna_added,
        "key_attached": key_attached,
        "key_mismatches": key_mismatches,
        "key_unmatched": key_unmatched,
    }
    return unscored, stats


def unique_scored(*groups):
    """方式をまたいで同じ歌唱（歌唱日時＋曲名）が重なる場合は、最初の1件だけを使う。"""
    seen = {}
    for records in groups:
        for r in records:
            seen.setdefault((r["sungAt"], r["title"]), r)
    return list(seen.values())


def main():
    global RAW_DIR, OUT_DIR, DATE
    ap = argparse.ArgumentParser(description="DAM★とも生データの変換")
    ap.add_argument("raw_dir", nargs="?", type=Path, default=RAW_DIR)
    ap.add_argument("output_dir", nargs="?", type=Path, default=OUT_DIR)
    ap.add_argument("--date")
    ap.add_argument("--since", default="")
    args = ap.parse_args()
    RAW_DIR, OUT_DIR = args.raw_dir.expanduser(), args.output_dir.expanduser()
    DATE = args.date or latest_date()
    if not DATE or not any(FILE_RE.match(p.name) for p in RAW_DIR.glob(f"{DATE}_dam_*.md")):
        sys.exit(f"生データが見つかりません: {RAW_DIR}/{DATE or 'YYYY-MM-DD'}_dam_<種類>.md")
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    ai_records, codes, errors = parse_ai()
    dxg_records, g_codes, g_errors = parse_dxg()
    report = {
        "date": DATE,
        "ai_count": len(ai_records),
        "ai_errors": errors,
        "analysis_codes": sorted(codes.keys()),
        "dxg_count": len(dxg_records),
        "dxg_errors": g_errors,
        "g_codes": sorted(g_codes.keys()),
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    ai_records.sort(key=lambda r: r["_num"])
    for r in ai_records:
        r.pop("_num", None)
    dxg_records.sort(key=lambda r: r["_num"])
    for r in dxg_records:
        r.pop("_num", None)

    dx_records, dx_errors = parse_dx()
    dx_records.sort(key=lambda r: r["_num"])
    for r in dx_records:
        r.pop("_num", None)
    report.update({"dx_count": len(dx_records), "dx_errors": dx_errors})

    ii_records, ii_errors = parse_ii()
    report.update({"ii_count": len(ii_records), "ii_errors": ii_errors})

    ranking_records, million_records, rm_errors = parse_ranking_million()
    report.update({
        "ranking_count": len(ranking_records),
        "million_count": len(million_records),
        "rm_errors": rm_errors,
    })

    saved_extra, saved_matched, saved_errors = merge_saved_lists(ai_records, dxg_records, dx_records)
    report.update({
        "saved_extra_count": len(saved_extra),
        "saved_matched": saved_matched,
        "saved_errors": saved_errors,
    })

    mylist, mylist_errors, my_history, minna, calorie_days = parse_lists_and_history()
    calorie_days = [d for d in calorie_days if d["date"] >= args.since]
    minna = [m for m in minna if m["date"] >= args.since]
    scored = unique_scored(ai_records, dxg_records, dx_records, ii_records,
                           ranking_records, million_records, saved_extra)
    unscored, attach_stats = build_unscored_and_attachments(
        scored, my_history, minna, calorie_days
    )
    # スペースは「歌唱日時＋曲名」が同じ記録を1件に統合する。日付しかない採点なし歌唱で起こりうる。
    report["same_key_records"] = [
        f"{k[0]} {k[1]} x{n}" for k, n in
        Counter((r["sungAt"], r["title"]) for r in unscored).items() if n > 1]
    report.update({
        "mylist_count": len(mylist),
        "mylist_errors": mylist_errors,
        "my_history_count": len(my_history),
        "minna_count": len(minna),
        "unscored_count": len(unscored),
        "ai_with_key": sum(1 for r in ai_records if "キー変更" in r["details"]),
        **attach_stats,
    })
    print(json.dumps({k: report[k] for k in
                      ["mylist_count", "my_history_count", "minna_count", "unscored_count",
                       "calorie_days", "calorie_entries", "calorie_attached",
                       "minna_added", "key_attached", "ai_with_key"]},
                     ensure_ascii=False, indent=2))
    print("key_mismatches:", json.dumps(attach_stats["key_mismatches"], ensure_ascii=False))
    print("key_unmatched:", json.dumps(attach_stats["key_unmatched"], ensure_ascii=False))
    print("calorie_day_checks:", json.dumps(attach_stats["calorie_day_checks"], ensure_ascii=False))

    # カロリー・キーの付記は全方式に入るため、付記のあとにまとめて書き出す
    for name, records in (("ai", ai_records), ("dxg", dxg_records), ("dx", dx_records),
                          ("ii", ii_records), ("ranking", ranking_records),
                          ("million", million_records), ("saved_extra", saved_extra)):
        (OUT_DIR / f"dam_{name}_records.json").write_text(
            json.dumps({"records": records}, ensure_ascii=False, indent=1), encoding="utf-8"
        )
    (OUT_DIR / "dam_unscored_records.json").write_text(
        json.dumps({"records": unscored}, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    registered = [{
        "kind": e["kind"],
        "name": e["title"],
        "artist": e["artist"],
        "source": "DAM★とも",
        "キー表示値": e["key"],
    } for e in mylist]
    (OUT_DIR / "dam_registered_items.json").write_text(
        json.dumps({"items": registered}, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    (OUT_DIR / "dam_parse_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    bad_days = [c["date"] for c in attach_stats["calorie_day_checks"] if not c["match"]]
    if bad_days:
        print("カロリーの日別合計が合わない日:", bad_days, file=sys.stderr)
    if bad_days or any(v for k, v in report.items() if k.endswith("_errors")):
        sys.exit("ERRORS PRESENT")


if __name__ == "__main__":
    main()
