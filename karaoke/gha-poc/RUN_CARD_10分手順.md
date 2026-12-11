# GHA PoC 10分手順（次にカラオケへ行く前に）

目的：JOYSOUNDとDAMの取得をGitHub Actionsでできるか確かめる。通れば週間無料枠を使わずに週次取得できる。定期実行は全停止中のため、Muse経由の自動取得は動いていない。

## なぜ急ぐか（上限の計算）

JOYSOUNDの結果りれきは最新200件まで。取り込み済みの採点は165件で、残り枠は約35件。12/7のセッションでは14曲歌ったため、あと2〜3回歌うと古い採点詳細が押し出される恐れがある。次に歌う前にこのPoCを通すか、Museへ単発の取得を頼む。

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

次に歌う直前にMuseへ単発取得を頼む（定期実行は再開しない）。DAMの取得間隔をどうするかは、PoC結果の後に1点だけ相談する。

出典：gha-poc/README.md、JOYSOUND保持上限の確認（2026-12-07）。
