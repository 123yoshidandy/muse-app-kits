#!/usr/bin/env python3
"""Parse JOYSOUND raw fetch markdown into space import JSON.

Usage : python3 parse_raw.py <raw_fetch.md> [output_dir]
Input : JOYSOUND raw fetch markdown (same record format as the fetch output)
Output: import_records.json / import_account_stats.json / parse_report.json
        (written to output_dir, default: current directory)
Verification is built in: counts, score = sum(items)+AI bonus, per-date matching.
Exit code: 1 if parse_report.json has errors (check before importing), else 0.
Input format: see ../samples/README.md
"""
import json, re, sys
from pathlib import Path
from collections import Counter, defaultdict

if len(sys.argv) < 2:
    sys.exit("usage: python3 parse_raw.py <raw_fetch.md> [output_dir]")
RAW = Path(sys.argv[1]).expanduser()
OUTDIR = Path(sys.argv[2]).expanduser() if len(sys.argv) > 2 else Path.cwd()
OUTDIR.mkdir(parents=True, exist_ok=True)
text = RAW.read_text(encoding="utf-8")
lines = text.splitlines()

# ---------- Section 2: scored records ----------
scored = []
score_re = re.compile(
    r"^(\d+)\|([^|]+)\|([^|]+)\|([^|]+)\|(AI|M)\|([\d.]+)\|([^|]+)\|([^|]+)\|([^|]+)\|([^|]+)\|([^|]+)\|(.*)$"
)
item_re = re.compile(r"^([\d.]+)\((\d+)\)$")
errors = []
for ln in lines:
    ln = ln.replace("|--|--/0|", "|--/--/0|")  # #116: ビブラートなし表記の区切りゆれ
    m = score_re.match(ln.strip())
    if not m:
        continue
    no, sung_at, title, artist, method, score, items, counts, vib, key, chart_sb, tail = m.groups()
    toks = items.split()
    if len(toks) != 6:
        errors.append(f"#{no}: item tokens={len(toks)}")
        continue
    names = ["音程", "安定感", "ロングトーン", "抑揚", "テクニック"]
    details = {}
    total = 0.0
    for name, tok in zip(names, toks[:5]):
        im = item_re.match(tok)
        if not im:
            errors.append(f"#{no}: bad item token {tok}")
            continue
        pts, pct = float(im.group(1)), int(im.group(2))
        details[name] = pct
        details[name + "点数"] = pts
        total += pts
    ai_bonus = None
    if toks[5] != "-":
        ai_bonus = float(toks[5])
        details["AIボーナス"] = ai_bonus
        total += ai_bonus
    score_f = float(score)
    if abs(total - score_f) > 0.01:
        errors.append(f"#{no}: sum {total:.3f} != score {score_f}")
    kobushi, shakuri, vib_count = counts.split("/")
    details["こぶし回数"] = int(kobushi)
    details["しゃくり回数"] = int(shakuri)
    details["ビブラート回数"] = int(vib_count)
    vib_speed, vib_depth, vib_type = vib.split("/")
    details["ビブラート速さ"] = vib_speed
    details["ビブラート深さ"] = vib_depth
    details["ビブラートタイプ"] = vib_type
    details["キー変更"] = 0 if key == "±0" else int(key)
    updated = chart_sb.endswith("更新")
    details["チャート自己ベスト"] = float(chart_sb.replace("更新", ""))
    details["自己ベスト更新"] = updated
    details["ベスト表示"] = tail.strip() == "*"
    if "音声りれきあり" in tail:
        details["音声りれき"] = True
        details["音程グラフ"] = True
    details["採点レコードNo"] = int(no)
    scored.append({
        "no": int(no), "sungAt": sung_at, "date": sung_at[:10],
        "title": title, "artist": artist,
        "method": "分析採点AI＋/AI" if method == "AI" else "分析採点マスター",
        "score": score_f, "details": details,
    })

# ---------- Section 5: マイりれき ----------
def split_entry(e):
    """「曲名（アーティスト、映像、キー）」を分ける。末尾の「）」と対になる「（」で区切る。"""
    close_i = e.rfind("）")
    depth = 0
    for i in range(close_i, -1, -1):
        if e[i] == "）":
            depth += 1
        elif e[i] == "（":
            depth -= 1
            if depth == 0:
                return e[:i], e[i + 1:close_i]
    return None


rireki = []  # {date, title, artist, video, key, unscored}
in_sec5 = False
date_re = re.compile(r"^(\d{4})/(\d{2})/(\d{2})（(\d+)件")
for ln in lines:
    if ln.startswith("## 5."):
        in_sec5 = True
        continue
    if in_sec5 and ln.startswith("## "):
        break
    if not in_sec5:
        continue
    dm = date_re.match(ln.strip())
    if not dm:
        continue
    date = f"{dm.group(1)}-{dm.group(2)}-{dm.group(3)}"
    declared = int(dm.group(4))
    body = ln.split("：", 1)[1] if "：" in ln else ""
    entries = [e.strip() for e in body.split("；") if e.strip()]
    if len(entries) != declared:
        errors.append(f"rireki {date}: declared {declared} parsed {len(entries)}")
    all_unscored = "すべて採点なし" in ln
    for e in entries:
        unscored = all_unscored or e.startswith("★")
        e2 = e.lstrip("★")
        split = split_entry(e2)
        if split is None:
            errors.append(f"rireki parse fail: {e[:40]}")
            continue
        title, inner = split
        parts = inner.split("、")
        if len(parts) < 3:
            errors.append(f"rireki inner fail: {e[:40]}")
            continue
        key_s = parts[-1].strip()
        video = parts[-2].strip()
        artist = "、".join(parts[:-2]).strip()
        key = 0 if key_s == "±0" else int(key_s)
        rireki.append({"date": date, "title": title, "artist": artist,
                       "video": video, "key": key, "unscored": unscored})

# ---------- Match rireki <-> scored by date (both newest-first) ----------
# 件数が同じ日は並び順で、違う日は曲名で対応付ける（並び順だと別の曲に点数が付くため）。
SCORED_SOURCE = "マイ採点＞結果りれき・マイりれき"


scored_by_date = defaultdict(list)
for r in scored:  # file order = newest first
    scored_by_date[r["date"]].append(r)
events = []
match_notes = []
ri_by_date = defaultdict(list)
for r in rireki:
    ri_by_date[r["date"]].append(r)
for date in sorted(set(list(scored_by_date) + list(ri_by_date)), reverse=True):
    s_list = scored_by_date.get(date, [])
    r_list = ri_by_date.get(date, [])
    s_scored_ri = [r for r in r_list if not r["unscored"]]
    if len(s_scored_ri) != len(s_list):
        match_notes.append(f"{date}: scored rireki {len(s_scored_ri)} vs scored records {len(s_list)}")
    by_order = len(s_scored_ri) == len(s_list)
    rest = list(s_list)
    for r in r_list:
        if r["unscored"]:
            events.append({
                "sungAt": date, "title": r["title"], "artist": r["artist"],
                "source": "マイりれき",
                "details": {"映像種別": r["video"], "キー変更": r["key"], "採点なし": True},
            })
        else:
            if by_order:
                s = rest[0]
            else:
                s = next((x for x in rest if x["title"] == r["title"]), None)
            if s is None:
                errors.append(f"{date}: rireki scored entry without scored record: {r['title']}")
                continue
            rest.remove(s)
            if s["title"] != r["title"]:
                match_notes.append(f"{date}: title mismatch scored={s['title']} rireki={r['title']} (No.{s['no']})")
            if s["details"]["キー変更"] != r["key"]:
                match_notes.append(f"{date}: key mismatch No.{s['no']} scored={s['details']['キー変更']} rireki={r['key']}")
            d = dict(s["details"])
            d["映像種別"] = r["video"]
            events.append({
                "sungAt": s["sungAt"], "title": r["title"], "artist": r["artist"],
                "method": s["method"], "score": s["score"],
                "source": SCORED_SOURCE, "details": d,
            })
    # マイりれきに対応がない採点も落とさず取り込む
    for s in rest:
        match_notes.append(f"{date}: scored record without rireki entry: {s['title']} (No.{s['no']})")
        events.append({
            "sungAt": s["sungAt"], "title": s["title"], "artist": s["artist"],
            "method": s["method"], "score": s["score"],
            "source": SCORED_SOURCE, "details": dict(s["details"]),
        })
if not events:
    errors.append("no events parsed")
# スペースは「歌唱日時＋曲名」が同じ記録を1件に統合する。日付しかない採点なし歌唱で起こりうる。
same_key = [f"{k[0]} {k[1]} x{n}" for k, n in
            Counter((e["sungAt"], e["title"]) for e in events).items() if n > 1]

# ---------- Checks ----------
report = {
    "scored_parsed": len(scored),
    "rireki_parsed": len(rireki),
    "events_built": len(events),
    "unscored_events": sum(1 for e in events if "score" not in e),
    "max_score": max((s["score"] for s in scored), default=None),
    "unique_scored_titles": len(set(s["title"] for s in scored)),
    "unique_event_titles": len(set(e["title"] for e in events)),
    "period": [min(e["sungAt"][:10] for e in events), max(e["sungAt"][:10] for e in events)] if events else None,
    "monthly_events": dict(sorted(Counter(e["sungAt"][:7] for e in events).items())),
    "monthly_scored": dict(sorted(Counter(s["date"][:7] for s in scored).items())),
    "top_songs": Counter(e["title"] for e in events).most_common(10),
    "top_artists": Counter(e["artist"] for e in events).most_common(10),
    "errors": errors,
    "match_notes": match_notes,
    "same_key_records": same_key,
}

# アカウント統計は、今回の生データから分かる項目だけを出す。
# 音声りれき・全国採点GP・うた年齢などは画面の表示値を確認し、取り込み前に追記する。
account_stats = {
    "採点レコード件数": len(scored),
    "マイりれき件数": len(rireki),
}
fetched = re.search(r"\d{4}-\d{2}-\d{2}", RAW.name)
if fetched:
    account_stats["取得日時"] = fetched.group(0)
if scored:
    best = max(scored, key=lambda s: s["score"])
    account_stats.update({
        "ベストスコア": best["score"],
        "ベストスコア曲": best["title"],
        "ベストスコア日": best["date"],
        "ベストスコア方式": best["method"],
    })
ranges = {}
for label, rows in (("採点履歴", scored), ("マイりれき", rireki)):
    if rows:
        dates = [r["date"] for r in rows]
        ranges[label] = f"{min(dates)}〜{max(dates)}（{len(rows)}件）"
if ranges:
    account_stats["取得範囲"] = ranges

(OUTDIR / "import_records.json").write_text(
    json.dumps({"records": events}, ensure_ascii=False, indent=1), encoding="utf-8")
(OUTDIR / "import_account_stats.json").write_text(
    json.dumps({"stats": account_stats}, ensure_ascii=False, indent=1), encoding="utf-8")
(OUTDIR / "parse_report.json").write_text(
    json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps(report, ensure_ascii=False, indent=1))
if errors:
    sys.exit("ERRORS PRESENT")
