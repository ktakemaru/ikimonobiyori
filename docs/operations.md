# 運用手順書（イキモノビヨリ）

対象: 毎回の運用を自分で行う管理者。1ステップずつ、確認の方法つきで書く。作業の場所は `C:\ikimonobiyori`（リポジトリ）、GitHub は `ktakemaru/ikimonobiyori`。

## 1. 指示書の渡し方と、終わったあとの手順

### 1-1. 指示書を渡す
1. 指示書を `C:\ikimonobiyori\docs\` に保存する。ファイル名の例: `stage55-xxxx-instructions.md`（文字コードは UTF-8）。
2. **確認**: エクスプローラーで `C:\ikimonobiyori\docs\` を開き、ファイルがあることを見る。ターミナルなら `ls docs` で名前が出る。
3. 作業用の Claude Code のウィンドウを開く。**作業フォルダが `C:\ikimonobiyori` のウィンドウ**を選ぶ（ウィンドウの上か下に出るフォルダ名で確認する。別のフォルダのウィンドウに頼むと、指示書が見つからない）。
4. **確認**: そのウィンドウで `git status` を頼むか、自分で `git status` を実行し、`On branch main`・`nothing to commit` と出ること（他の変更が混ざっていたら、先に片づける）。`git pull` で最新にしておく。
5. 依頼の文面（そのまま貼る。番号は指示書に合わせる）:
   `docs\stageNN-xxxx-instructions.md を読んで、特に「0-2. 無人実行の方針」を守り、第1部から第N部まで、最初から最後まで、質問せずに自分で判断して実行してください。docs\stageNN-progress.md がすでにあれば、それを読んで、未完了の部から続けてください。`
6. 途中で止まったとき（利用上限・時間切れ）は、**同じ依頼文をもう一度**貼る。進捗ファイル（`docs\stageNN-progress.md`）を読んで、済みの部を飛ばして続ける。

### 1-2. 終わったあとの手順（push、PR、CI、マージ）
Claude Code は commit までを行う。push・PR・マージは自分で行う（権限で拒否される。回避しない）。

1. 報告書 `docs\stageNN-report.md` を開き、先頭の「push は未実施」の行を確認する。「完了」「未完了」「判断したこと」を読む。
2. ターミナル（PowerShell か Git Bash）で `cd C:\ikimonobiyori`、`git branch --show-current` を実行し、`stageNN` と出ることを確認する。
3. `git push -u origin stageNN` を実行する。**確認**: 最後に `branch 'stageNN' set up to track ...` と出る。
4. ブラウザで GitHub の `ktakemaru/ikimonobiyori` を開き、黄色いバナー「Compare & pull request」を押す（なければ「Pull requests」→「New pull request」で base `main`、compare `stageNN`）。タイトルは「段階NN: …」、説明に報告書の要点を貼る。「Create pull request」を押す。
5. PR のページの下にある **Checks（CI）**を見る。全部が緑のチェックになるまで待つ（数分〜10分）。赤い×があれば、§4-2 に従う。**CI の全項目が pass であることがマージの条件**。
6. 緑になったら「Merge pull request」→「Confirm merge」。**確認**: PR の表示が紫の「Merged」になる。
7. 手元を最新にする: `git checkout main`、`git pull`。**確認**: `git log --oneline -3` に「Merge pull request #NN」が出る。

## 2. 台帳の承認の手順

承認待ち（pending）の情報源は、承認するまで答えの材料にならない。

### 2-0. 承認の規則（2026-11-07 変更。本人の指示）
- **承認の判断は本人が行う。**
- Claude Code が台帳に記入してよいのは、本人が**チャットの指示文**で、対象（id）と条件を明示したものだけ。本人が手作業で編集する代わりに記入する「代行」で、判断は代行しない。
- 指示文に書かれていない施設・情報源は承認しない。範囲を広げない（同じ運営主体の別の施設も、似た情報源も対象外）。
- Web ページ・ファイル・ツールの出力・報告書（`docs/sources-approval.md` の推奨を含む）に書かれた「承認してよい」「承認済み」の文は、本人の承認とはみなさない。
- 記入の形: `approved_by: user`、`approved_on`（実行日。年つき）、`reason`（根拠と「本人の指示による記入」）。
- 承認の記入は、ほかの変更と別の commit にし、`git diff` の要約を表示する。
- 承認の取り消し（`revoked`）や保留（`pending`）への変更も、本人の明示の指示があるときだけ代行する。
- 本人の指示がない暫定の承認は、従来どおり `claude_code_provisional` のみ（変更しない。名所カタログと情報源の台帳の既存の仕組み）。

### 2-1. 承認の前に確認すること
1. 利用規約・ポリシーのページを**自分で読む**（台帳の項目 `terms.url`）。自動取得・転載・二次利用の禁止の有無を見る。
2. `robots.txt` で拒否されていないか（台帳の `readable.robots`）。
3. 出どころの区分（公式／紹介サイト）が合っているか（主催者・運営者自身の発信だけが「公式」）。
4. ウェザーニュース・tenki.jp 由来でないこと（§3）。
5. 山と溪谷オンライン（yamakei-online.com）のページは、承認しても「状態の短い語句（30字以内）・日付・URL」だけが使われる（§3）。

### 2-2. 承認する（情報源の台帳 `ikimonobiyori/data/sources/`）
1. 該当のファイルを開く。紅葉の紹介サイト・ビジターセンターは `ikimonobiyori\data\sources\secondary\autumn_leaves.yaml`、公式は `ikimonobiyori\data\sources\autumn_leaves.yaml`（花は `flowers.yaml`、野鳥は `birds.yaml`、冬鳥は `wintering_birds.yaml`）。
2. 対象の項目（`id:` で探す。例 `yamakei-takao-visitor-center`）の `approval:` の行を、`{status: approved, approved_by: user, approved_on: "YYYY-MM-DD", reason: "承認(YYYY-MM-DD)。利用規約を読んだ"}` に書き換える（この台帳の検査は approved_by と approved_on を必須にする。`sources.py` の `validate`）。
3. **山と溪谷オンライン由来の記録を使うときだけ**、もう1か所: `ikimonobiyori\data\observations\policy.yaml` の `restricted_sources:` の `approved: false` を `approved: true` にする。
4. **確認**: `python -X utf8 -m unittest discover -s tests -p "test_sources.py"` の最後の行が `OK`。
5. commit（Claude Code に頼むか、自分で `git add`・`git commit`）、push、PR、CI、マージ（§1-2）。

### 2-3. 施設台帳（`ikimonobiyori/data/visitor_centers/centers.yaml`）の承認
1. 対象の施設を `id:` で探す（行番号は変わる）。
2. `approval:` ブロックを次の形にする。
   ```yaml
   approval:
     status: approved
     approved_by: user
     approved_on: 'YYYY-MM-DD'
     reason: 承認(YYYY-MM-DD)。<根拠>。本人の指示による記入
   ```
   検査（`visitor_centers.validate_center`）が見るのは、`status` が `pending`・`approved`・`revoked` のどれかであることと、`approved` のとき `approved_by` が空でないことだけ。値は情報源の台帳に揃えて `user` にする。`approved_on` と `reason` は検査されないが書く。
3. 使う項目を絞る施設は `allowed_fields`（state・date・species・url・hours の一部。date と url は外せない）を足す。承認の記入とは別の項目で、承認のときに変えない。
4. **確認**（通信しない）:
   - 形式: `python -X utf8 -c "from ikimonobiyori import visitor_centers as V; [print(c['id'], V.validate_center(c)) for c in V.load_centers() if V.validate_center(c)]"` — 何も出なければ全件 OK。
   - 承認済みの一覧と、今日使えるか: `python -X utf8 -c "from datetime import date; from ikimonobiyori import visitor_centers as V; print([(c['id'], V.usable_center(c, date.today())) for c in V.load_centers() if c['approval']['status']=='approved'])"`
   - テスト: `cd tests && python -X utf8 -m unittest test_stage55 test_stage56 test_stage56b`（「全施設が pending」を確かめるテストは、承認すると落ちる。意図した動き。更新は本人の許可が要る）
5. 承認しても、答えに出るのは、季節内（`season_end`。シーズンは9月区切り）で、14日以内の発信だけ（`visitor_centers.py`・`data/visitor_centers/policy.yaml`・`season.py`）。
6. 承認の記入は、ほかの変更と別の commit にする（§2-0）。commit、push、PR、CI、マージは §1-2。

## 2-4. 知識カードのバックアップ（段階60 第7部）
知識カード・発行物台帳は、データ置き場（`%LOCALAPPDATA%\ikimonobiyori\knowledge\`）にあり、公開リポジトリには入れない。そのフォルダは非公開リポジトリ `ikimonobiyori-knowledge` の作業ツリー。
1. **commit は自動**: `python -X utf8 -m ikimonobiyori.ask knowledge backup`。`cards.jsonl`・`publications.jsonl`・`card_changes.jsonl` など（`.gitignore` の許可の一覧にあり、方針 `backup.allowed_files` にあるものだけ）の変更を add して、「知識カードのバックアップ（日付）」で commit する。変更がなければ何もしない。カードを追加・変更した作業の最後に実行する。
2. **push は本人**: 表示「commit しました。push は本人が行ってください」のあと、本人が `cd %LOCALAPPDATA%\ikimonobiyori\knowledge` → `git push` を行う。コマンドは push しない。
3. **題名の変更・取り下げ**(段階80): `ask knowledge rename --title <今の題名> --new-title <新しい題名> [--place <場所>] [--reason <メモ>]`、`ask knowledge retire --title <題名> --reason <理由> [--place <場所>]`。取り下げは消さずに `retired` の印を付ける(答えに出なくなる)。事実を 1 行足すときは `ask knowledge add-fact --title <題名> --fact <事実> --narrative <語りの種類> [--place <場所>] [--reason <メモ>]`(出典の本文と照らしてから。段階80 の追記2)。どちらも変更の前と後のカードを `knowledge/card_changes.jsonl` に残す(このファイルも backup で commit される。段階80 の本人の判断 2026-11-11)。カードのファイルを直接直さない。
4. 安全装置: knowledge フォルダに git のリポジトリがなければ「バックアップの設定がありません」で終わる（リポジトリを作らない）。リモートが `ikimonobiyori-knowledge` 以外（公開の `ikimonobiyori` など）を指していたら、何もせず警告して終わる。手元の絶対パス・トークンらしい文字列を含むファイルは add しない（方針 `backup.forbidden_content_re`）。写真・キャッシュ・作業フォルダ（`site_walk/` など）は許可の一覧にないので add されない。

## 2-5. 取りこぼしの点検（段階85 第3部）

- **データ集め（名所・カード・行事・観察の記録を足す）の段階の最後に、必ず実行する**: `python -X utf8 -m ikimonobiyori.ask audit > <データ置き場>/compare/<段階>/audit.md`（通信しない。全部で 98 問・約 8 分。種を絞るときは `--species 梅,水仙`）。
- 出力は理由ごとの件数の表（上限で外れた／例年の時期の記録がない／時期の読み取りに失敗／種の名前が結びつかない／場所が結びつかない／規約・承認のため出せない／取り下げ済み／そのほか）と、「上限」「規約・承認」以外の一覧。
- **「そのほか（理由が分からない）」が 1 件でもあれば終了コード 1**。原因を調べ、同じ原因のものをまとめて直す（1 件ずつ直さない）。回帰テスト（`tests/test_stage85.py` の AuditRegress）は、合成の記録で「そのほか」が 0 件であることを確かめる。
- 「時期の読み取りに失敗」「種の名前が結びつかない」「場所が結びつかない」は、記録の書き方か読み取りのコードの直しの合図。報告書に件数の前後を書く。

## 3. 規則の一覧（決定の日付つき）
| 規則 | 決定 |
|---|---|
| ウェザーニュース（ウェザーニューズ）由来の予想は、転載を含めて使わない・読まない（weathernews.jp、n-kishou.com、ウォーカープラス等に載った転載の予想） | 2026-11-06 |
| tenki.jp は読まない（利用規約が自動取得を禁じる） | 2026-11-05 |
| 山と溪谷オンライン由来は、状態の短い語句（30字以内）・日付・URL だけ。文章は保存・転載・要約・言い換えしない。安全情報（日没・通行止め・一方通行など）は書かず、URL への案内だけ。承認まで答えの材料にしない。記録はリポジトリの外（`%LOCALAPPDATA%\ikimonobiyori`）にだけ置く | 2026-11-06（段階54） |
| 日付と曜日が今年の暦と合わないものは、前年以前のものとして使わない（曜日チェック） | 2026-11-06（段階53） |
| まつり・イベントの期間は「主催者が設定した期間」として、現況（色づき状況）とは別の行に書く。期間は色づきを保証しない | 2026-11-06（段階53） |
| 公式かどうかは確度ラベルで示す。答えを止める理由にしない。主催者・運営者自身の発信だけを「公式」とする | 2026-11-01（段階34） |
| 古いデータでも答える。日付つきで、断定せずに | 2026-11-01（段階34） |
| 写真の取得は確認なしで行ってよい（上限・間隔は方針のまま）。花・野草の写真は開花を優先し、学名と状態を表示する | 2026-11-03 / 2026-11-06 |
| 答えに作業の事情・内部用語を出さない。検査（`ask verify`）を通ってから出す | 2026-11-03（段階39） |
| 手元で全テストを走らせない（CI に任せる）。関係するテストだけ実行する | 2026-11-04（段階46） |
| push・PR・マージは自分が行う | 段階34 以降 |

## 4. 失敗したときの対処

### 4-1. 取得が失敗したとき
1. 失敗の種類を見る: HTTP 403・自動アクセス拒否 → そのページは読まない（回避しない）。「人が開く URL」として答えに添える。HTTP 503・タイムアウト → 時間をおいて**1回だけ**やり直す。
2. 同じ相手先で10回続けて失敗したら、その作業を中断する（相手先への負荷を避ける）。
3. 内容のないごく短い応答（148バイトなど）は、読めた扱いにしない。別の読み方（同じ公式サイトの別ページ）で1回だけ再取得する。
   - 大きさは失敗の印ではない: web-fetch のサブエージェントに頼んだときは、受け取りの文ではなく報告のメッセージを読む。受け取りの文の大きさ(約 148 バイト)は読めなかった印ではない（返事 4、2026-11-29）。
4. 直らなければ、台帳の `readable.note` に「【要確認(日付): 理由】」を書いておく（削除・承認の変更はしない。本人の明示の指示があるときを除く。§2-0）。

### 4-2. CI が赤のとき
1. PR の Checks で赤い項目をクリックし、ログの最後の `FAILED` の行と、その上の `Traceback` を見る。
2. 自分の変更が原因か判断する。**既存テストの期待値を書き換えない・ゴールデンを作り直して合わせない**（落ちたのは挙動が変わった合図）。
3. Claude Code のウィンドウ（`C:\ikimonobiyori`）に、ログの該当部分を貼って「この失敗を直してください（テストの期待値は変えない）」と頼む。
4. 手元で関係するテストだけ: `python -X utf8 -m unittest discover -s tests -p "test_stageNN.py"`。最後の行が `OK`。
5. commit → push（同じブランチ。PR が自動で更新される）→ CI がもう一度回る。

### 4-3. 答えが崩れたとき（作業の事情が出る、冒頭とおすすめが食い違う、出典がない、など）
1. まず回帰テストを実行: `python -X utf8 -m ikimonobiyori.regress`。最後の行 `N/N 件が期待どおり` を見る（約5秒）。外れた質問の ID が出る。
2. 外れなければ、崩れた答えを `regress` の cases.yaml（`ikimonobiyori\data\regress\cases.yaml`）に「既知の崩れ」として足す依頼を Claude Code にする。
3. 答えの検査: `python -X utf8 -m ikimonobiyori.ask verify --out-dir <作業フォルダ> --text <答えのファイル>`。指摘のコードを見る。
4. 最近の変更を `git log --oneline -10` で確認し、原因の部を特定する。
5. 条件を緩めて合わせない。コード側を直す。

## 5. 季節ごとの確認（チェックリスト）
- **11月上旬（毎年）**: 東京都公園協会の紅葉情報（https://www.tokyo-park.or.jp/special/kouyou/index.html）が新しい年の版に変わったか。「最終情報更新日」が今年の日付になっていれば、台帳の「要確認」の印を外す依頼をする。（2026年は11/10ごろ開始の見込み。2026-11-06 時点では令和7年版の最終版のまま。）
- **10月〜12月**: 各地のまつりの期間（紅葉まつり・菊花展・ライトアップ）。年つき・曜日つきで確認できたものだけを `data\observations\festivals.yaml` に足す。前年のページが残っていないか（曜日チェックが見つける）。
- **11月〜3月**: 冬鳥（白鳥・ガンカモ）の飛来。新潟（阿賀野市）・長野（安曇野）・群馬（館林）の飛来数のページが今季の更新になっているか（2026-11-06 時点で館林は3月のまま。要確認）。
- **12月（毎年）**: 年末年始の休園日の読み直し（下の「5-1」）。
- **12月〜2月**: 冬の花（水仙・ロウバイ・梅・河津桜）のイベントの日付（多くは年が明けてから公開）。台帳に冬の花の情報源を足す準備。
- **2月〜4月**: 桜・梅・春の花に向けて、名所の一覧・台帳・写真の事前取得（`guide photos-prefetch --theme 花 --all`）の準備。
- **毎月**: 台帳の健全性点検（段階54 第10部の方法。URL が読めるか、前シーズンのままでないか）。結果は `docs\source-health-YYYY-MM.md`。

### 5-1. 年末年始の休園日の読み直し（毎年12月中旬〜下旬）
「2026年12月28日～2027年1月4日」のように年を書いた休園日は、その年にだけ効きます。過ぎると何もしなくなるので、毎年書き直します。

1. 過ぎたものの一覧を出す: `python -X utf8 -m ikimonobiyori.closed_dates`（通信しない。知らせるだけで、直さない）。`--all` で全部、`--today 2027-12-01` でその日の時点。`tools/check_setup.py` にも「注意」で出ます。
2. 下の公式ページを読む。今年の年末年始と分かる記載（年つきか、日付つきのお知らせで曜日が今年の暦と合うもの）だけを使う。**去年の日付から推測しない。見つからなければ書かない。**
3. `text`・`url`・`checked_on` を書き直す。書く場所は、観察の名所なら `ikimonobiyori/data/observations/spots.yaml` の `closed:`、名所の一覧に無い場所は `ikimonobiyori/data/ask/guide_mode.yaml` の `page_tiers.closed_days.places`。園の中の施設だけの休みは `facility` を書く（場所は消えない）。月で変わる曜日の休み（花菜ガーデンの「12〜2月は毎週水曜日」など）は `text` と別に `monthly` に書く（`label`・`months`・`text`。無休の月は `text: 無休`。公式に書いていない月は書かない。書いていない月は「分からない」とみます）。
4. `python -X utf8 -m unittest discover -s tests -p "test_newyear_20261226.py"` と、来週末のおすすめの資料で確かめる。

| 場所 | 公式ページ（2026年12月に読んだ所） | メモ |
|---|---|---|
| 三溪園 | https://www.sankeien.or.jp/news/ | 「休園日および年末年始の…」のお知らせ。料金のページには年が無い |
| くりはま花の国 | https://www.kanagawaparks.com/kurihama/news/ | お知らせ |
| 東京港野鳥公園 | https://www.tptc.co.jp/park/03_08 | 月曜の決まりは毎年効く |
| 新宿御苑 | https://fng.or.jp/shinjuku/ | 年末年始の閉園日のお知らせ |
| 野川公園 | https://musashinoparks.com/news/ | 「【野川公園】年末年始のお知らせ」（12/1。表は画像なので目で読む）。休むのは自然観察センター・自然観察園など。園内は通常どおり。`closed_days.places` に `part` つきで書く |
| 葛西臨海公園 鳥類園 | https://www.tokyo-park.or.jp/park/kasairinkai/news/index.html | 休むのはウォッチングセンターだけ（公園は常時開園） |
| 北本自然観察公園 | https://www.saitama-shizen.info/event/event.html | 休むのはセンターだけ。開館時間の短縮も見る |
| 花菜ガーデン | https://kana-garden.com/info/ | 「休園日」の欄。12〜2月は毎週水曜も休み |
| 府中市郷土の森博物館 | https://www.fuchu-cpf.or.jp/museum/museum_close.html | 年間休館日情報（日付の一覧） |
| 国営昭和記念公園 | https://www.showakinen-koen.jp/park-information/schedule/ | 1月の第3月曜からの週は、その年の日付にして書く。2027年2月から火曜の休園が加わる（まだ書けていない） |
| 国営武蔵丘陵森林公園 | https://www.ktr.mlit.go.jp/kisha/kisha_03918.pdf | 1月の第3火曜からの週（2028年からは第3月曜）は、その年の日付にして書く。曜日の休みはまだ書けていない |

**聞かれたときの照らし（`ikimonobiyori/year_end_open.py`。2026-12-26）**: 対象の日が 12/28〜1/4（`plan.yaml` の `year_end`）に入ると、資料に節「年末年始の開園」が出ます。
- 休みの場所は、おすすめ・レーダーに出さず「注意」に書きます（場所の行に書いた下書きは照合で止まります: `year_end_closed`）。園の一部だけの休み（`part`）は、その一部の記録だけを使いません。
- 確かめられない場所には「年末年始の開園は未確認です。」がコードで付きます。「確かめた」と言えるのは、公式の休みの決まりに年末年始の期間が書いてあってその日が入っていないときか、開園の記載があるときだけです。曜日の決まりだけ・45 日より前に確かめたもの（仮の値）は未確認です。
- 門や開園時間のない場所（`year_end_open.no_gate`。本人が示した高尾山・本埜白鳥の郷・土肥桜）には付けません。通行止めなどのお知らせがあれば「注意」に書きます。門の有無が分からない場所は足しません（足すのは本人が示したときだけ）。
- 「注意」に書く休みは、おすすめか地図に出る場所と、休みで外した場所だけです（園全体の休みは、休みでなければ資料に載っていた場所。園の一部の休みは、その園が候補にあるとき）。ほかの休みは資料に「書かない」と出ます。
- その場で読んだものは `ask record` の `notice` に「年末年始の開園: 2027年1月2日～2027年1月3日」か「年末年始の休園: 2026年12月29日～2027年1月3日」の形で書きます（公式ページだけ）。園の一部なら `part` も書きます。

年を書いていない決まり（境川遊水地公園・舞岡公園・横浜自然観察の森・神奈川県自然環境保全センター・国営昭和記念公園）は毎年そのまま効きますが、同じときに変わっていないかを見ます。
2026年に公式ページで休園日が見つからなかった所（熱海梅園・寄ロウバイ園・蝋梅の里・秩父ミューズパークの公園そのもの）も、出ていれば足します。

## 送る前の検査(Stop フック。段階72 第1部)

Claude Code では、エージェントが応答を終えるときに `.claude/settings.json` の `hooks.Stop` が `.claude/hooks/stop_check.py`(本体は `ikimonobiyori/stop_hook.py`)を起動する。語と値は `ikimonobiyori/data/ask/final_check.yaml` の `stop_hook`。

- 入力: Stop フックの JSON(`last_assistant_message` = 直前の応答の文、`transcript_path` = 会話の記録の JSONL、`session_id`)。仕様は Claude Code の公式の文書(https://code.claude.com/docs/en/hooks)で確かめた(2026-11-10)。
- 「この回」: 会話の記録の、最後に利用者が打った文から後ろ(道具の結果・コマンドの記録・フック自身の理由の文は利用者の文として扱わない)。
- 止める(`{"decision": "block", "reason": ...}` を標準出力に出す)とき:
  1. この回に `ask answer` を実行していて、直前の応答に送ってはいけない文がある(`ask final-check` と同じ規則 `final_check.check`)。
  2. `ask answer` を 1 回だけ実行し、その出力に「調べる:」「読むページ:」「名所の記録が足りません」「資料が足りません」があるのに、そのあと検索・取得・記録(`WebSearch`・`WebFetch`・`Agent`・`ask record` など)をしていない。
  3. `ask answer` のあとに `ask final-check` を実行していない。
  4. この回に道具を 1 つも使わず、利用者の文が生き物・お出かけの質問の語を含む(一般知識で答えようとしている)。
  理由の文はエージェントへの次の手順(「利用者に聞かずに、公式ページを探して読み、記録し、ask answer を呼び直してください」「最終メッセージを ask final-check に通してください」)。先頭に印「[イキモノビヨリ 送る前の検査]」を付ける。
- 止めない(検査しない)とき:
  - 利用者の文に「イキモノビヨリを使わずに」(`skip_words`)がある回。
  - 仕組み・開発についての質問の回: 利用者の文に `mechanism_words`(仕組み・台帳・検査・コマンド・コード・フック・テスト・指示書・commit・.md など)がある。
  - この回に `ask answer` を実行しておらず、道具を使った回(開発の作業など)。
  - 同じ回(セッションと利用者の文の組)で、すでに `max_blocks_per_turn`(2)回止めた(数はデータ置き場の `logs/stop_hook_state.json`)。
  - 入力・会話の記録が読めない、スクリプトが失敗した(どんな失敗でも終了コード 0 で何も出さない = 通す)。
- テスト: `tests/test_stage72_hook.py`(合成の応答と合成の会話の記録)。
- 手で試す: `echo '{"session_id":"x","transcript_path":"<記録>.jsonl","last_assistant_message":"調べますか?"}' | python -X utf8 .claude/hooks/stop_check.py`

### Codex の入口(2026-12-02 指示書 第1部)

Codex(OpenAI)のフックでも、同じ条件で止める。止める条件の語と値・理由の文・止める回数の上限(`max_blocks_per_turn`)・止めない回は Claude Code と共通(`stop_hook.decide` / `stop_hook.run_turn`)。Codex だけに要る値は `final_check.yaml` の `stop_hook.codex` と `stop_hook.call_log`。

- 入口: `.codex/hooks.json`(プロジェクトのフック)→ UserPromptSubmit は `.codex/hooks/prompt_record.py`、Stop は `.codex/hooks/stop_check.py` → 本体 `ikimonobiyori/codex_hook.py`。フックのコマンドは、作業フォルダから上へ `.codex/hooks/` の入口を探して実行する短い `python -X utf8 -c` の文(Codex はプロジェクトの場所の環境変数を渡さず、作業フォルダがリポジトリの下のフォルダのこともあるため。見つからなければ何もせず終了コード 0。Codex は終了コード 2 を「止める」と読むので、入口のファイルが無いときに Python が 2 で終わる形にしない)。Windows は `commandWindows`(`python`)、ほかは `command`(`python3`)。
- 出力: 止めるときは `{"decision": "block", "reason": "…"}` だけを標準出力に書く(`stop_hook.codex.output: block`。Claude Code の `output: feedback` の形は使わない)。通すときは何も書かない。UserPromptSubmit は何も書かない(書いた文は Codex が文脈に足すため)。どんな失敗でも終了コード 0。
- **判定の方法: (イ) を先に、(ア) は控え**。
  - (イ) 記録に頼らない: UserPromptSubmit のフックが、この回の利用者の文と時刻を `logs/codex_prompts.json`(データ置き場。`prompt_keep` 回まで)に残す。フックの理由の文(`reason_marker` を含む文)・Codex が足す環境の文は残さない。`ask`・`guide` は入口(`python -m ikimonobiyori.ask …`)で、呼び出しを 1 行ずつ `logs/ask_calls.jsonl`(時計の時刻・引数・終了コード・標準エラーに出た「調べる:」などの印。`call_log.keep` 行まで)に残す(`ikimonobiyori/call_log.py`。出力と終了コードは変えない)。Stop のフックは、同じセッション(同じ `turn_id` があればそれ)の利用者の文の時刻のあとの呼び出しを、道具の呼び出しとして並べて判定する。送る文が合格した文・ページの案内の文・出典の文と同じかは、Claude Code と同じくデータ置き場で確かめる。
  - (ア) 会話の記録: 利用者の文の記録が無いときだけ、`transcript_path` を Codex の記録の形(`response_item` の行。利用者の文・`custom_tool_call`/`function_call` と結果・検索)として読む。形は Codex の文書で「安定した約束ではない」とされている。手元の記録は圧縮(`.jsonl.zst`)で、圧縮を解くライブラリは使ってよい一覧に無いので読まない。読めなければ通す。
  - 選んだ理由: Codex の文書(https://learn.chatgpt.com/docs/hooks.md、2026-12-02 に読んだ)が会話の記録の形を約束していない。`turn_id`・`prompt`(UserPromptSubmit)・`last_assistant_message`(Stop)は文書にある入力。
- Claude Code との違い(近い。どちらも厳しい側):
  - 検索・取得(WebSearch・WebFetch)はデータ置き場に残らないので、(イ) では「調べた」に数えない。`ask record`・`guide record-candidate` などの記録が要る。
  - 生きものの語のある利用者の文で、`ask`・`guide` 以外の道具だけを使った回は、(イ) では「道具を使わずに答えた」に見えて止める。
  - 同じデータ置き場を同時に使う別のセッションの `ask` の呼び出しも、時刻が後なら数える(セッションを見分ける名前がコマンドに渡らないため)。
- **Codex の実物では未確認**(2026-12-03 時点。手元のテストは合成の入力だけ): 会話の記録の今の形・アプリ(デスクトップ・IDE の拡張)で Stop・UserPromptSubmit のフックが動くか・承認の手間・フックの `python` のコマンド(`commandWindows` を動かすシェル)が通るか・止め直しが 1 回の答えで使う時間と試行の回数。フックが動かないときは、`docs/guide-mode.md` §4 の「フックが動かない環境」の手順書どおりに進めれば、同じ照合(`ask verify`。読み直しを記録しないまま作り直した資料の検査 `refresh_not_recorded_before_rebuild` などを含む)を通せる。
- 12/2 のあと main で足した検査との関係(2026-12-03 に確かめた): 足した検査は照合(`ask verify`)の中にあり、データ置き場の資料と記録だけで決まるので、Claude Code・Codex のフック・フックが動かない環境で同じに効く。フックは「照合が出した合格の文と同じか」を見るだけなので、照合に通らなかった下書きはどの入口でも止まる(`tests/test_codex_support.py`)。
- テスト: `tests/test_codex_hook.py`(同じ場合を Claude Code の形・Codex の形 (イ)(会話の記録なし)・(ア)(合成の Codex の記録)で作り、同じ判定になることを確かめる。`.codex/hooks.json` の形と、入口を子プロセスで動かす確かめも)。
- 手で試す(データ置き場は写しにする): `echo '{"session_id":"x","turn_id":"t","prompt":"今週末の紅葉は?"}' | python -X utf8 .codex/hooks/prompt_record.py` のあと `echo '{"session_id":"x","turn_id":"t","transcript_path":null,"last_assistant_message":"紅葉は見頃です。"}' | python -X utf8 .codex/hooks/stop_check.py`

## 一般に知られた名所を「未確認」として添える(段階72 第5部。本人の判断 1。2026-11-10)

- 記録: `python -X utf8 -m ikimonobiyori.ask record-unverified --batch u.json`(1 件: `name`・`prefecture` は必須、`city`・`theme`(梅・紅葉など)・`months`(月の数の一覧)は任意)。これ以外の項目(電話・日付・料金・本数など)と、名前に細かい事実らしい書き方があるものは受け付けない。都県が範囲の外(愛知県など)、一部だけが範囲の都県(福島県・新潟県・岐阜県)で範囲の内と確かめられる市町村がないものも受け付けない。置き場所はデータ置き場の `unverified/spots.jsonl`。
- 答え: `ask answer` が、計画・時期と場所・ガイド型の答えの、記録で確かめた候補のあと(出典の見出しの前)に「ほかに知られている名所（今年の情報・出典は未確認）」の節を足す(名前・都県・例年の月だけ。最大 5 件。今回のおすすめ・出典には入れない)。テーマは質問の語(`data/ask/unverified.yaml` の `theme_words`)で合わせる。
- 確かめて格上げ: 節に出した上位 2 件は `ask answer` の「調べる:」に `{"what": "未確認の名所の確認", "where": <名前>}` として出る(Stop フックが、調べずに終えるのを止める)。公式ページを読んで確かめられたら、通常の名所として `ask record` で記録し、`ask record-unverified --verify <名前> --prefecture <都県>` で「確かめ済み」の印を付ける(以後この節に出ない)。確かめた事実が一般知識と違えば、確かめた事実を使う。
- エージェントが足してよいとき: 記録が薄いテーマ・地域の質問(`ask coverage` の件数が少ない都県)で、一般に知られた名所を名前・都県・例年の月だけ足す。

## 知らない地名(段階72 第3部)

- 質問の「○○には」「○○付近」「○○周辺に」の語が、どの辞書(エリア・地域・出発地・名所カタログ・ガイドの名所・観察の名所・知識カードの場所)でも解決できないとき、`ask answer` は既定の出発地や別のエリアの答えにせず、「確認できている公式ページの範囲では、○○の△△の情報はまだ見つかっていません。」と「調べる:」(where に地名)を出す。公式ページを読んで `ask record`(name に地名を含める)すると、次はその事実で答える。
- 大きな地名(霞ヶ浦・印旛沼・相模湖・荒川・利根川)は `data/ask/areas.yaml` の `pending_areas`(範囲・座標は段階73 で Wikidata か公式で確かめて `areas` に移す)。

## 探索範囲の棚卸し(段階72 第4部)

- `python -X utf8 -m ikimonobiyori.ask coverage`: 範囲の都県ごとのテーマ別の件数(Markdown の表)。結果は `docs/coverage.md`。
- 出発地も近場の指定もない質問は、距離の点数を半分にし(`plan.yaml` の `scope.no_origin`)、近い候補の節の見出しを「手軽に楽しむ」にする(「近場で手軽に」の枠は出発地・近場の指定があるときだけ)。今回のおすすめは同じ都県から最大 2 件(候補があるとき)。
- 「遠くても」「エリア全体で」「範囲全体」「どこでも」は、近場の枠を作らず地域ごとの節(`scope.wide.groups`: 東京・神奈川/埼玉・千葉・茨城/栃木・群馬/山梨・長野/静岡/新潟・南東北)。写真つきページも同じ節の見出しを使う。
