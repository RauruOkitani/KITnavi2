# KITnavi2

金沢工業大学のポータル KITナビ から、未提出の課題と締切、時間割、授業明細を読み取り、Discord で知らせる Windows 用のツールです。

- PC にサインインしたり、ネットワークにつないだりするたびに自動で確かめて、Discord に知らせます
- 締切の1時間前には、提出済みかどうかにかかわらず、かならず知らせます
- 知らせの最後に、PC の中で動く AI が毎回ちがう一言を添えます
- Claude から、課題や時間割を聞ける MCP サーバーも付いています

大学の公式のツールではありません。個人が自分のために作ったものです。

> [!IMPORTANT]
> 使う前に、ポータルを自動で読むことが大学のきまりに反しないか、自分で確かめてください。大事な締切は、かならず KITナビ で確かめてください。

## 目次

- [届く知らせの例](#届く知らせの例)
- [できること](#できること)
- [安全のための作り](#安全のための作り)
- [KITナビから読み取るもの](#kitナビから読み取るもの)
- [動きの流れ](#動きの流れ)
  - [全体の図](#全体の図)
  - [取得の本体 kitnavi_syncpy](#取得の本体-kitnavi_syncpy)
  - [サインインと取得 Sessionrun](#サインインと取得-sessionrun)
  - [KITナビを読む collect](#kitナビを読む-collect)
  - [知らせと一言 notify_discord](#知らせと一言-notify_discord)
  - [締切1時間前の知らせ kitnavi_remindpy](#締切1時間前の知らせ-kitnavi_remindpy)
  - [夜の確認 evening_check](#夜の確認-evening_check)
- [必要なもの](#必要なもの)
- [入れ方](#入れ方)
- [締切1時間前の知らせ](#締切1時間前の知らせ)
- [AI の一言を使う](#ai-の一言を使う)
- [Claude から使う](#claude-から使う)
- [使い方](#使い方)
- [設定 config.json](#設定-configjson)
- [ファイルの構成](#ファイルの構成)
- [困ったとき](#困ったとき)
- [外し方](#外し方)

## 届く知らせの例

その日に初めて取れたときは、締切と授業の一覧が届きます。

```
KITナビ  12/17 水

今日まで  1件
`23:59`  線形代数（未提出）
　　第11週 演習課題

3日以内  1件
`12/19 金 12:00`  プロジェクトデザイン実践
　　試作検証活動まとめ  締切は推定

今日の授業
`3限`  線形代数  21-301
　　第11回 固有値と固有ベクトル

> 締切は逃げないけど、こっちが先に片付けると気分がいい
```

2回目からは、3日以内の締切の状況と、前回からの変化が届きます。

```
KITナビ  12/17 水 20:12
3日以内の締切  1件
`12/19 金 12:00`  プロジェクトデザイン実践
　　試作検証活動まとめ  締切は推定

提出済みになった  1件
線形代数
　　第11週 演習課題

> 一行書けば、二行目は勝手についてくる
```

3日以内の課題を全部出していれば、3日以内の課題はすべて提出済みです、と届きます。

締切まで1時間を切ると、提出済みの課題もふくめて届きます。

```
締切まで1時間  12/17 水 23:00
`23:59 あと59分`  線形代数  未提出
　　第11週 演習課題
`23:59 あと59分`  英語コミュニケーション  提出済み
　　Unit 8 リスニング課題

未提出 1件、提出済み 1件
提出したかどうかは 12/17 20:12 の取得の時点です
```

## できること

| 機能 | 中身 |
|---|---|
| Discord の朝の一覧 | その日初めて取れたときに、今日まで、明日まで、3日以内の締切と、今日と明日の授業を送る |
| Discord の毎回の知らせ | 2回目からも毎回、3日以内の締切、提出済みになった課題、新しい課題や締切の変更を送る |
| 締切1時間前の知らせ | 締切まで1時間を切った課題を、未提出も提出済みもかならず送る |
| AI の一言 | 知らせの最後に、Ollama で作った一言を付ける。毎回ちがう文になる |
| Discord の夜の確認 | 21時になっても一度も取れていなければ知らせる |
| Windows の通知 | 件数と一番近い締切 |
| MCP サーバー | Claude から課題、時間割、授業明細を聞ける。今すぐの取得も頼める |

時間割は、ポータルの時間割のページから時限、科目、教室、教室変更を読み、授業明細のその日の回と内容を付けます。

締切は、課題の詳細にある提出期間の終わりです。プロジェクトデザイン実践のように本当の期限が出ない科目は、次の講義の前日 23:59 を締切と推定し、締切は推定と印を付けます。

## 安全のための作り

- **見るだけ**: KITナビでは読むだけです。提出、送信、削除、設定変更のボタンは押しません
- **ページを開く回数を控える**: 前回から3時間たつまでは取得しません。一度読んだ提出期間や授業明細は控えておき、変わったときか7日ごとにだけ読み直します。5分ごとに動く締切前の知らせは、KITナビを開かず、取得した結果を読むだけです
- **パスワードはファイルに残さない**: ユーザ名とパスワードは Windows の資格情報マネージャーに入れます。ファイルにもログにも書きません
- **アカウントロックを防ぐ**: 自動サインインに一度失敗すると、それ以降の自動サインインを止めます
- **AI に課題名を渡さない**: 一言を作る AI には、件数と残り時間だけを渡します。課題名、科目名、授業内容は渡しません。AI は PC の中で動くので、外には何も送りません
- **個人の情報は公開しない**: 取得した結果、ログ、設定、Edge のプロファイルは .gitignore で外してあります

ページの作りが変わると動かなくなります。取得した締切がいつも正しいとは限りません。

## KITナビから読み取るもの

KITナビで開くページと、そこから読み取るものです。読み取りは kitnavi_scrape.py の関数が行います。ここに無いページは開きません。

| 関数 | 開くページ | 読み取るもの |
|---|---|---|
| read_timetable | ポータルの時間割 | 今日から7日分の日付、時限、科目、教員、教室、教室変更などの注記と、時限の欄の外に出るその日の行事 |
| open_kitnavi | ポータル上部の KITナビ タブ | サインインが続いているか |
| green_subjects | KITナビの時間割のマス | 履修中の科目の名前と、講義ページを開くための番号 |
| dashboard_rows | 課題状況照会 | 今学期の課題の科目、種類、課題名、提出期間の開始と終了、提出状況。自己点検は除く |
| open_lecture | 科目の講義ページ | 授業明細の各回の講義日、授業の形、内容、方法と、課題へのリンク |
| read_dialog | 未提出の課題の詳細 | 提出期間の開始と終了。学籍番号と氏名の行は読み捨てる |
| collect | 上のすべて | 上の関数を順に呼び、締切の推定と、読めなかった科目の記録を加えてまとめる |

ページを開く回数を減らすため、提出期間と授業明細は state.json に控えます。課題の詳細は、提出期間が前回と変わったときだけ開き直します。講義ページは、未提出の課題の詳細が要るときか、7日ごとにだけ開きます。

### 読み取った結果

collect の結果は result.json に書きます。

| 項目 | 中身 |
|---|---|
| tasks | 未提出の課題。科目、課題名、提出期間、締切、締切が推定かどうか |
| submitted | 提出済みの課題 |
| timetable | 7日分の時間割と、授業明細から付けたその日の回と内容 |
| schedule | 小テスト、試験、発表などがある、これからの授業 |
| subjects | 履修中の科目 |
| unreachable | 読めなかった科目と、その理由 |

### 知らせを作る関数

知らせは kitnavi_sync.py の関数が result.json から作ります。KITナビには触りません。

| 関数 | 作るもの |
|---|---|
| daily_message | その日最初の知らせ。今日まで、明日まで、3日以内の締切と、今日と明日の授業 |
| run_message | 2回目からの知らせ。3日以内の締切、提出済みになった課題、前回からの変化 |
| comment_facts | AI に渡す状況。曜日、時間帯、件数、残り時間、授業の数だけで、課題名や科目名は入れない |
| add_comment | comment_ai.py に一言を頼み、知らせの最後に付ける |
| evening_check | 夜になっても一度も取れていないときの知らせ |

締切前の知らせは kitnavi_remind.py の関数が result.json から作ります。こちらも KITナビには触りません。

| 関数 | 作るもの |
|---|---|
| due_items | 締切まで60分以内の課題。未提出も提出済みも選ぶ。締切を過ぎたものは選ばない |
| remind_key | 知らせたかどうかを見分ける鍵。課題と締切から作るので、締切が変われば別の知らせになる |
| message | 締切前の知らせの文。残り時間、提出済みか未提出か、取得の時刻 |

## 動きの流れ

図はどれもアクティビティ図です。角の丸い枠が始まりと終わり、ひし形が分かれ道、四角が処理です。枠の中の英語の名前は、その処理をする関数です。

### 全体の図

3つのタスクが、それぞれ別の流れを起こします。KITナビを開くのは kitnavi_sync.py だけで、ほかは取得した結果を読むだけです。

```mermaid
flowchart LR
    subgraph sched[タスク スケジューラ]
        T1["KIT-Navi-Sync<br>サインイン、ロック解除<br>ネットワーク接続のとき"]
        T2["KIT-Navi-Evening<br>毎日21時"]
        T3["KIT-Navi-Remind<br>5分ごと"]
    end
    T1 --> S["kitnavi_sync.py"]
    T2 -- "--evening" --> S
    T3 --> R["kitnavi_remind.py"]
    S <--> K[("KITナビ")]
    S --> J[("result.json<br>state.json")]
    S --> C["comment_ai.py"]
    C <--> O[("Ollama")]
    J --> R
    J --> M["kitnavi_mcp.py"]
    M <--> CL["Claude"]
    S --> D(["Discord"])
    R --> D
```

### 取得の本体 kitnavi_sync.py

タスクか手動実行.cmd で起きてから、窓を閉じるまでの流れです。手動実行のときは、3時間たったかどうかを見ません。

```mermaid
flowchart TD
    A(["起動"]) --> EV{"--evening か"}
    EV -- はい --> EC["evening_check<br>夜の確認へ"]
    EV -- いいえ --> L{"窓がもう開いているか<br>take_lock"}
    L -- 開いている --> RQ(["開いている窓に<br>頼んで終わる"])
    L -- 開いていない --> DUE{"前回から3時間たったか<br>is_due"}
    DUE -- まだ --> N1(["何もしない"])
    DUE -- たった --> RE{"ポータルに届くか<br>reachable"}
    RE -- 届かない --> N2(["何もしない<br>VPN につながっていない"])
    RE -- 届く --> SV["専用の Edge を開く<br>serve"]
    SV --> RUN["サインインして取得し<br>知らせる<br>Session.run"]
    RUN --> MIN["窓を最小化して待つ"]
    MIN --> W{"次の実行を頼まれたか"}
    W -- 頼まれた --> DUE2{"is_due"}
    DUE2 -- たった --> RUN
    DUE2 -- まだ --> MIN
    W -- "窓が閉じた<br>12時間たった" --> END(["終わる"])
```

今日まだ一度も取れていなければ、is_due は3時間を待たずに30分あけて試します。

### サインインと取得 Session.run

```mermaid
flowchart TD
    A(["Session.run"]) --> SI{"サインインしているか<br>find_signed_in"}
    SI -- している --> COL
    SI -- していない --> AU{"自動サインインできたか<br>auto_signin"}
    AU -- 入れた --> COL
    AU -- パスワードが違う --> STOP["自動サインインを止めて<br>Discord で知らせる"]
    STOP --> WS
    AU -- "止めてある<br>入れなかった" --> WS{"手でサインインされたか<br>20分待つ wait_signin"}
    WS -- されない --> E1(["終わる"])
    WS -- された --> COL["KITナビを読む<br>kitnavi_scrape.collect"]
    COL --> OK{"取れたか"}
    OK -- サインインが切れていた --> WS
    OK -- 失敗した --> RT{"1回目か"}
    RT -- はい --> TOP["ポータルのトップに戻る"] --> COL
    RT -- いいえ --> FAIL["失敗を<br>Discord で知らせる"] --> E1
    OK -- 取れた --> WR["result.json と<br>最新の結果.md に書く<br>write_result"]
    WR --> NR["Windows の通知<br>notify_result"]
    NR --> ND["Discord に知らせる<br>notify_discord"]
    ND --> E2(["終わる"])
```

### KITナビを読む collect

kitnavi_scrape.py の collect が、ページを読む関数を順に呼びます。講義ページは、要るときだけ開きます。

```mermaid
flowchart TD
    A(["collect"]) --> TT["ポータルの時間割 7日分<br>read_timetable"]
    TT --> KN["KITナビ タブを開く<br>open_kitnavi"]
    KN --> GS["履修中の科目<br>green_subjects"]
    GS --> DB["課題状況照会を2回検索<br>dashboard_rows"]
    DB --> SP["未提出と提出済みに<br>分ける"]
    SP --> NEED{"読み直す科目があるか"}
    NEED -- ない --> BUILD
    NEED -- ある --> LEC["その科目の講義ページ<br>open_lecture"]
    LEC --> RD["未提出の課題の提出期間<br>read_dialog"]
    RD --> MORE{"次の科目があるか"}
    MORE -- ある --> LEC
    MORE -- ない --> BUILD{"締切を推定する科目か"}
    BUILD -- はい --> EST["次の講義の前日 23:59"]
    BUILD -- いいえ --> REAL["提出期間の終わり"]
    EST --> RES(["result を返す"])
    REAL --> RES
```

### 知らせと一言 notify_discord

kitnavi_sync.py の notify_discord と、comment_ai.py の generate の流れです。

```mermaid
flowchart TD
    A(["notify_discord"]) --> F{"今日初めての知らせか"}
    F -- はい --> DM["今日、明日、3日以内の<br>締切と授業<br>daily_message"]
    F -- いいえ --> RM["3日以内の締切<br>提出済みになった課題<br>前回からの変化<br>run_message"]
    DM --> AC["一言を頼む<br>add_comment"]
    RM --> AC
    AC --> FA["件数と残り時間だけを<br>渡す<br>comment_facts"]
    FA --> ON{"Ollama が動いているか<br>ensure_running"}
    ON -- いいえ --> FB["用意した文から選ぶ"]
    ON -- はい --> GEN["語り手を1人選んで<br>AI に頼む<br>generate"]
    GEN --> ACC{"使える文か<br>acceptable"}
    ACC -- 使える --> SEND
    ACC -- 捨てる --> TR{"4回試したか"}
    TR -- まだ --> GEN
    TR -- 試した --> FB
    FB --> SEND["Discord に送る"]
    SEND --> SV(["送れたら<br>state.json に控える"])
```

acceptable は、決まり文句、課題と関係ない話、状況に無い数字、英語、直近12回と似た文を捨てます。

### 締切1時間前の知らせ kitnavi_remind.py

```mermaid
flowchart TD
    A(["5分ごとに起きる"]) --> ON{"remind が true か"}
    ON -- いいえ --> E1(["何もしない"])
    ON -- はい --> LD["result.json を読む"]
    LD --> DU["締切まで60分以内の課題<br>未提出も提出済みも<br>due_items"]
    DU --> NEW{"まだ知らせていない<br>課題があるか<br>remind_key"}
    NEW -- ない --> E1
    NEW -- ある --> MS["残り時間と<br>提出済みか未提出かを<br>書く<br>message"]
    MS --> SD{"Discord に送れたか"}
    SD -- 送れた --> REC(["remind.json に控える"])
    SD -- 送れない --> E2(["控えずに終わる<br>5分後に送り直す"])
```

### 夜の確認 evening_check

```mermaid
flowchart TD
    A(["毎日21時"]) --> H{"21時を過ぎているか"}
    H -- いいえ --> E(["何もしない<br>翌朝に遅れて動いたとき"])
    H -- はい --> OK{"今日一度でも取れたか"}
    OK -- 取れた --> E2(["何もしない"])
    OK -- まだ --> SENT{"今日もう知らせたか"}
    SENT -- 知らせた --> E2
    SENT -- まだ --> D(["最後に取れた時刻と<br>理由を<br>Discord で知らせる"])
```

## 必要なもの

| もの | いつ要るか |
|---|---|
| Windows 10 か 11 | いつも |
| Python 3.11 以上 | いつも |
| Microsoft Edge | いつも |
| Discord のサーバーと Webhook | いつも。自分しかいないサーバーをおすすめします |
| 大学の VPN | 学外から使うとき |
| Ollama と 約4GB の空き | AI の一言を使うとき |

## 入れ方

好きな場所に置きます。例として C:\Tools\KitNavi に置く場合です。

```powershell
git clone https://github.com/RauruOkitani/KITnavi2 C:\Tools\KitNavi
```

```powershell
cd C:\Tools\KitNavi
```

```powershell
python -m venv .venv
```

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Edge をそのまま使うので、playwright install でブラウザを入れる必要はありません。

### 資格情報の保存

資格情報の保存.cmd をダブルクリックし、番号を選んで入れます。

1. KITナビのユーザ名とパスワード
2. Discord の Webhook URL。チャンネルの設定 → 連携サービス → ウェブフック で作ります
3. Discord の自分のユーザーID。なくてもかまいません。入れるとメンションが付き、スマホに通知が届きます
4. Discord にテストを送る

### タスクの登録

```powershell
& .\install_task.ps1
```

取得の KIT-Navi-Sync、夜の確認の KIT-Navi-Evening、締切前の知らせの KIT-Navi-Remind の3つを登録します。管理者の権限は要りません。

### 初めての取得

手動実行.cmd をダブルクリックします。Edge の窓が開き、自動でサインインして取得します。Discord に一覧が届けば準備は終わりです。

## 締切1時間前の知らせ

タスク KIT-Navi-Remind が5分ごとに kitnavi_remind.py を動かし、締切まで1時間を切った課題を Discord に送ります。入れ方のタスクの登録で一緒に登録されるので、ほかの準備は要りません。

- **提出済みでもかならず送る**: 未提出も提出済みも送り、どちらなのかを書き添えます
- **KITナビは開かない**: 最後に取得した result.json を読むだけです。提出したかどうかはその取得の時点のものなので、知らせの最後に取得の時刻を書きます
- **二度送らない**: 知らせた課題は remind.json に控えます。締切が変われば、新しい締切の1時間前にまた送ります
- **送れなければ送り直す**: Discord に送れなかったときは控えず、5分後に送り直します
- **スリープしていたとき**: 締切より前に起きれば、その時点で残り時間を書いて送ります。締切を過ぎたものは送りません
- **メンション**: 未提出があるときだけ付けます

送らずに中身を見るときは、時刻を決めて試せます。

```powershell
.\.venv\Scripts\python.exe kitnavi_remind.py --dry-run --now "2026-12-23 23:00"
```

使わないときは config.json の remind を false にします。

## AI の一言を使う

知らせの最後の一言は、PC の中で動く [Ollama](https://ollama.com/) で作ります。お金はかかりません。Ollama が動いていないときや、うまく作れなかったときは、用意した文から選ぶので、知らせが止まることはありません。

1. https://ollama.com/download から Ollama を入れる
2. モデルを取ってくる。約3.4GB です

```powershell
ollama pull gemma3:4b
```

3. 手動実行.cmd で試す。一言が付いていれば使えています

GPU があれば1秒ほどで作れます。GPU が無いと時間がかかります。使わないときは config.json の comment を false にします。

### 一言の作り方

- 毎回、語り手を1人選んで演じさせます。天気予報士、駅の構内アナウンス、こたつで寝ている猫など21人います
- AI に渡すのは、曜日、時間帯、締切の件数、一番近い締切までの残り時間、提出済みになった件数、今日の授業の数だけです
- 順調です、その調子、のような決まり文句や、課題と関係ない話、状況に無い数字を書いた文は捨てて作り直します
- 直近12回の一言と似た文も捨てるので、同じような一言が続きません
- 全部提出済みのときは、急かさない言い方にします

## Claude から使う

kitnavi_mcp.py は標準入出力の MCP サーバーです。Claude Code に登録するコマンドは次のとおりです。

```powershell
claude mcp add kitnavi --scope user -- C:\Tools\KitNavi\.venv\Scripts\python.exe C:\Tools\KitNavi\kitnavi_mcp.py
```

| 道具 | 中身 |
|---|---|
| list_tasks | 未提出の課題と締切。期間や科目で絞れる。提出済みも見られる |
| timetable | 取得した日から7日分の時間割と授業内容 |
| lectures | 科目ごとの授業明細 |
| fetch_now | 今すぐ取得する。前回から10分以内なら読み直さない |

どの答えにも取得時刻が付きます。読むのは result.json と state.json だけです。

聞き方の例です。

- 今週締切の課題を教えて
- 明日の授業と教室は？
- 線形代数の次の授業の内容は？

## 使い方

| ファイル | 役目 |
|---|---|
| 手動実行.cmd | 今すぐ取得して知らせる |
| 再サインイン.cmd | KITナビの窓を前に出し、サインインされたら続けて取得する |
| 試し実行.cmd | 取得はするが、Discord には送らず、送る内容を画面に出す |
| 資格情報の保存.cmd | 資格情報の保存とテストの送信 |

実行すると、次のファイルがこのフォルダーにできます。どれも個人の情報を含むので、.gitignore で外してあります。

| ファイル | 中身 |
|---|---|
| profile フォルダー | KITナビ専用の Edge のプロファイル |
| state.json | 前回の実行時刻、読んだ提出期間、授業明細、時間割の控え、直近の一言 |
| result.json、最新の結果.md | 前回の結果 |
| log.txt | 実行の記録 |
| remind.json | 締切前に知らせた課題の控え |
| config.json | 設定。無ければ初めての実行で作る |

## 設定 config.json

config.example.json を参考にしてください。

| 項目 | 意味 | 既定 |
|---|---|---|
| min_interval_hours | この時間以内なら自動では取得しない | 3 |
| retry_minutes_until_first_success | その日まだ取れていないときの再試行の間隔、分 | 30 |
| reach_wait_seconds | ポータルに届くまで待つ秒数 | 180 |
| signin_wait_minutes | 手でのサインインを待つ分数 | 20 |
| keep_window_hours | 窓を残しておく時間 | 12 |
| refresh_days | 授業明細を読み直す間隔の日数 | 7 |
| estimate_subjects | 締切を推定する科目 | プロジェクトデザイン実践 |
| auto_signin | 自動サインインをするか | true |
| discord_user_id | メンションする自分の Discord のユーザーID | 空 |
| evening_hour | 夜の確認をする時刻 | 21 |
| comment | 知らせに AI の一言を付けるか | true |
| comment_model | 一言を作る Ollama のモデル | gemma3:4b |
| remind | 締切の前に知らせるか。提出済みの課題も知らせる | true |
| remind_minutes | 締切の何分前から知らせるか | 60 |

時限の開始時刻は kitnavi_sync.py の PERIOD_START にあります。1限 8:40、2限 10:35、3限 13:15、4限 15:10、5限 17:05 です。

## ファイルの構成

| ファイル | 役目 |
|---|---|
| kitnavi_sync.py | 本体。いつ取得するかを決め、取得して知らせる |
| kitnavi_scrape.py | KITナビのページを読む |
| kitnavi_signin.py | 自動サインイン |
| kitnavi_secrets.py | 資格情報マネージャーへの保存、読み出し、削除 |
| kitnavi_remind.py | 締切1時間前の知らせ |
| comment_ai.py | Ollama で一言を作る |
| discord_notify.py | Discord に送る |
| notify.py | Windows の通知 |
| kitnavi_mcp.py | Claude 用の MCP サーバー |
| install_task.ps1 | タスク スケジューラへの登録と解除 |

## 困ったとき

| こんなとき | 見るところ |
|---|---|
| 何も起きない | log.txt の最後を見る。前回から3時間たっていないか、ポータルに届かないことが多い |
| 自動サインインが止まった | パスワードを変えたなら、資格情報の保存.cmd の1番で保存し直すと再開する |
| 学内で Discord に届かない | Windows のプロキシの設定で、設定を自動的に検出する がオンか確かめる |
| 一言がいつも同じような文になる | Ollama が動いているか確かめる。動いていないと用意した文から選ぶ |
| 学内で ollama pull が止まる | 学外のネットワークで取ってくるか、何度かやり直す |
| 締切がおかしい | KITナビで確かめる。締切は推定と付いたものは目安 |
| 出したのに締切前の知らせで未提出と出る | 最後の取得より後に出した課題は未提出と出る。知らせの最後の取得の時刻を見る |

## 外し方

3つのタスクをまとめて外します。

```powershell
& .\install_task.ps1 -Uninstall
```

資格情報マネージャーに入れた値を消します。

```powershell
.\.venv\Scripts\python.exe kitnavi_secrets.py remove-kit
```

```powershell
.\.venv\Scripts\python.exe kitnavi_secrets.py remove-discord
```

最後にフォルダーを消します。

## 謝辞

ログインの手順は、[kit-portal-mcp](https://github.com/kusakabe1222/kit-portal-mcp) を参考にしました。

## ライセンス

MIT ライセンスです。LICENSE を見てください。
