"""変換スクリプトのテスト。架空の見本（../samples）を使う。実行: python3 test_parse.py"""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SAMPLES = HERE.parent / "samples"
SCORED = ("1|2026-01-02T20:00|{}|歌手|M|{}|36.0(90) 18.0(90) 9.0(90) 13.5(90) 13.5(90) -"
          "|1/2/3|速い/深い/A|±0|90.000|")


class ParseTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name)

    def run_script(self, name, *args):
        return subprocess.run([sys.executable, str(HERE / name), *map(str, args)],
                              capture_output=True, text=True)

    def load(self, name):
        return json.loads((self.out / name).read_text(encoding="utf-8"))

    def raw(self, *lines):
        path = self.out / "in.md"
        path.write_text("\n".join(lines), encoding="utf-8")
        result = self.run_script("parse_raw.py", path, self.out)
        return result, self.load("import_records.json")["records"], self.load("parse_report.json")


class RawTest(ParseTest):
    def test_sample(self):
        r = self.run_script("parse_raw.py", SAMPLES / "2026-01-03_fetch.md", self.out)
        self.assertEqual(r.returncode, 0, r.stderr)
        got = {(e["title"], e["artist"], e.get("score"))
               for e in self.load("import_records.json")["records"]}
        self.assertEqual(got, {
            ("青い坂道", "見本太郎", 90.0), ("春の歌（Remix）", "見本合唱団", None),
            ("夜の電車", "見本花子（ミホン）", 88.5), ("冬の星", "見本太郎", None)})
        self.assertEqual(self.load("import_account_stats.json")["stats"]["ベストスコア曲"], "青い坂道")

    def test_extra_scored_is_kept_and_matched_by_title(self):
        r, events, report = self.raw(
            SCORED.format("曲A", "90.000"), SCORED.format("曲B", "90.000"),
            "## 5. マイりれき", "2026/01/02（1件）：曲B（歌手、本人映像、±0）")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(sorted(e["title"] for e in events), ["曲A", "曲B"])
        self.assertEqual([e["title"] for e in events if "映像種別" in e["details"]], ["曲B"])
        self.assertTrue(report["match_notes"])

    def test_errors_fail(self):
        r, _, _ = self.raw(SCORED.format("曲A", "95.000"))  # 合計が合わない
        self.assertEqual(r.returncode, 1)
        r, events, _ = self.raw("空のデータ")
        self.assertEqual((r.returncode, events), (1, []))

    def test_same_key_is_reported(self):
        _, _, report = self.raw(
            "## 5. マイりれき",
            "2026/01/02（2件、すべて採点なし）：曲A（歌手、映像、±0）；曲A（歌手、映像、±0）")
        self.assertEqual(report["same_key_records"], ["2026-01-02 曲A x2"])


class DamTest(ParseTest):
    def records(self, kind):
        return self.load(f"dam_{kind}_records.json")["records"]

    def test_sample(self):
        r = self.run_script("parse_dam.py", SAMPLES, self.out, "--since", "2026-01-01")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.records("ai")[0]["details"]["安定性"], "8/10（目視読み取り）")
        self.assertEqual(self.records("ai")[0]["details"]["キー変更"], -2)
        with_gauge, without = self.records("dxg")
        self.assertEqual(with_gauge["details"]["安定性"], "6/10（目視読み取り）")
        self.assertNotIn("安定性", without["details"])
        for kind in ("ai", "dxg", "dx", "ii"):
            for rec in self.records(kind):
                self.assertIn("カロリーKcal", rec["details"], rec["title"])
        self.assertEqual({(e["title"], e["method"]) for e in self.records("unscored")},
                         {("雨の街", "通常曲"), ("録音の歌", "DAM★とも録音")})
        self.assertEqual([e["title"] for e in self.records("saved_extra")], ["古い歌"])
        self.assertEqual([e["kind"] for e in self.load("dam_registered_items.json")["items"]],
                         ["MYリスト1", "MYリスト1", "MYリスト2"])

    def test_key_is_attached_when_songs_repeat(self):
        rows = [(day, i) for day, n in ((28, 5), (20, 5), (10, 10)) for i in range(n)]
        (self.out / "2026-01-03_dam_dx.md").write_text("\n".join(
            f"#{no}｜2025/11/{day} 20:{i:02d}:00｜曲{i}｜歌手｜80.000｜70｜60｜60｜1｜5｜0｜50｜40｜A-1｜2.0秒"
            for no, (day, i) in enumerate(rows, 1)), encoding="utf-8")
        (self.out / "2026-01-03_dam_myhistory.md").write_text(
            "\n".join(f"{i + 1}｜曲{i}｜歌手｜♯1" for i in range(10)), encoding="utf-8")
        r = self.run_script("parse_dam.py", self.out, self.out)
        self.assertEqual(r.returncode, 0, r.stderr)
        report = self.load("dam_parse_report.json")
        self.assertEqual((report["key_attached"], report["key_unmatched"]), (10, []))

    def test_comma_in_names_does_not_split_entries(self):
        path = self.out / "2026-01-03_dam_partial.md"
        body = ("## MYリスト1 全{}曲\n\n曲A/歌手一、歌手二 ♯1、曲、B/歌手三 0\n\n"
                "## みんなのりれき 全1セッション\n\n"
                "- 2026/01/02 2曲: 曲C/歌手一、歌手二/DAM★とも録音/1回、曲D/歌手三/DAM★とも録音/2回\n")
        path.write_text(body.format(2), encoding="utf-8")
        r = self.run_script("parse_dam.py", self.out, self.out)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual([(e["name"], e["artist"], e["キー表示値"])
                          for e in self.load("dam_registered_items.json")["items"]],
                         [("曲A", "歌手一、歌手二", 1), ("曲、B", "歌手三", 0)])
        self.assertEqual([(e["title"], e["artist"]) for e in self.records("unscored")],
                         [("曲C", "歌手一、歌手二"), ("曲D", "歌手三")])
        path.write_text(body.format(3), encoding="utf-8")  # 見出しの曲数と合わない
        self.assertEqual(self.run_script("parse_dam.py", self.out, self.out).returncode, 1)
        self.assertTrue(self.load("dam_parse_report.json")["mylist_errors"])

    def test_bad_row_and_missing_files(self):
        (self.out / "2026-01-03_dam_dx.md").write_text("#1｜列が足りない", encoding="utf-8")
        self.assertEqual(self.run_script("parse_dam.py", self.out, self.out).returncode, 1)
        r = self.run_script("parse_dam.py", self.out, self.out, "--date", "2020-01-01")
        self.assertEqual(r.returncode, 1)
        self.assertIn("生データが見つかりません", r.stderr)


if __name__ == "__main__":
    unittest.main()
