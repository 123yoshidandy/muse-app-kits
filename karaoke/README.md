# カラオケ歌唱・採点履歴の集計システム

JOYSOUNDうたスキとDAM★ともの歌唱・採点履歴を、到達可能な範囲で全件取り込み、Museのスペースで集計・可視化する仕組みです。採点の有無にかかわらず全ての歌唱を取り込み、採点の付随情報（項目別スコア、こぶし・しゃくり・ビブラート、キー変更など）も無損失で保持します。

## なぜ週次取得なのか

両サービスとも履歴の保持上限があります（2026-12-08 公式確認）。

- JOYSOUND：分析採点の結果りれき最新200件（期間無期限）、マイりれき300曲、音声りれき最新1件・2ヶ月、全国採点GP 4ヶ月、前回のカラオケ3ヶ月
- DAM：精密採点DX-G・DX最新200件、精密採点II最新50件、MYりれき50曲

月100件以上歌う利用者では数ヶ月で古い記録が押し出されるため、週1回の取得で上限に当たる前に取り切ります。

## 構成

```
取得（ブラウザ、読み取り専用）
  JOYSOUNDうたスキ / DAM★とも
    ↓ 生データを日時付きファイルで保存（表示項目を落とさない）
変換（scripts/parse_raw.py, parse_dam.py）
    ↓ importrecords 等のアクションで投入
スペース「カラオケ歌唱・採点履歴」（フルスタック）
  概要 / ランキング（曲・アーティスト） / 履歴
    ↑ getdashboard で生データと件数照合
週次ジョブ（土曜03:00）: 取得→変換→投入→照合→報告
```

任意で、取得部分をGitHub Actionsに移してトークン消費を抑えるPoCも同梱しています（[gha-poc](gha-poc/)）。

## セットアップ手順（Muse向け）

1. 専用のサイドチャットと目標（または追跡項目）を作り、作業場所を決める
2. JOYSOUNDうたスキとDAM★とものログインをSecure Vaultに保存してもらう（パスワードはチャットで受け取らない）
3. [BLUEPRINT.md](BLUEPRINT.md) のスペース仕様どおりにフルスタックのスペースを作る。アクションの入出力仕様は [space-actions.md](space-actions.md)
4. 初回取得：BLUEPRINTの取得仕様で到達可能な全データを取得し、生データを保存してから変換・投入する。投入後は getdashboard の総件数・期間を生データと照合する
5. 週次ジョブを [cron-weekly-fetch.md](cron-weekly-fetch.md) の指示文で作る（パスとスペースのslugは自分の環境に合わせる）
6. 任意：[gha-poc](gha-poc/) の手順でGitHub Actions取得を試す

## ファイル

- [BLUEPRINT.md](BLUEPRINT.md)：全体設計、スペース仕様、取得仕様、正規化ルール、落とし穴
- [space-actions.md](space-actions.md)：スペースのアクション契約（入力スキーマ）
- [cron-weekly-fetch.md](cron-weekly-fetch.md)：週次取得ジョブの指示文
- [scripts/](scripts/)：生データ変換スクリプト（parse_raw.py：JOYSOUND用、parse_dam.py：DAM用）
- [samples/](samples/)：生データの書式の説明と架空の見本
- [gha-poc/](gha-poc/)：GitHub Actionsで取得するPoC一式

## 確認済み情報

- 取得方式・保持上限・スペース仕様：2026-12-11 時点で実運用中の構成
- サイト構造が変わった場合は、BLUEPRINTの「再確認の手順」で取得範囲と表示項目を再点検すること
