# カラオケ取得 GHA PoC

JOYSOUNDうたスキとDAM★ともの歌唱・採点履歴を、Muse経由ではなくGitHub Actionsから取得できるかを確認するためのPoCです。

## 確認すること（判定基準）

1. GitHub Actionsの実行環境（データセンターIP）から各サイトへログインできるか
2. ログイン後、一覧ページ（JOYSOUND: 分析採点の結果りれき／DAM: MYりれき）が表示され、件数が数えられるか
3. CAPTCHAやアクセスブロック（403等）が出ないか

3つとも通れば、週次取得をGHAへ移行できます。どれかで止まれば、その時点でMuse経由のままにします。

## セットアップ手順

1. **プライベートリポジトリを作成**する（例: `karaoke-fetch-poc`）。ログや成果物にアカウント情報が含まれうるため、公開リポジトリでは実行しない。
2. このフォルダのファイルをリポジトリに配置してpushする。
   - `fetch_poc.py`（リポジトリ直下）
   - `workflow/karaoke-fetch-poc.yml`（自分のリポジトリでは `.github/workflows/karaoke-fetch-poc.yml` に置く）
3. リポジトリの Settings → Secrets and variables → Actions に以下を登録する。
   - `JOYSOUND_ID`（キョクナビID）
   - `JOYSOUND_PASSWORD`
   - `DAM_ID`
   - `DAM_PASSWORD`
4. Actionsタブから `karaoke-fetch-poc` を手動実行する（対象は both / joysound / dam から選択）。
5. 実行ログの最後に出るJSONと、成果物 `poc-result` の `result.json` を確認する。

## 結果の見方

`result.json` にはサイトごとに次が入ります。

- `login_ok`: ログイン成功と判定できたか
- `list_count`: 一覧で数えられた件数（取得できた場合）
- `blocked`: 403・CAPTCHA等のブロック兆候があったか
- `error`: 失敗時のエラー概要

スクリプトはパスワードやニックネーム等の個人情報をログに出力しません。失敗時のみ画面キャプチャ（`failure-*.png`）を成果物に含めます。プライベートリポジトリでのみ実行してください。

## 事前調査で分かっていること（2026-12-08）

- JOYSOUND: ログイン画面（https://utasuki.joysound.com/utasuki/login/）はSPAで、CAPTCHA表示なし。スクリプトはプレースホルダ「ID」「パスワード」とログインボタンで操作する。
- DAM: ログイン画面のフォーム詳細は未確認（調査時点でログイン済みだったため）。会員コンソールがモーダル方式のため、スクリプトはパスワード欄が見えない場合に「ログイン」を開いてから入力する。PoC実行時にフォーム構造（name/typeのみ）を `result.json` の `form_structure` に記録するので、失敗した場合はそれを見て直せる。

## PoCが通った後の想定

- 週次スケジュール実行（土曜03:00 JST = 金曜18:00 UTC）に切り替え、差分だけを取得する
- 取得結果（JSON）を成果物またはリポジトリ経由でMuse側へ渡し、スペースへ取り込む
- サイト側の変更で壊れた場合は、その週だけMuse経由に切り替える
