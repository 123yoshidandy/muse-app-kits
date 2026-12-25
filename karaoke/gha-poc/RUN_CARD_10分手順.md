# GHA PoC 10分手順

目的：JOYSOUNDとDAMの取得をGitHub Actionsでできるか確かめる。通れば、Museの週間無料枠を使わない週次取得へ移行できる。

## いつまでに試すか（残り枠の計算）

JOYSOUNDの結果りれきは最新200件まで（2026-12-08 確認）。前回の取得より後に歌った採点が200件を超えると、超えた分の採点詳細は取得できなくなる。

- 残り枠 = 200 − 前回の取得より後に採点した件数
- 残り枠 ÷ 1回のカラオケで採点する曲数 = あと何回歌えるか

残りが少ないときは、このPoCより先にMuseで取得する。

## 手順（プライベートリポジトリのみ）

1. プライベートリポジトリを作成する（例：`karaoke-fetch-poc`）。公開リポジトリでは実行しない。
2. このフォルダの `fetch_poc.py` をリポジトリ直下へ、`workflow/karaoke-fetch-poc.yml` を `.github/workflows/karaoke-fetch-poc.yml` へ置いてpushする。
3. Settings → Secrets and variables → Actions に `JOYSOUND_ID`、`JOYSOUND_PASSWORD`、`DAM_ID`、`DAM_PASSWORD` を登録する。
4. Actionsタブから `karaoke-fetch-poc` を手動実行する（対象は both でよい）。
5. 実行ログ末尾のJSONと成果物 `poc-result` の `result.json` を確認し、`POC_RESULT: PASS/FAIL` と `result.json` の中身をMuseへ報告する。

## 結果の読み方

- 両サイトとも `login_ok: true` で件数が数えられ、`blocked: false` なら移行可能。週次スケジュール（土曜03:00 JST）への切替は結果を見て判断する。
- 失敗した場合は `result.json` の `error` と `form_structure`（DAMは実行時にフォーム構造を記録する）を見て直す。スクリプトはパスワード等の個人情報をログに出さない。失敗時のみ画面キャプチャが成果物に入るため、プライベートリポジトリのまま扱う。

## PoCが通らない場合の代替

Muse経由の週次取得（[cron-weekly-fetch.md](../cron-weekly-fetch.md)）を続ける。週次ジョブを使っていない場合は、残り枠がなくなる前にMuseへ単発の取得を頼む。

詳しい説明は [README.md](README.md)、保持上限は [BLUEPRINT.md](../BLUEPRINT.md) の第4節を参照。
