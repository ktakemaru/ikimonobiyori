# 場所の写真と種のアイコン

**このフォルダの写真は、それぞれの作者のライセンスに従います。リポジトリの MIT ライセンスの対象外です。** 作者・ライセンス・元のページは `CREDITS.md`(写真を載せるコマンドが作ります。まだ承認した写真が無いあいだは、ありません)。

| ファイル | 中身 |
|---|---|
| `place_photos.yaml` | 場所ごとの写真の情報。`status` は `candidate`(候補)・`approved`(承認)・`rejected`(却下)。使うのは `approved` だけ |
| `places/<spot_id>.jpg` | 承認した場所の写真(幅 640px に縮小) |
| `species/<taxon_id>.jpg` | 承認した場所の種のアイコン(96px に縮小)。情報は `species/index.yaml` |
| `CREDITS.md` | ファイルごとの作者・ライセンス・元のページ |
| `policy.yaml` | 値と語(通信の間隔・大きさ・上限 30MB など) |

## 写真を載せる手順

1. 承認ページで選んだ `review.csv` の `decision` の列に `approve` か `reject` を入れる(空欄は変えない)。
2. `python -X utf8 tools/place_photos.py publish --apply-review <review.csv>` を実行する。承認した写真だけが `places/` に入り、却下した写真のファイルは消え、`CREDITS.md` が作り直される。合計が 30MB を超えるときは、何も書かずに止まる。
3. 手元に画像が無いとき(別の PC など)だけ、`BIYORI_ALLOW_LIVE=1` を付けて `publish --live --max-requests <数>` で取りに行く。
4. 変わったファイルを見て commit する。

新しい場所の候補を探すのは `tools/place_photos.py fetch --live --max-requests <数> --limit <場所の数>`、1 か所だけ取り直すのは `--refresh <spot_id>`(取り直すと候補に戻る)。縮小は Windows の部品を使うので、`fetch`・`publish` は Windows で動かす。
