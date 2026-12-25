# スペースのアクション契約

スペース「カラオケ歌唱・採点履歴」が公開するアクションの仕様です（2026-12-11 実測）。再現時はこの契約どおりにアクションを用意してください。

## importrecords

歌唱イベントを一括投入します。生表記の曲名・アーティスト名は原文のまま保持し、正規化カラムは投入時に自動付与します。既存の歌唱と重複する分は統合します。

入力スキーマ：

```json
{
  "type": "object",
  "properties": {
    "records": {
      "type": "array",
      "minItems": 1,
      "maxItems": 2000,
      "items": {
        "type": "object",
        "required": ["sungAt", "title"],
        "properties": {
          "sungAt":  { "type": "string", "minLength": 1, "maxLength": 40 },
          "title":   { "type": "string", "minLength": 1, "maxLength": 300 },
          "artist":  { "type": "string", "default": "", "maxLength": 300 },
          "score":   { "type": ["number", "null"], "minimum": 0, "maximum": 1000 },
          "method":  { "type": "string", "default": "", "maxLength": 100 },
          "source":  { "type": "string", "default": "", "maxLength": 100 },
          "details": { "type": "object", "propertyNames": { "maxLength": 80 } }
        }
      }
    }
  },
  "required": ["records"]
}
```

- `score` は採点なし歌唱では省略（null）する
- `details` は採点の付随情報を入れる自由形式オブジェクト。表示された項目を落とさず入れる
- 2000件を超える場合は分割して複数回呼ぶ
- 除外登録済みの記録（歌唱日時＋曲名が除外リストに一致）は取り込まず、結果に `skippedExcluded` として件数を返す。再取り込みで復活しない
- 統合仕様：既存レコードと同じ歌唱日時（sungAt）＋曲名（title の生表記）のレコードは新規追加せず既存に統合する。`details` と `artist` は新しいレコードが優先され、誤りは訂正後のレコードの再取り込みで直せる
  - `details` はフィールド単位で新しい値が既存を上書きする（キー変更の訂正もこれで効く）。新しいレコードにないフィールドは既存の値を残す
  - `artist` が与えられた（空でない）場合は既存の artist を上書きし、正規化アーティスト名も再計算する
  - `source` は「・」区切りで併記するが、既に含まれる出典は追加しない。併記済みの出典文字列を再取り込みしても同じ出典が重複して増殖しない
  - `score` と `method` は既存が未設定の場合のみ補う（誤った値は再取り込みでは直らない）

## setArtistVocalType

アーティスト（正規化アーティスト名）のボーカル種別を設定します。種別は `male`（男性ボーカル）／`female`（女性ボーカル）／`other`（その他。ボカロと混声を含む）。種別が付いていないアーティストは「未分類」として集計を分け、推測で分類しない。種別ごとの集計（組数・歌唱回数・平均点・最高点）は getdashboard の結果に含める。

## setRecordExclusions

同行者分など、集計から外す記録の除外リストを管理します。除外した記録は削除せず保持し、すべての集計と履歴から外します。

入力: `keys`（`sungAt` と `title` の配列）と `excluded`（true で除外、false で解除）。結果に一致した記録数と除外リストの総数を返します。

## getdashboard

集計結果を返します。照合と表示の両方に使います。

入力スキーマ：

```json
{
  "type": "object",
  "properties": {
    "service": { "type": "string", "enum": ["all", "joysound", "dam"], "default": "all" },
    "vocalType": { "type": "string", "enum": ["all", "male", "female", "other"], "default": "all" },
    "period": { "type": "string", "enum": ["all", "5y", "1y"], "default": "all" }
  }
}
```

service と vocalType と period は組み合わせて絞り込む。period は集計期間で、基準日は今日ではなくデータ中の最新歌唱日（period=1y はその日から1年前以降、period=5y は5年前以降の歌唱だけを集計し、期間内に歌唱がない曲・アーティストは返さない）。応答の periodBaseDate（基準の最新歌唱日）と periodCutoffDate（含める最古の日）は period=all のとき null。ボーカル種別ごとの集計（組数・歌唱回数・平均点・最高点）は、vocalType の選択にかかわらず service 範囲全体（期間内）の比較として返す。

返す内容：全体の要約（総歌唱数、採点あり件数、期間、平均点、最高点）、曲別・アーティスト別の歌唱回数と点数統計（正規化曲名＋正規化アーティスト名で集計）、採点ありのみの統計（方式別、月別推移、項目別）。

## listrecords

保存済みの歌唱イベントを新しい順に返します。

入力スキーマ：

```json
{
  "type": "object",
  "properties": {
    "limit":      { "type": "integer", "default": 200, "maximum": 1000, "exclusiveMinimum": 0 },
    "titleQuery": { "type": "string", "maxLength": 200 }
  }
}
```

`titleQuery` は曲名・アーティスト名の部分一致で、生表記と正規化表記の両方に当たります。

## importregistereditems

登録リスト（マイうた／マイアーティスト／MYリストなど）を一括投入します。歌唱イベントとは別に保持し、歌唱回数には数えません。

入力スキーマ：

```json
{
  "type": "object",
  "properties": {
    "items": {
      "type": "array",
      "minItems": 1,
      "maxItems": 2000,
      "items": {
        "type": "object",
        "required": ["kind", "name"],
        "properties": {
          "kind":   { "type": "string", "minLength": 1, "maxLength": 100 },
          "name":   { "type": "string", "minLength": 1, "maxLength": 300 },
          "artist": { "type": "string", "default": "", "maxLength": 300 },
          "source": { "type": "string", "default": "", "maxLength": 100 }
        }
      }
    }
  },
  "required": ["items"]
}
```

## importaccountstats

アカウント単位の統計（うた年齢、ランキング順位、ベストスコア、方式別件数、アナライザー統計、カロリー合計など）を1つのJSONオブジェクトとして保存し、前回のスナップショットを置き換えます。

入力スキーマ：

```json
{
  "type": "object",
  "properties": {
    "stats": { "type": "object", "propertyNames": { "maxLength": 100 } }
  },
  "required": ["stats"]
}
```

## backfillnormalizedtitles

全歌唱イベントの正規化曲名を生表記から再計算します（生表記は変更しない）。冪等です。正規化ルールを変更した後と、ルール導入前に取り込んだ行に対して実行します。変更行数と、正規化後のユニーク曲数を報告します。

## backfillnormalizedartists

全歌唱イベントと登録リストの正規化アーティスト名を生表記から再計算します（生表記は変更しない）。冪等です。変更行数と、アーティスト数・曲数の変化を報告します。
