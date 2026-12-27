# データ源と利用条件

段階13 フェーズ 1 で作成(確認日 2026-10-21)。出発点は作業指示書の付録 B。
規約のページは、作業指示書の「通信の許可」の範囲(指定の URL と、そこから直接リンクされた同じサイトの規約・仕様のページ)だけを読んだ。

**読み方の注意**: ページは WebFetch(ページを取得し、要約モデルが質問に答える道具)で読んだ。「」で書いた文は道具が原文として示した文で、原文そのものとの照合は人の目でしていない。
読めなかった、または要約しかできなかったものは **「要目視(ユーザー)」** と書く。推測は「推測」と明記する。

## 一覧

| データ源 | 使いみち | 取り方 | 利用条件(確認できた範囲) | 出典表示 | 確認日 | 状態 |
|---|---|---|---|---|---|---|
| 気象庁 生物季節観測 | 気温型の検証(答え合わせ) | CSV を年に1回、人が手で置く(段階13 で一度だけ取得) | 公共データ利用規約(第1.0版)。下の §1 | 「出典:気象庁ホームページ(URL)」+ 加工したことの明記 | 2026-10-21 | public に置く(2026-10-21 ユーザーの判断。§1.4) |
| Open-Meteo(予報・過去・Marine) | 気温モデル、その日の条件、検証の過去気温 | API(計測フックと日次上限つき) | 無料 API は非商用のみ。データは CC BY 4.0。下の §2 | 下の §2.3 | 2026-10-21 | 確認済み(要約経由) |
| iNaturalist | 野鳥の記録頻度、開花の注釈、ホタル・夜光虫の最近の記録 | API(集計値だけ保存) | 投稿の既定ライセンスは CC BY-NC。規約 第7条で AI の学習への利用を禁止。API の目安 約1リクエスト/秒・約1万リクエスト/日、User-Agent の設定を推奨(ユーザーが確認)。下の §3 | 未確認(段階14 以降で記録) | 2026-10-21 | **ユーザー確認済み(2026-10-21)**。ikimono の使い方は適合 |
| 自治体・観光協会・保存会の公式ページ | 名所カタログ、例年の時期、**今年の現況(段階15 から主の情報)** | 答えるときにエージェントが読む(段階15)。カタログは Claude が下書き、人が承認 | ページごと。出典 URL を残す。定期的な巡回・本文の保存をしない(下の §7) | ページごと | 2026-10-23 | 情報源の台帳 `ikimonobiyori/data/sources/autumn_leaves.yaml`(段階15) |
| 県の水産試験場の赤潮・海況情報 | 夜光虫の発生状況 | 人が読む | 出典 URL を残す | ページごと | — | 未確認(段階16) |
| 環境省 植生図(1/25,000、CC BY 4.0 版あり) | 山の紅葉の分布(落葉広葉樹林の場所) | 必要になったら一度だけ取り込む | 帰属表示(付録 B の記述)。今回の許可 URL には植生図の記述がなかった(§5) | 未確認 | 2026-10-21 | **要目視(ユーザー)** |
| いきものログ(環境省) | 動物の生物季節(気象庁は 2021年に動物の観測をやめた) | 未定 | 公開条件が未確認 | 未確認 | 2026-10-21 | 未確認(§5) |
| 国土数値情報「観光資源」、OpenStreetMap | 名所の候補探しだけ | 参照 | 観光資源は 2014年時点で花・紅葉の分類なし。OSM は ODbL のため取り込まない(付録 B の記述。今回は読んでいない) | — | — | 参照のみ |
| 天気会社・情報サイトの見ごろ情報、SNS | 人の答え合わせの参考だけ(SNS は使わない) | 参照 | 取り込まない | — | — | 参照のみ |

## 1. 気象庁 生物季節観測

### 1.1 読んだページ
| URL | 内容 |
|---|---|
| https://www.jma.go.jp/jma/kishou/info/coment.html | 気象庁ホームページについて(利用条件・出典の書き方) |
| https://www.digital.go.jp/resources/open_data/public_data_license_v1.0 | 公共データ利用規約(第1.0版)。coment.html からリンク |
| https://www.data.jma.go.jp/sakura/data/index.html | 生物季節観測のページ(累年表の PDF、観測方法の資料、CSV の入口へのリンク) |
| https://www.data.jma.go.jp/sakura/data/download_ruinenchi.html | 生物季節累年値ファイル(CSV)のダウンロードページ(index.html からリンク) |
| https://www.data.jma.go.jp/sakura/data/ruinenchi/format_ruinenchi.pdf | 累年値ファイルのフォーマット(PDF)。**日本語の本文を文字として取り出せなかった**(数字と記号の断片だけ)。→ **要目視(ユーザー)**。形式はフェーズ 3 で CSV の中身から確かめる |

### 1.2 利用条件(coment.html)
- 「コンテンツは、権利表記がない限り『公共データ利用規約(第1.0版)』に準拠した利用条件の下で、利用することができます」。
- 適用外: 組織や事業のシンボルマーク・ロゴ・キャラクターデザイン、別の利用ルールを明示しているコンテンツ、気象業務法 第17条第1項(予報業務の許可)・第23条(警報の制限)に基づく利用制約のあるページ。
- 生物季節観測のページ(index.html)とダウンロードページには、別の利用ルール・利用条件の記述はなかった(「気象庁ホームページについて」へのリンクのみ)。
- **「自動巡回は控える」の出所(訂正、2026-10-21)**: 付録 B の「自動巡回は控える」は、**気象庁本庁の利用規約の記述ではない**。**気象庁 高層気象台のウェブサイトの著作権に関するページ**(https://www.jma-net.go.jp/kousou/information/copyright/index.html)の記述(ユーザーの確認による)。
  - このページは Claude Code は読んでいない。**ページの正式な題名は未確認**(URL の `information/copyright/` と、ユーザーの説明から「著作権に関するページ」と書いた。題名を推測で書かない)。
  - 高層気象台のこの記述が、高層気象台のサイトだけに当てはまるのか、気象庁のサイト全体に当てはまるのかは**未確認**。
- **気象庁本庁の規約について**: 今回読んだ 4 ページ(「気象庁ホームページについて」coment.html・公共データ利用規約・生物季節観測のページ・ダウンロードページ)の要約には、自動巡回(定期的な機械的収集)を控えるよう求める記述はなかった。ただし、ページは要約の道具を通してしか読めておらず、**本庁の規約が自動巡回について何も定めていないかは未確認**。
- 運用は変えない: 生物季節観測の CSV は、人が手で置く・一度だけの取得に限る(再取得のループ・定期実行は作らない)。

### 1.3 公共データ利用規約(第1.0版)の要点
令和6年7月5日(2024-07-05)制定。
- 1.: 「複製、公衆送信、翻訳・変形等の翻案等、自由に利用できます」「商用利用も可能です」。
- 数値データや簡単な表・グラフは著作権の保護の対象ではなく、このルールの適用もなく自由に利用できる(道具の要約)。
- 1.1.1 出典の記載。例「出典:D庁ウェブサイト(当該ページのURL)、PDL1.0(規約原文ページのURL)」。
- 1.1.2 編集・加工したときは、出典とは別に、加工したことと、その主体を記載する。例「『○○動向調査』(D庁)(当該ページのURL)を加工して作成」。加工した情報を、国などが作成した未加工の情報であるかのように公表・利用してはならない。
- 1.2 第三者の権利を含むものは利用者の責任で確認・許諾。1.6 免責。1.7.3 CC BY 4.0 と互換。

### 1.4 public の GitHub リポジトリに置いてよいか
- **決定(2026-10-21、ユーザーの判断)**: 公共データ利用規約(第1.0版)は複製・公衆送信・加工を認め、数値データは著作権の対象外。**取得した CSV(`data/jma_phenology/raw/`)と正規化した CSV(`normalized.csv`)をリポジトリに置く**。出典と加工したことを `data/jma_phenology/README.md` と `normalized.csv` の冒頭に書く(§1.5 の文言)。元の CSV は取得したときのバイト列のまま(変更しない)。判断 D-03 を見直し(D-22)。
- 以下は段階13 の当初の検討(記録として残す)。
- 規約の文面(1. の「公衆送信」「自由に利用」「商用利用も可能」、1.7.3 の CC BY 互換)からは、**出典と加工の記載をすれば、加工したデータをインターネットで公開してよいと読める**。
- ただし、(1) ページは要約の道具を通してしか読めていない、(2) 「再配布」の語は規約にない(公衆送信に含まれると読むのは解釈)、(3) フォーマットの PDF と、付録 B にある「自動巡回は控える」の記述の場所を確認できていない(→ 後に、高層気象台のページの記述と分かった。§1.2)。
- → 作業指示書の既定の判断(「はっきり確認できなかったデータは置かない」「迷ったら置かない」)に従い、段階13 の当初は `data/jma_phenology/raw/` と `normalized.csv` を `.gitignore` にしていた(判断 D-03)。→ 上の決定で取りやめた。

### 1.5 出典の書き方(このリポジトリで使う文言)
- 元のデータ: `出典:気象庁ホームページ「生物季節観測累年値」(https://www.data.jma.go.jp/sakura/data/download_ruinenchi.html)`
- 加工したもの(正規化した CSV・集計): `気象庁「生物季節観測累年値」(https://www.data.jma.go.jp/sakura/data/download_ruinenchi.html)を加工して作成(イキモノビヨリ)。公共データ利用規約(第1.0版)(https://www.digital.go.jp/resources/open_data/public_data_license_v1.0)`
- 気象庁の記載例「出典:気象庁ホームページ(当該ページのURL)」と、PDL の記載例「(当該ページのURL)を加工して作成」をもとにした。

## 2. Open-Meteo

### 2.1 読んだページ
| URL | 内容 |
|---|---|
| https://open-meteo.com/en/terms | 利用規約 |
| https://open-meteo.com/en/docs/historical-weather-api | Historical Weather API(過去の気温)の仕様 |
| https://open-meteo.com/en/pricing | 料金と「1 call の数え方」(terms からリンク) |

### 2.2 利用条件
- 「You may only use the free API services for non-commercial purposes.」非商用の定義は Creative Commons の解釈による。例: 購読・広告のない個人・非営利のサイトやアプリ、個人のホームオートメーション、公的機関の公開研究、教育。
- 無料枠の上限: **600 calls/分、5,000 calls/時、10,000 calls/日、300,000 calls/月**(pricing によれば月の上限は現在は強制していない)。上限は IP アドレスとアプリケーションごと。濫用は予告なく遮断されうる。
- 「The data obtained through the API is provided under the terms of the CC-BY 4.0 licence.」
- キャッシュ・保存・再配布・加工データの公開について、無料枠の規約には記述がなかった(禁止の記述もない)。
- 規約の日付の記載なし(© 2022-2026、変更履歴は GitHub)。
- **1 call の数え方**(pricing の FAQ): 「Typically, one API call corresponds to one HTTP API request.」ただし「Requests for data covering more than 10 weather variables」または「extending over a period of more than 2 weeks for a single location are considered multiple API calls」で、端数で数える(例: 2 週・15 変数で 1.5 call、4 週で 3.0 call)。
  → **長い期間の過去データの問い合わせは 1 リクエストでも複数 call と数えられる**。正確な式は書かれていない(例から `変数の数/10 × 週数/2` に近いと読めるが**推測**。1 変数のときの下限が 1 かどうかも未確認)。見積もりは `docs/validation-plan.md` で安全側に計算する。

### 2.3 出典表示
- 既存(README): *Weather data by Open-Meteo.com (https://open-meteo.com/), licensed under CC BY 4.0*。
- 過去データ(Historical API)の仕様ページには、追加で「Generated using Copernicus Climate Change Service information 2022.」の表示が求められている(ERA5 などの再解析データの帰属)。引用例: Zippenfenig, P. (2023). Open-Meteo.com Weather API. Zenodo. https://doi.org/10.5281/ZENODO.7970649。ERA5・ERA5-Land にも個別の引用がある(文言は仕様ページで**要目視**)。
- → 段階14 で過去データを使った結果を公開するときは、上の2つを両方書く。

### 2.4 標高(`elevation`)の扱い(段階14 の前提)
- 仕様(Historical API。予報 API にも同じ引数がある想定だが、**予報 API のページは今回読んでいない = 未確認**): 「Per default, a 90 meter digital elevation model is used.」標高は統計的ダウンスケーリングに使われる。手で指定でき(例: 山頂に合わせる)、複数地点はカンマ区切り。「If &elevation=nan is specified, downscaling will be disabled and the API uses the average grid-cell height.」
- v0 は `elevation` を渡していない(`docs/stage13-report.md` フェーズ 0-4)。したがって v0 の気温は、Open-Meteo が 90 m の標高データから決めた、問い合わせ座標付近の標高のもの(応答の `elevation`: 高尾山 598 m、谷川岳 1920 m、赤岳 2599 m)。
- エンドポイント: `https://archive-api.open-meteo.com/v1/archive`。`latitude`・`longitude`・`start_date`・`end_date`(yyyy-mm-dd)が必須。日別の変数を使うときは `timezone` が必須。`temperature_2m_min` は日別で使える。
- 再解析のモデル: 既定は「Best match」(IFS HRES・ERA5・ERA5-Land を組み合わせる)。ERA5 は 1940年〜(0.25°、約 25 km、5 日遅れ)、ERA5-Land は 1950年〜(0.1°、約 11 km、5 日遅れ)、ECMWF IFS は 2017年〜(9 km、遅れなし)。モデルを選ぶ引数名はページから読み取れなかった。
- **モデルの固定(2026-10-21、ユーザーの確認)**: `models` 引数(例 `models=era5_land`)を使う見込み。**値の名前は段階14 の最初の 1 リクエストで確認する**(応答が想定と違えば止める)。答え合わせは `models=era5_land` で固定する(`docs/validation-plan.md` §0)。

## 3. iNaturalist

**状態: ユーザー確認済み(2026-10-21)**。ユーザーが利用規約と API の推奨手順を確認し、ikimono の使い方(集計値だけ・学習に使わない・個人の非商用の下調べ)は適合と判断した。答えを組み立てるときは方針 `ikimonobiyori/data/sources/policy.yaml` の `data_terms.inaturalist`(`status: user_confirmed`)を読み、「人の目でまだ確認していない」とは書かない(段階17 修正⑦)。Claude Code 自身は規約の原文を読めていない(HTTP 403)。実通信はこれまでどおり biyori-hub の計測フックの下で、その場の承認があるときだけ。

| URL | 結果 |
|---|---|
| https://www.inaturalist.org/pages/terms | **HTTP 403(読めなかった)** |
| https://www.inaturalist.org/pages/api+recommended+practices | **HTTP 403(読めなかった)** |

- 上の 2 ページは Claude Code からは読めなかった(HTTP 403)。**ユーザーが確認した内容(2026-10-21)**:
  - 投稿(観察記録・写真)の既定ライセンスは **CC BY-NC**。
  - 規約の**第7条**は、iNaturalist のデータを **AI の学習に使うことを禁じる**。
  - API の目安: **約 1 リクエスト/秒・約 1 万リクエスト/日**。**User-Agent の設定を推奨**。
- **ikimono の使い方との照合: 適合**(ユーザーの判断として記録)。
  - 保存・出力するのは集計値(種ごとの件数と分類名)だけで、写真・観察者・正確な座標は保存しない。
  - **学習に使わない**(モデルの学習・微調整のデータにしない)。提案の材料として集計値を窓口に渡すのは、学習ではない利用と扱う(この線引きはユーザーの確認の範囲での理解。規約の原文は Claude Code は読んでいない)。
  - リクエストの間隔: `ikimonobiyori/config.yaml` の `live.min_interval_s: 2`(0.5 リクエスト/秒以下)。1 日の上限: ハブの `host_daily_caps` の `api.inaturalist.org: 1000`(目安の 1/10)。どちらも目安の内側。
  - **User-Agent**: iNaturalist への取得はすべて User-Agent を付けている。値は `ikimonobiyori/config.yaml` の `live.user_agent` = `ikimonobiyori (personal, non-commercial; https://github.com/ktakemaru/ikimonobiyori)`(2026-12-27 から。前は開発を中止した biyori-hub の名前が入っていた)。
    - 野鳥の取得 `ikimonobiyori/fetch/birds_live.py:116` → `fetch/live.py:31-32` の `default_http_get`(urllib の `Request(url, headers={"User-Agent": user_agent})`)。
    - 野鳥の調査 `ikimonobiyori/survey.py:92` → 同じ `default_http_get`。
    - (参考)紅葉(Open-Meteo)は `fetch/live.py:45-46,58,176` の `SessionGetter`(requests の Session に同じ User-Agent)。
    - 連絡先は公開しているリポジトリの URL だけ(本人の指示 2026-12-27)。メールアドレスは入れない。
- 変えないこと: 実際の応答をリポジトリに置かない(テストは合成データ)、野鳥の実通信を増やさない、用途は個人・非商用の下調べ。
- **CLAUDE.md・AGENTS.md の規則 6 は段階17 で「ユーザー確認済み(2026-10-21)」に直した**(指示書 段階17 フェーズ3 の 4。実通信の制限は変えていない)。README も段階17 の見直し(2026-10-24、ユーザー承認)で「ユーザー確認済み(2026-10-21、data-sources.md の記録)」に直し、文言を確かめるテスト `test_license_is_mit_and_readme_states_the_terms` も合わせた。

## 4. 自治体・観光協会・保存会、県の水産試験場
(段階15 で読み方を変えた。下の §7 が優先する)
- ページごとに利用条件が違う。名所カタログの各件に出典の URL を残し(`sources`・`typical_window.source_url`)、自動収集はしない。人が読んで Claude が下書きし、人が承認する(`docs/design.md` §5.2)。段階13 では実在の名所のページは読んでいない。

## 5. 環境省(植生図・いきものログ)
| URL | 結果 |
|---|---|
| https://www.env.go.jp/press/109419.html | 2021-03-30 の報道発表「『生物季節観測』の発展的な活用に向けた試行調査の開始について」。気象庁・環境省・国立環境研究所の連携で、いきものログによる市民参加型調査(初鳴き等)と調査員調査を試行する内容。**植生図の記述・データのライセンスの記述はなかった** |

- 植生図(1/25,000、CC BY 4.0 版)の利用条件と入手先は、今回の許可 URL からは確認できなかった → **要目視(ユーザー)**(必要になったときに)。
- いきものログの公開条件は未確認(報道発表にはデータの利用条件の記述なし)。

## 6. 読んだページの数
許可の上限 30 ページのうち 11 ページ(気象庁 3、気象庁 PDF 1、デジタル庁 1、Open-Meteo 3、iNaturalist 2〔いずれも 403。数に入れる〕、環境省 1)。

## 7. 現地の情報を主にする(段階15。2026-10-23 決定、ユーザー承認)

`docs/design.md` §0 の決定のうち、データ源の扱いに関わるもの。

### 7.1 情報の種類
| 種類 | 例 | 紅葉での使い方 |
|---|---|---|
| ① 現地の現況発信 | 観光協会・自治体・公園の管理者の公式な「紅葉状況」ページ | **主**。名所ごとの公式の状態と更新日 |
| ② 自治体のオープンデータ | 自治体標準オープンデータセットの観光施設一覧・イベント一覧 | 段階15 では使わない(次の段階の提案) |
| ③ 市民の観察記録 | iNaturalist など | 紅葉では使わない |
| ④ 公的な観測 | 気象庁 生物季節観測(§1) | 名所カタログの例年の時期とともに、候補の絞り込み |

### 7.2 読み方と残し方
- **答えるときにエージェントが読む**のはよい。これまでの「自動収集しない」は、**定期的な巡回・本文の保存をしない**という意味に読み替える。
- 読み取りのコード(スクレイピング)は書かない。読むのはエージェント(Claude Code / Codex)の道具。
- 残してよいのは読んだ結果の**事実だけ**: 情報源 ID、名所、公式の状態(原文の記号・語と共通の段階)、公式の更新日、読んだ日時、URL。本文の写し・写真は残さない。置き場所は git の追跡外(`IKIMONOBIYORI_DATA_DIR` の下の `status_log/<subject>.jsonl`)。
- 自動アクセスを拒否しているサイト(robots.txt や応答で拒否されたもの)は読まない。台帳に `readable.status: refused` と記録し、人が開く前提の URL として扱う。

### 7.3 情報源にする条件と承認
- 発信者が観光協会・自治体・公園の管理者などの**公式**であること。まとめサイト・旅行予約サイト・天気会社・個人ブログは使わない。
- 仮承認(段階15、ユーザー不在のため): 公式・実際に読めた・利用条件が要約や出典つきの事実の利用を禁じていない、の**すべて**を満たすものを `approval.status: approved`、`approved_by: claude_code_provisional` にした。ユーザーが見直して取り消せる(`docs/stage15-review.md`)。
- ユーザーの見直し(2026-10-23): 承認済み 13 件をユーザーの承認(`approved_by: user`)に切り替えた。伊勢原市の大山のページは現況の情報源にせず pending(例年の時期の参考)。年のない更新日(箱根町観光協会)は「新しさ不明」として扱う。記録は `docs/stage15-decisions.md` D-34〜D-40。
- 台帳: `ikimonobiyori/data/sources/autumn_leaves.yaml`。各件の利用条件の確認結果は `terms` に書く。

## 8. 紅葉の紹介サイトの追加(段階45。2026-11-04、ユーザー承認: 指示書 docs/stage45-koyo-sources-instructions.md)

| ホスト | 扱い | 承認 |
|---|---|---|
| koyo.walkerplus.com | 紹介サイト(secondary)。一覧・個別ページとも、地点ごとの今の色づき段階と更新日は出ない(例年の色づき始め・例年の紅葉見頃だけ)。robots.txt は Disallow なし。利用規約(www.walkerplus.com/info/rules.html)は無断の複製・転載を禁じ、引用・要約・自動取得の規定はない | 承認(2026-11-04) |
| n-kishou.com | 見頃予想(現況ではない。台帳ではなく観察の記録の summary_pages に載せた。台帳は既存テストが気象会社を禁じるため)。2026-11-04 発表の第3回が今シーズン最後。東京は紅葉予想日 11/30・黄葉予想日 11/29。サイトポリシーは無断転用を禁じ、引用・要約・自動取得の規定はない。s.n-kishou.co.jp は 24 文字しか返らず読めない | 承認(2026-11-04) |
| weathernews.jp/koyo | 読まない。人が開くリンク。指示書は robots で禁止としているが、robots.txt の User-agent: * に /koyo の Disallow は見当たらなかった(食い違い。要確認) | pending |
| www.jorudan.co.jp/koyo | 175 文字の転送ページしか返らず、本文を読めない。回避しない | pending |
| www.kanagawa-kankou.or.jp | 花の台帳で承認済みのホスト。紅葉の特集 /features/koyo-kanagawa は固定の時期だけ(地点ごとの状況はない) | 既存の承認 |
| www.gotokyo.org | 英語の記事 /en/story/guide/autumn-leaves-forecast/ は固定の時期だけ(Updated: 2026-09-01) | pending(人が開くリンク) |
| tenki.jp/kouyou | 地点ごとの色づき状況の語のラベル。日付はページ全体の『04日現在』(年・月なし)。robots.txt に /kouyou/ の Disallow なし | 観察の記録では使用済み。台帳には入れていない(気象会社を禁じる既存テストのため) |

## 9. 紹介サイト・予報会社の台帳の分離と、読まないサイト(段階46。2026-11-04、ユーザー承認: 指示書 docs/stage46-registry-split-instructions.md)

- 公式の台帳(`ikimonobiyori/data/sources/autumn_leaves.yaml`)とは別に、紹介サイト・予報会社の台帳 `ikimonobiyori/data/sources/secondary/autumn_leaves.yaml` を新設した(スキーマ `status-sources-secondary.schema.json`。各件に確度ラベル「紹介サイト(公式ではない)」「予報会社」)。ウォーカープラス(3 件)・ジョルダン・GO TOKYO は段階45 で公式の台帳に入れたものを移した。日本気象・tenki.jp・ウェザーニュースを新しく入れた。
- **tenki.jp**: robots.txt は /kouyou/ を拒否していないが、利用規約(https://tenki.jp/docs/rule/ 第8条 6)が「ブラウザ・RSSリーダー以外のものを用いて取得し利用する行為」を禁じる。読み取りの道具での取得はこれに当たるため、今後は読まない(人が開くリンク)。段階34〜45 で読んで観察の記録に残した値は、日付つきの参考として残る。
- **ウェザーニュース**: robots.txt の User-agent: * に /koyo の Disallow はない。利用規約(https://weathernews.jp/ip/kiyaku/ 第9条 3)は許諾のない複製・二次利用・転載を禁じ、自動取得の規定はない。取得が複製・転載に当たるか判断に迷うため、読まない側に倒した。
- **東京都公園協会**: ホストは `www.tokyo-park.or.jp`(公式の台帳に既出。robots.txt は 404)。小石川後楽園の「庭園の見どころ」(日付つき)、催しのお知らせは公式の記載として観察の記録に入れた。浜離宮恩賜庭園は、公式ページの URL を特定できなかった(`/park/hamarikyu/`・`/park/hamarikyu-gardens/` は 404)。

## 10. 段階47: tenki.jp を外し、承認ホストを足す(2026-11-05、ユーザー承認: 指示書 docs/stage47-sources-instructions.md)
- tenki.jp は答えの材料から外した(利用規約 第8条 禁止事項 6)。人が開くリンクとしてだけ台帳に残る。
- 要約の道具で読んでよい通信先(承認日 2026-11-05): www.pref.kanagawa.jp(かながわパークレンジャー紅葉記録)・www.hakone.or.jp・www.tokyo-park.or.jp・www.kensetsu.metro.tokyo.lg.jp・www.gotokyo.org・www.kanagawa-kankou.or.jp・www.ibarakiguide.jp・maruchiba.jp・www.nikko-kankou.org。
- ウェザーニュース(weathernews.jp)は読まない(段階46 の判断のまま)。
