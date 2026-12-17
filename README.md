# KITnavi2

金沢工業大学のポータル KITナビ から、未提出の課題と締切、時間割、授業明細を読み取り、Discord に通知する Windows 用のツールです。

- Windows へのサインインやネットワークへの接続のたびに、KITナビを自動で確認して Discord に通知します
- 締切の1時間前には、提出済みかどうかにかかわらず、必ず通知します
- 通知の最後に、PC の中で動く AI が毎回ちがう一言を添えます
- Claude から課題や時間割を質問できる MCP サーバーも付いています

大学の公式ツールではありません。個人が自分用に作ったものです。

> [!IMPORTANT]
> 使う前に、ポータルを自動で読み取ることが大学の規則に反しないか、自分で確認してください。大事な締切は、必ず KITナビ でも確認してください。

## 導入方法

導入のしかたは2通りあります。どちらも、パスワードと Discord の Webhook URL だけは自分で入力します。

| 方法 | 向いている人 | かかる時間 |
|---|---|---|
| [AI に導入してもらう](#ai-に導入してもらう) | Claude Code や Codex を使っている人 | 10分ほど |
| [手動で導入する](#手動で導入する) | 自分で一つずつ進めたい人 | 20分ほど |

### 事前に用意するもの

| もの | 必要なとき |
|---|---|
| Windows 10 か 11 | 常に |
| Python 3.11 以上 | 常に |
| Git | 常に |
| Microsoft Edge | 常に。Windows に最初から入っています |
| Discord のサーバー | 常に。自分しかいないサーバーをおすすめします |
| 大学の VPN | 学外から使うとき |
| Ollama と 約4GB の空き容量 | AI の一言を使うとき |

### AI に導入してもらう

Claude Code や Codex などのコーディング AI に、次のプロンプトを貼り付けるだけで導入が進みます。PowerShell を操作できる状態で、Windows の上で動かしてください。

途中で AI から、資格情報の保存.cmd を開くよう案内があります。そこで KITナビのユーザー名とパスワード、Discord の Webhook URL を自分で入力してください。AI にパスワードを教える必要はありません。

```text
GitHub の https://github.com/RauruOkitani/KITnavi2 を、この Windows PC の C:\Tools\KitNavi に導入してください。README.md の 手動で導入する の手順に沿って進めてください。

守ってほしいこと
- KITナビのユーザー名とパスワード、Discord の Webhook URL を私に聞いたり、表示したり、ファイルやログに書いたりしないでください。資格情報の保存.cmd は私がダブルクリックして自分で入力するので、案内したら入力し終わるまで待ってください
- KITナビは読み取るだけにしてください。ページを短い間隔で何度も開かないでください
- インストールや設定の変更をする前に、何をするかを一言伝えてください

進め方
1. Python 3.11 以上、Git、Microsoft Edge が入っているか確認してください。足りないものは winget で入れてよいか私に聞いてから入れてください
2. リポジトリを C:\Tools\KitNavi に clone し、.venv を作って requirements.txt を入れてください
3. Discord の Webhook URL の作り方を私に案内してから、資格情報の保存.cmd を開くよう伝えてください。私が 1 から 4 まで終えるのを待ってください
4. install_task.ps1 を実行してタスクを登録し、3つのタスクが Ready か Running になっているか確認してください
5. 手動実行.cmd を実行し、少し待ってから log.txt の最後を読んで、取得と Discord への送信が成功したか確認してください。失敗していたら README の 困ったとき を見て直してください
6. AI の一言を使うか私に聞き、使うなら Ollama を入れて gemma3:4b を取得してください
7. Claude Code を使っている場合は、kitnavi_mcp.py を MCP サーバーとして登録するか私に聞いてください
8. 最後に、何を入れて何を登録したかを短くまとめてください
```

### 手動で導入する

#### 1. ダウンロードする

PowerShell を開いて、次のコマンドを順に実行します。例として C:\Tools\KitNavi に置きます。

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

Python や Git が入っていないときは、先に winget で入れます。

```powershell
winget install Python.Python.3.13
```

```powershell
winget install Git.Git
```

Edge をそのまま使うので、playwright install でブラウザを入れる必要はありません。

#### 2. Discord の Webhook URL を作る

Discord で通知を受け取りたいチャンネルの設定を開き、連携サービス、ウェブフック、新しいウェブフックの順に進みます。できたウェブフックの URL をコピーしておきます。

#### 3. 資格情報を保存する

資格情報の保存.cmd をダブルクリックし、番号を選んで入力します。入力した値は Windows の資格情報マネージャーに保存され、ファイルには残りません。

1. KITナビのユーザー名とパスワード
2. Discord の Webhook URL
3. Discord の自分のユーザーID。省略できます。入れるとメンションが付き、スマホに通知が届きます
4. Discord にテストを送る

#### 4. タスクを登録する

```powershell
& .\install_task.ps1
```

取得を行う KIT-Navi-Sync、夜の確認を行う KIT-Navi-Evening、締切前の通知を行う KIT-Navi-Remind の3つを登録します。管理者の権限は要りません。

#### 5. 初めての取得

手動実行.cmd をダブルクリックします。Edge のウィンドウが開き、自動でサインインして取得します。Discord に一覧が届けば導入は完了です。

AI の一言を使うときは [AI の一言を使う](#ai-の一言を使う)、Claude から使うときは [Claude から使う](#claude-から使う) に進んでください。

## 目次

- [導入方法](#導入方法)
- [届く通知の例](#届く通知の例)
- [できること](#できること)
- [安全のための仕組み](#安全のための仕組み)
- [KITナビから読み取るもの](#kitナビから読み取るもの)
- [動きの流れ](#動きの流れ)
  - [全体の図](#全体の図)
  - [取得の本体 kitnavi_sync.py](#取得の本体-kitnavi_syncpy)
  - [サインインと取得 Session.run](#サインインと取得-sessionrun)
  - [KITナビを読む collect](#kitナビを読む-collect)
  - [通知と一言 notify_discord](#通知と一言-notify_discord)
  - [締切1時間前の通知 kitnavi_remind.py](#締切1時間前の通知-kitnavi_remindpy)
  - [夜の確認 evening_check](#夜の確認-evening_check)
- [締切1時間前の通知](#締切1時間前の通知)
- [AI の一言を使う](#ai-の一言を使う)
- [Claude から使う](#claude-から使う)
- [使い方](#使い方)
- [設定 config.json](#設定-configjson)
- [ファイルの構成](#ファイルの構成)
- [困ったとき](#困ったとき)
- [アンインストール](#アンインストール)

## 届く通知の例

その日に初めて取得できたときは、締切と授業の一覧が届きます。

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

2回目からは、3日以内の締切と、前回からの変化が届きます。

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

3日以内の課題をすべて出し終えていれば、そのことだけを伝える短い通知が届きます。

締切まで1時間を切った課題は、提出済みかどうかにかかわらず通知が届きます。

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

| 機能 | 内容 |
|---|---|
| 朝の一覧 | その日初めて取得できたときに、今日まで、明日まで、3日以内の締切と、今日と明日の授業を Discord に送る |
| 毎回の通知 | 2回目以降も取得のたびに、3日以内の締切、提出済みになった課題、新しい課題や締切の変更を送る |
| 締切1時間前の通知 | 締切まで1時間を切った課題を、未提出も提出済みも必ず送る |
| AI の一言 | 通知の最後に、Ollama で作った一言を付ける。毎回ちがう文になる |
| 夜の確認 | 21時になっても一度も取得できていなければ通知する |
| Windows の通知 | 未提出の件数と、一番近い締切 |
| MCP サーバー | Claude から課題、時間割、授業明細を質問できる。今すぐの取得も頼める |

時間割は、ポータルの時間割のページから時限、科目、教室、教室変更を読み取り、授業明細からその日の回と内容を付け加えます。

締切は、課題の詳細にある提出期間の終わりです。プロジェクトデザイン実践のように本当の期限が表示されない科目は、次の講義の前日 23:59 を締切と推定し、締切は推定と書き添えます。

## 安全のための仕組み

- **読み取るだけ**: KITナビでは読み取るだけです。提出、送信、削除、設定変更のボタンは押しません
- **ページを開く回数を抑える**: 前回から3時間たつまでは取得しません。一度読んだ提出期間や授業明細は記録しておき、変わったときか7日ごとにだけ読み直します。5分ごとに動く締切前の通知は、KITナビを開かず、取得済みの結果を読むだけです
- **パスワードをファイルに残さない**: ユーザー名とパスワードは Windows の資格情報マネージャーに保存します。ファイルにもログにも書きません
- **アカウントロックを防ぐ**: 自動サインインに一度失敗すると、それ以降の自動サインインを止めます
- **AI に課題名を渡さない**: 一言を作る AI には、件数と残り時間だけを渡します。課題名、科目名、授業内容は渡しません。AI は PC の中で動くので、外部には何も送りません
- **個人の情報を公開しない**: 取得した結果、ログ、設定、Edge のプロファイルは .gitignore で除外しています

KITナビの画面の作りが変わると、動かなくなることがあります。取得した締切が常に正しいとは限りません。

## KITナビから読み取るもの

KITナビで開くページと、そこから読み取る内容です。読み取りは kitnavi_scrape.py の関数が行います。ここにないページは開きません。

| 関数 | 開くページ | 読み取る内容 |
|---|---|---|
| read_timetable | ポータルの時間割 | 今日から7日分の日付、時限、科目、教員、教室、教室変更などの注記と、時限の欄の外に表示されるその日の行事 |
| open_kitnavi | ポータル上部の KITナビ タブ | サインインが続いているか |
| green_subjects | KITナビの時間割のマス | 履修中の科目名と、講義ページを開くための番号 |
| dashboard_rows | 課題状況照会 | 今学期の課題の科目、種類、課題名、提出期間の開始と終了、提出状況。自己点検は除く |
| open_lecture | 科目の講義ページ | 授業明細の各回の講義日、授業形態、内容、方法と、課題へのリンク |
| read_dialog | 未提出の課題の詳細 | 提出期間の開始と終了。学籍番号と氏名の行は読み飛ばす |
| collect | 上のすべて | 上の関数を順に呼び、締切の推定と、読み取れなかった科目の記録を加えてまとめる |

ページを開く回数を減らすため、提出期間と授業明細は state.json に記録します。課題の詳細は、提出期間が前回と変わったときだけ開き直します。講義ページは、未提出の課題の詳細が必要なときか、7日ごとにだけ開きます。

### 読み取った結果

collect の結果は result.json に保存します。

| 項目 | 内容 |
|---|---|
| tasks | 未提出の課題。科目、課題名、提出期間、締切、締切が推定かどうか |
| submitted | 提出済みの課題 |
| timetable | 7日分の時間割と、授業明細から付け加えたその日の回と内容 |
| schedule | 小テスト、試験、発表などがある今後の授業 |
| subjects | 履修中の科目 |
| unreachable | 読み取れなかった科目と、その理由 |

### 通知を作る関数

通知は kitnavi_sync.py の関数が result.json から作ります。この段階では KITナビにアクセスしません。

| 関数 | 作るもの |
|---|---|
| daily_message | その日最初の通知。今日まで、明日まで、3日以内の締切と、今日と明日の授業 |
| run_message | 2回目以降の通知。3日以内の締切、提出済みになった課題、前回からの変化 |
| comment_facts | AI に渡す状況。曜日、時間帯、件数、残り時間、授業の数だけで、課題名や科目名は含めない |
| add_comment | comment_ai.py に一言を頼み、通知の最後に付ける |
| evening_check | 夜になっても一度も取得できていないときの通知 |

締切前の通知は kitnavi_remind.py の関数が result.json から作ります。こちらも KITナビにはアクセスしません。

| 関数 | 作るもの |
|---|---|
| due_items | 締切まで60分以内の課題。未提出も提出済みも選ぶ。締切を過ぎたものは選ばない |
| remind_key | 通知済みかどうかを見分けるキー。課題と締切から作るので、締切が変われば別の通知になる |
| message | 締切前の通知の文面。残り時間、提出済みか未提出か、取得の時刻 |

## 動きの流れ

図はどれもアクティビティ図です。角の丸い枠が開始と終了、ひし形が分岐、四角が処理を表します。枠の中の英語の名前は、その処理を行う関数です。

### 全体の図

3つのタスクが、それぞれ別の処理を起動します。KITナビを開くのは kitnavi_sync.py だけで、ほかは取得済みの結果を読むだけです。

```mermaid
flowchart LR
    subgraph sched[タスク スケジューラ]
        T1["KIT-Navi-Sync<br>サインインや<br>接続のとき"]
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

タスクか手動実行.cmd で起動してから、ウィンドウを閉じるまでの流れです。手動実行のときは、前回から3時間たったかどうかを確認しません。

```mermaid
flowchart TD
    A(["起動"]) --> EV{"--evening<br>付きか"}
    EV -- はい --> EC["夜の確認へ<br>evening_check"]
    EV -- いいえ --> L{"ウィンドウが<br>開いているか<br>take_lock"}
    L -- 開いている --> RQ(["開いている<br>ウィンドウに<br>任せて終了"])
    L -- 開いていない --> DUE{"前回から<br>3時間たったか<br>is_due"}
    DUE -- まだ --> N1(["何もしない"])
    DUE -- たった --> RE{"ポータルに<br>つながるか<br>reachable"}
    RE -- つながらない --> N2(["何もしない<br>VPN 未接続"])
    RE -- つながる --> SV["専用の<br>Edge を開く<br>serve"]
    SV --> RUN["サインインして<br>取得して通知<br>Session.run"]
    RUN --> MIN["ウィンドウを<br>最小化して待つ"]
    MIN --> W{"次の実行を<br>頼まれたか"}
    W -- 頼まれた --> DUE2{"is_due"}
    DUE2 -- たった --> RUN
    DUE2 -- まだ --> MIN
    W -- "閉じられた<br>12時間たった" --> END(["終了"])
```

その日まだ一度も取得できていなければ、is_due は3時間を待たず、30分おきに試します。

### サインインと取得 Session.run

```mermaid
flowchart TD
    A(["Session.run"]) --> SI{"サインイン<br>済みか<br>find_signed_in"}
    SI -- 済み --> COL
    SI -- まだ --> AU{"自動サインイン<br>できたか<br>auto_signin"}
    AU -- できた --> COL
    AU -- "パスワード<br>が違う" --> STOP["以後の自動<br>サインインを<br>止めて通知"]
    STOP --> WS
    AU -- "停止中<br>失敗した" --> WS{"手動の<br>サインイン待ち<br>wait_signin"}
    WS -- "20分たった" --> E1(["終了"])
    WS -- された --> COL["KITナビを読む<br>collect"]
    COL --> OK{"取得<br>できたか"}
    OK -- "サインイン<br>切れ" --> WS
    OK -- 失敗 --> RT{"1回目か"}
    RT -- はい --> TOP["ポータルの<br>トップに戻る"] --> COL
    RT -- いいえ --> FAIL["失敗を<br>Discord に通知"] --> E1
    OK -- できた --> WR["結果を保存<br>write_result"]
    WR --> NR["Windows の通知<br>notify_result"]
    NR --> ND["Discord に通知<br>notify_discord"]
    ND --> E2(["終了"])
```

結果は result.json と 最新の結果.md に保存します。

### KITナビを読む collect

kitnavi_scrape.py の collect が、ページを読む関数を順に呼びます。講義ページは必要なときだけ開きます。

```mermaid
flowchart TD
    A(["collect"]) --> TT["ポータルの<br>時間割 7日分<br>read_timetable"]
    TT --> KN["KITナビの<br>タブを開く<br>open_kitnavi"]
    KN --> GS["履修中の科目<br>green_subjects"]
    GS --> DB["課題状況照会で<br>2回検索<br>dashboard_rows"]
    DB --> SP["未提出と<br>提出済みに<br>分ける"]
    SP --> NEED{"読み直す<br>科目があるか"}
    NEED -- ない --> BUILD
    NEED -- ある --> LEC["その科目の<br>講義ページ<br>open_lecture"]
    LEC --> RD["未提出課題の<br>提出期間<br>read_dialog"]
    RD --> MORE{"次の科目が<br>あるか"}
    MORE -- ある --> LEC
    MORE -- ない --> BUILD{"締切を<br>推定する<br>科目か"}
    BUILD -- はい --> EST["次の講義の<br>前日 23:59"]
    BUILD -- いいえ --> REAL["提出期間の<br>終わり"]
    EST --> RES(["result を返す"])
    REAL --> RES
```

### 通知と一言 notify_discord

kitnavi_sync.py の notify_discord と、comment_ai.py の generate の流れです。

```mermaid
flowchart TD
    A(["notify_discord"]) --> F{"今日初めての<br>通知か"}
    F -- はい --> DM["今日、明日、<br>3日以内の<br>締切と授業<br>daily_message"]
    F -- いいえ --> RM["3日以内の締切<br>新しい提出済み<br>前回からの変化<br>run_message"]
    DM --> AC["一言を頼む<br>add_comment"]
    RM --> AC
    AC --> FA["件数と残り時間<br>だけを渡す<br>comment_facts"]
    FA --> ON{"Ollama が<br>動いているか<br>ensure_running"}
    ON -- いいえ --> FB["用意した文から<br>選ぶ"]
    ON -- はい --> GEN["語り手を<br>1人選び<br>AI が書く<br>generate"]
    GEN --> ACC{"使える文か<br>acceptable"}
    ACC -- 使える --> SEND
    ACC -- 使えない --> TR{"4回<br>試したか"}
    TR -- まだ --> GEN
    TR -- 試した --> FB
    FB --> SEND["Discord に送る"]
    SEND --> SV(["送れたら<br>state.json に<br>記録"])
```

acceptable は、決まり文句、課題と関係のない話、状況にない数字、英語、直近12回と似た文を不採用にします。

### 締切1時間前の通知 kitnavi_remind.py

```mermaid
flowchart TD
    A(["5分ごとに起動"]) --> ON{"remind が<br>true か"}
    ON -- いいえ --> E1(["何もしない"])
    ON -- はい --> LD["result.json を<br>読み込む"]
    LD --> DU["締切まで<br>60分以内の課題<br>未提出も<br>提出済みも<br>due_items"]
    DU --> NEW{"未通知の<br>課題があるか<br>remind_key"}
    NEW -- ない --> E1
    NEW -- ある --> MS["残り時間と<br>提出状況を書く<br>message"]
    MS --> SD{"Discord に<br>送れたか"}
    SD -- 送れた --> REC(["remind.json に<br>記録"])
    SD -- 送れない --> E2(["記録せず終了<br>5分後に再送"])
```

### 夜の確認 evening_check

```mermaid
flowchart TD
    A(["毎日21時"]) --> H{"21時を<br>過ぎているか"}
    H -- いいえ --> E(["何もしない<br>翌朝に遅れて<br>動いたとき"])
    H -- はい --> OK{"今日一度でも<br>取得できたか"}
    OK -- できた --> E2(["何もしない"])
    OK -- まだ --> SENT{"今日もう<br>通知したか"}
    SENT -- した --> E2
    SENT -- まだ --> D(["最後に取得<br>できた時刻と<br>理由を通知"])
```

## 締切1時間前の通知

タスク KIT-Navi-Remind が5分ごとに kitnavi_remind.py を起動し、締切まで1時間を切った課題を Discord に送ります。導入方法のタスクの登録で一緒に登録されるので、ほかの準備は要りません。

- **提出済みでも必ず送る**: 未提出も提出済みも送り、どちらなのかを書き添えます
- **KITナビは開かない**: 最後に取得した result.json を読むだけです。提出したかどうかはその取得時点のものなので、通知の最後に取得の時刻を書きます
- **同じ通知を二度送らない**: 通知した課題は remind.json に記録します。締切が変わった場合は、新しい締切の1時間前にもう一度送ります
- **送れなければ再送する**: Discord に送れなかったときは記録せず、5分後に送り直します
- **スリープしていたとき**: 締切より前に復帰すれば、その時点の残り時間を書いて送ります。締切を過ぎたものは送りません
- **メンション**: 未提出の課題があるときだけ付けます

送信せずに内容だけ確認したいときは、時刻を指定して試せます。

```powershell
.\.venv\Scripts\python.exe kitnavi_remind.py --dry-run --now "2026-12-23 23:00"
```

使わないときは config.json の remind を false にします。

## AI の一言を使う

通知の最後の一言は、PC の中で動く [Ollama](https://ollama.com/) で作ります。料金はかかりません。Ollama が動いていないときや、うまく作れなかったときは用意した文から選ぶので、通知が止まることはありません。

1. https://ollama.com/download から Ollama をインストールします。winget install Ollama.Ollama でも入れられます
2. モデルをダウンロードします。約3.4GB です

```powershell
ollama pull gemma3:4b
```

3. 手動実行.cmd で試します。一言が付いていれば使えています

GPU があれば1秒ほどで作れます。GPU がないと時間がかかります。使わないときは config.json の comment を false にします。

### 一言の作り方

- 毎回、語り手を1人選んで演じさせます。天気予報士、駅の構内アナウンス、こたつで寝ている猫など21人います
- AI に渡すのは、曜日、時間帯、締切の件数、一番近い締切までの残り時間、提出済みになった件数、今日の授業の数だけです
- 順調です、その調子、のような決まり文句や、課題と関係のない話、状況にない数字を書いた文は不採用にして作り直します
- 直近12回の一言と似た文も不採用にするので、同じような一言が続きません
- すべて提出済みのときは、急かさない言い方にします

## Claude から使う

kitnavi_mcp.py は標準入出力で動く MCP サーバーです。Claude Code に登録するコマンドは次のとおりです。

```powershell
claude mcp add kitnavi --scope user -- C:\Tools\KitNavi\.venv\Scripts\python.exe C:\Tools\KitNavi\kitnavi_mcp.py
```

| ツール | 内容 |
|---|---|
| list_tasks | 未提出の課題と締切。期間や科目で絞り込める。提出済みも見られる |
| timetable | 取得した日から7日分の時間割と授業内容 |
| lectures | 科目ごとの授業明細 |
| fetch_now | 今すぐ取得する。前回から10分以内なら読み直さない |

どの回答にも取得時刻が付きます。読むのは result.json と state.json だけです。

質問の例です。

- 今週締切の課題を教えて
- 明日の授業と教室は？
- 線形代数の次の授業の内容は？

## 使い方

| ファイル | 役割 |
|---|---|
| 手動実行.cmd | 今すぐ取得して通知する |
| 再サインイン.cmd | KITナビのウィンドウを前面に出し、サインインされたら続けて取得する |
| 試し実行.cmd | 取得はするが Discord には送らず、送る内容を画面に表示する |
| 資格情報の保存.cmd | 資格情報の保存と、テストの送信 |

実行すると、次のファイルがこのフォルダーに作られます。どれも個人の情報を含むので、.gitignore で除外しています。

| ファイル | 内容 |
|---|---|
| profile フォルダー | KITナビ専用の Edge のプロファイル |
| state.json | 前回の実行時刻、読み取った提出期間、授業明細、時間割の記録、直近の一言 |
| result.json、最新の結果.md | 前回の取得結果 |
| log.txt | 実行の記録 |
| remind.json | 締切前に通知した課題の記録 |
| config.json | 設定。なければ初めての実行で作られる |

## 設定 config.json

config.example.json を参考にしてください。

| 項目 | 意味 | 既定値 |
|---|---|---|
| min_interval_hours | 前回からこの時間がたつまでは、自動では取得しない | 3 |
| retry_minutes_until_first_success | その日まだ取得できていないときに再試行する間隔、分 | 30 |
| reach_wait_seconds | ポータルにつながるまで待つ秒数 | 180 |
| signin_wait_minutes | 手動のサインインを待つ分数 | 20 |
| keep_window_hours | ウィンドウを残しておく時間 | 12 |
| refresh_days | 授業明細を読み直す間隔の日数 | 7 |
| estimate_subjects | 締切を推定する科目 | プロジェクトデザイン実践 |
| auto_signin | 自動サインインをするか | true |
| discord_user_id | メンションする自分の Discord のユーザーID | 空 |
| evening_hour | 夜の確認をする時刻 | 21 |
| comment | 通知に AI の一言を付けるか | true |
| comment_model | 一言を作る Ollama のモデル | gemma3:4b |
| remind | 締切の前に通知するか。提出済みの課題も通知する | true |
| remind_minutes | 締切の何分前から通知するか | 60 |

時限の開始時刻は kitnavi_sync.py の PERIOD_START にあります。1限 8:40、2限 10:35、3限 13:15、4限 15:10、5限 17:05 です。

## ファイルの構成

| ファイル | 役割 |
|---|---|
| kitnavi_sync.py | 本体。いつ取得するかを決め、取得して通知する |
| kitnavi_scrape.py | KITナビのページを読み取る |
| kitnavi_signin.py | 自動サインイン |
| kitnavi_secrets.py | 資格情報マネージャーへの保存、読み出し、削除 |
| kitnavi_remind.py | 締切1時間前の通知 |
| comment_ai.py | Ollama で一言を作る |
| discord_notify.py | Discord に送る |
| notify.py | Windows の通知 |
| kitnavi_mcp.py | Claude 用の MCP サーバー |
| install_task.ps1 | タスク スケジューラへの登録と解除 |

## 困ったとき

| 症状 | 確認すること |
|---|---|
| 何も起きない | log.txt の最後を見る。前回から3時間たっていないか、ポータルにつながっていないことが多い |
| 自動サインインが止まった | パスワードを変えた場合は、資格情報の保存.cmd の1番で保存し直すと再開する |
| 学内で Discord に届かない | Windows のプロキシ設定で、設定を自動的に検出する がオンになっているか確認する |
| 一言がいつも似た文になる | Ollama が動いているか確認する。動いていないと用意した文から選ぶ |
| 学内で ollama pull が止まる | 学外のネットワークでダウンロードするか、何度かやり直す |
| 締切がおかしい | KITナビで確認する。締切は推定と付いたものは目安 |
| 提出したのに締切前の通知で未提出と出る | 最後の取得より後に提出した課題は未提出と表示される。通知の最後にある取得の時刻を確認する |

## アンインストール

3つのタスクをまとめて解除します。

```powershell
& .\install_task.ps1 -Uninstall
```

資格情報マネージャーに保存した値を削除します。

```powershell
.\.venv\Scripts\python.exe kitnavi_secrets.py remove-kit
```

```powershell
.\.venv\Scripts\python.exe kitnavi_secrets.py remove-discord
```

最後にフォルダーを削除します。

## 謝辞

ログインの手順は、[kit-portal-mcp](https://github.com/kusakabe1222/kit-portal-mcp) を参考にしました。

## ライセンス

MIT ライセンスです。詳しくは LICENSE を見てください。
