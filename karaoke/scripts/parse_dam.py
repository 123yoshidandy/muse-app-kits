"""DAM★とも生データ（raw/2026-12-08_dam_*.md）をスペース取り込み形式へ変換する。

対象（順次追加）:
  - 精密採点Ai 171件（dam_ai_001-050 / 051-120 / 121-171）
  - 精密採点DX-G 200件、DX 200件、II 50件、ランキングバトル14件、ミリオン2件
  - みんなのりれき（採点なし歌唱）、MYりれき（キー対応付け）、カロリーりれき
  - MYリスト1 30曲（登録リスト）

出力:
  - dam_import_records.json（importrecords 用）
  - dam_registered_items.json（importregistereditems 用）
  - dam_parse_report.json（件数・照合結果）

方針:
  - 数値は表示値のみ。算出値は使わない。
  - ランキングバトルは同一歌唱のDX記録へ順位を付随情報として付け、歌唱としては二重計上しない。
  - みんなのりれきの精密採点Ai分はAi記録と同日同曲なら取り込まない（重複回避）。通常曲分は採点なし歌唱として取り込む。
  - ミリオンの総合点は100万点台のため score には入れず details に記録する。
"""

import json
import re
from pathlib import Path

RAW_DIR = Path(__file__).parent / "raw"
OUT_DIR = Path(__file__).parent

AI_FILES = [
    "2026-12-08_dam_ai_001-050.md",
    "2026-12-08_dam_ai_051-120.md",
    "2026-12-08_dam_ai_121-171.md",
]

ANALYSIS_CODE_RE = re.compile(r"^- (A\d+)「(.+)」$")

# 例: #1 2026/11/28 22:16 reboot～あきらめない詩～(生音)/flumpool 88.258 2.091 89.490 81% 73 68 21 6 0 76 LT3.5 VB0 1秒4回 ボックス形(A-1) 安定性7/10 リズム中央 レ〜ソ A1
AI_LINE_RE = re.compile(
    r"^#(\d+) (\d{4})/(\d{2})/(\d{2}) (\d{2}):(\d{2}) (.+?) "
    r"(\d+\.\d{3}) (\d+\.\d{3}) (全国平均0\.000（表示どおり）|\d+\.\d{3}) "
    r"(\d+)% (\d+) (\d+) (\d+) (\d+) (\d+) (\d+) "
    r"LT([\d.]+) VB([\d.]+) (\d+)秒(\d+)回 (\S+) 安定性7/10 リズム中央 (\S+) (A\d+)$"
)


def parse_ai():
    codes = {}
    records = []
    errors = []
    for fname in AI_FILES:
        text = (RAW_DIR / fname).read_text(encoding="utf-8")
        for line in text.splitlines():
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
             lt, vb, vib_sec, vib_count, vib_type, voice_range, code) = m.groups()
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
                "安定性": "7/10（目視読み取り）",
                "リズム": "中央（目視読み取り）",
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


DXG_FILES = [
    "2026-12-08_dam_dxg_001-100.md",
    "2026-12-08_dam_dxg_101-200.md",
]

G_CODE_RE = re.compile(r"^(G\d+) (.+)$")


def parse_dxg():
    codes = {}
    records = []
    errors = []
    for fname in DXG_FILES:
        path = RAW_DIR / fname
        if not path.exists():
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            m = G_CODE_RE.match(line)
            if m and "｜" not in line:
                codes[m.group(1)] = m.group(2)
                continue
            if not re.match(r"^#\d+｜", line):
                continue
            parts = line.split("｜")
            if len(parts) != 20:
                errors.append({"file": fname, "line": line[:120], "parts": len(parts)})
                continue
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
                "安定性": "7/10（目視読み取り）",
                "リズム": "中央（目視読み取り）",
                "声域": "鍵盤の色分け表示のみ（音名ラベルなし）",
                "分析レポート": codes.get(code, code),
                "グラフ表示のみ": "レーダーチャート・音程グラフ・表現力グラフ",
                "表示なし": "全国順位・参加人数・自己ベスト・機種名",
            }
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


DX_FILES = [
    "2026-12-08_dam_dx_001-100.md",
    "2026-12-08_dam_dx_101-200.md",
]


def parse_dx():
    records = []
    errors = []
    for fname in DX_FILES:
        path = RAW_DIR / fname
        if not path.exists():
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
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
    path = RAW_DIR / "2026-12-08_dam_ii_001-050.md"
    records = []
    errors = []
    if not path.exists():
        return records, errors
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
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
    path = RAW_DIR / "2026-12-08_dam_ranking_million.md"
    ranking = []
    million = []
    errors = []
    if not path.exists():
        return ranking, million, errors
    section = None
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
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
    """DX保存リスト22件とDX-G保存リスト詳細2件を読む。"""
    path = RAW_DIR / "2026-12-08_dam_savedlists.md"
    dx_saved = []
    dxg_saved = []
    errors = []
    if not path.exists():
        return dx_saved, dxg_saved, errors
    section = None
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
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
            if len(parts) != 20:
                errors.append({"dxg_saved_line": line[:120], "parts": len(parts)})
                continue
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
                    "安定性": "7/10（目視読み取り）",
                    "リズム": "中央（目視読み取り）",
                    "声域": "鍵盤の色分け表示のみ（音名ラベルなし）",
                    "保存リスト": "精密採点DX-G保存リスト",
                    "注記": "採点日時は分までの表示（秒の表示なし）",
                },
            })
    return dx_saved, dxg_saved, errors


AI_SAVED = [
    ("2026-11-28T21:16", "花になれ", 90.476),
    ("2022-05-05T19:01", "愛のかたまり", 90.604),
    ("2022-05-02T18:18", "愛のかたまり", 91.025),
    ("2021-05-04T18:22", "reboot～あきらめない詩～(生音)", 90.775),
]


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
            s["details"]["出典"] = "保存リスト（りれきは最新200件上限のため表示されない古い記録）"
            extra.append(s)

    dxg_by_key = {(r["sungAt"][:16], r["title"]): r for r in dxg_records}
    for s in dxg_saved:
        hit = dxg_by_key.get((s["sungAt"][:16], s["title"]))
        if hit:
            hit["details"]["保存リスト"] = "精密採点DX-G保存リスト"
            matched["dxg"] += 1
        else:
            s["details"]["出典"] = "保存リスト（りれきは最新200件上限のため表示されない古い記録）"
            extra.append(s)
    # DX-G #10 エメラルドの丘 2026/11/22 20:28 は保存リスト3件目
    for r in dxg_records:
        if r["sungAt"].startswith("2026-11-22T20:28") and r["title"] == "エメラルドの丘":
            r["details"]["保存リスト"] = "精密採点DX-G保存リスト"
            matched["dxg"] += 1

    for dt, title, score in AI_SAVED:
        for r in ai_records:
            if r["title"] == title and r["score"] == score and r["sungAt"].startswith(dt[:10]):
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
    """MYリスト1 / MYりれき / みんなのりれき / カロリー(11/28分) を partial から読む。"""
    text = (RAW_DIR / "2026-12-08_dam_partial.md").read_text(encoding="utf-8")

    def section(title):
        m = re.search(rf"^## {re.escape(title)}.*?\n\n(.*?)(?=\n## |\Z)", text, re.S | re.M)
        return m.group(1).strip() if m else ""

    def split_entries(s):
        s = re.sub(r"（[^）]*）\s*$", "", s.strip().rstrip("。"))
        out = []
        for e in s.split("、"):
            e = e.strip()
            if not e:
                continue
            m = re.match(r"(.+?)/(.+?)\s+(♯\d+|♭\d+|0)$", e)
            if m:
                out.append({"title": m.group(1), "artist": m.group(2), "key": key_value(m.group(3))})
            else:
                out.append({"title": e, "artist": "", "key": None})
        return out

    mylist = split_entries(section("MYリスト1 全30曲").split("MYリスト2")[0])

    my_history = []
    mh_path = RAW_DIR / "2026-12-08_dam_myhistory.md"
    if mh_path.exists():
        for line in mh_path.read_text(encoding="utf-8").splitlines():
            m = re.match(r"^(\d+)｜(.+)｜(.+)｜(.+)$", line.strip())
            if m:
                my_history.append({
                    "title": m.group(2), "artist": m.group(3),
                    "key": key_value(m.group(4)),
                })
    if not my_history:
        my_history = split_entries(section("MYりれき 全50曲"))

    minna = []
    for line in section("みんなのりれき 全6セッション").splitlines():
        m = re.match(r"^- (\d{4})/(\d{2})/(\d{2})(?:\((\d)\))? \d+曲: (.+)$", line.strip())
        if not m:
            continue
        date = f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
        session = m.group(4) or ""
        body = re.sub(r"（[^）]*）\s*$", "", m.group(5).strip().rstrip("。"))
        for e in body.split("、"):
            em = re.match(r"(.+?)/(.+?)/(.+?)/(\d+)回$", e.strip())
            if em:
                minna.append({
                    "date": date, "session": session,
                    "title": em.group(1), "artist": em.group(2),
                    "content": em.group(3), "count": int(em.group(4)),
                })

    calorie = parse_calorie_file()

    return mylist, my_history, minna, calorie


def parse_calorie_file():
    """カロリーりれき11日分（2026-12-08_dam_calorie.md）を読む。"""
    path = RAW_DIR / "2026-12-08_dam_calorie.md"
    days = []
    if not path.exists():
        return days
    date = None
    total = None
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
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


def build_unscored_and_attachments(ai_records, dxg_records, my_history, minna, calorie_days):
    """カロリーりれき（全歌唱記録）を軸に採点なし歌唱を作り、Kcalとキーを対応付ける。"""
    from collections import Counter

    scored = ai_records + dxg_records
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

    # みんなのりれき: 第1セッション分はセッション日付の読み取り誤りが疑われるため、
    # DAM★とも録音4件（カロリーりれきにない歌唱）のみ追加する。通常曲分は
    # カロリーりれき（全歌唱記録）と採点記録でカバーされる。
    minna_added = 0
    for mn in minna:
        if mn["content"] != "DAM★とも録音":
            continue
        details = {
            "みんなのりれき": f"{mn['date']} セッション({mn['session']})" if mn["session"] else mn["date"],
            "録音一覧": "現在0曲（保存期限切れ等で残っていないものとみられるが理由表示なし）",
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

    key_attached = 0
    key_mismatches = []
    key_unmatched = []
    used_ids = set()
    for mh in my_history:
        cands = [r for r in by_norm.get(norm_title(mh["title"]), [])
                 if id(r) not in used_ids and r["sungAt"][:10] >= "2026-11-02"]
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


def main():
    ai_records, codes, errors = parse_ai()
    dxg_records, g_codes, g_errors = parse_dxg()
    report = {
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
    (OUT_DIR / "dam_ai_records.json").write_text(
        json.dumps({"records": ai_records}, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    (OUT_DIR / "dam_dxg_records.json").write_text(
        json.dumps({"records": dxg_records}, ensure_ascii=False, indent=1), encoding="utf-8"
    )

    dx_records, dx_errors = parse_dx()
    dx_records.sort(key=lambda r: r["_num"])
    for r in dx_records:
        r.pop("_num", None)
    report.update({"dx_count": len(dx_records), "dx_errors": dx_errors})
    (OUT_DIR / "dam_dx_records.json").write_text(
        json.dumps({"records": dx_records}, ensure_ascii=False, indent=1), encoding="utf-8"
    )

    ii_records, ii_errors = parse_ii()
    report.update({"ii_count": len(ii_records), "ii_errors": ii_errors})
    (OUT_DIR / "dam_ii_records.json").write_text(
        json.dumps({"records": ii_records}, ensure_ascii=False, indent=1), encoding="utf-8"
    )

    ranking_records, million_records, rm_errors = parse_ranking_million()
    report.update({
        "ranking_count": len(ranking_records),
        "million_count": len(million_records),
        "rm_errors": rm_errors,
    })
    (OUT_DIR / "dam_ranking_records.json").write_text(
        json.dumps({"records": ranking_records}, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    (OUT_DIR / "dam_million_records.json").write_text(
        json.dumps({"records": million_records}, ensure_ascii=False, indent=1), encoding="utf-8"
    )

    saved_extra, saved_matched, saved_errors = merge_saved_lists(ai_records, dxg_records, dx_records)
    report.update({
        "saved_extra_count": len(saved_extra),
        "saved_matched": saved_matched,
        "saved_errors": saved_errors,
    })
    (OUT_DIR / "dam_saved_extra_records.json").write_text(
        json.dumps({"records": saved_extra}, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    (OUT_DIR / "dam_dx_records.json").write_text(
        json.dumps({"records": dx_records}, ensure_ascii=False, indent=1), encoding="utf-8"
    )

    mylist, my_history, minna, calorie_days = parse_lists_and_history()
    unscored, attach_stats = build_unscored_and_attachments(
        ai_records, dxg_records, my_history, minna, calorie_days
    )
    report.update({
        "mylist_count": len(mylist),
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

    (OUT_DIR / "dam_ai_records.json").write_text(
        json.dumps({"records": ai_records}, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    (OUT_DIR / "dam_dxg_records.json").write_text(
        json.dumps({"records": dxg_records}, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    (OUT_DIR / "dam_unscored_records.json").write_text(
        json.dumps({"records": unscored}, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    registered = [{
        "kind": "MYリスト1",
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


if __name__ == "__main__":
    main()
