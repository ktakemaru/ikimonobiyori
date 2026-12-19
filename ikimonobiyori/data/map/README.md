# イキモノレーダーの陸地の形(2026-12-19)

おすすめページのイキモノレーダー(`ikimonobiyori/radar.py`。指示書 biyori-page-unify-instructions-20261219 の 2-3)が読む陸地の形です。

| 項目 | 値 |
|---|---|
| ファイル | `land.json` |
| 写した元 | biyori-concierge の `concierge/data/map/land.json`(2026-12-07 に作ったもの。同じ中身のファイルを写した。ikimonobiyori は外のパスを読まないため) |
| 元のデータ | Natural Earth 1:10m Physical Vectors「Land」(`ne_10m_land`)。取得元・取得した日・sha256 は `land.json` の `source` の欄 |
| 範囲 | 経度 136.0〜142.8・緯度 32.8〜38.2(陸地の外側の輪だけ。県境・湖は描かない。線は間引き済み) |
| 利用条件 | パブリックドメイン(https://www.naturalearthdata.com/about/terms-of-use/)。図の下に「海岸線: Natural Earth」と入れる |

作り方と作り直し方は biyori-concierge の `concierge/data/map/README.md` と `tools/build_map_land.py`。直すときは向こうを先に直し、ここへ写す。
