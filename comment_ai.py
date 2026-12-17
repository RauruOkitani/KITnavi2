"""通知の最後に付ける一言コメントを、PC の中の Ollama で作る。

  python comment_ai.py     今の result.json から一言を3つ作って見せる。Discord には送らない

Ollama は http://127.0.0.1:11434 で動く。動いていなければ ollama serve を起こす。
AI に渡すのは、曜日、時間帯、締切の件数、一番近い締切までの残り時間、
提出済みになった件数、今日の授業の数だけ。課題名や授業内容は渡さない。
直近のコメントと似た文は捨てて作り直す。どうしても作れなければ、用意した文から選ぶので通知は止まらない。
"""
from __future__ import annotations

import difflib
import json
import os
import random
import re
import shutil
import subprocess
import time
import urllib.request

OLLAMA = "http://127.0.0.1:11434"
DEFAULT_MODEL = "gemma3:4b"
KEEP = 12  # 覚えておく直近のコメントの数

# 毎回ちがう語り手を1人選んで演じさせ、文の型が似ないようにする
ANGLES = [
    "スポーツ実況のアナウンサー", "天気予報士", "料理番組の先生", "RPG の村人", "気さくな古い友人",
    "三日後の自分", "ことわざ好きの祖父", "駅の構内アナウンス", "深夜ラジオの DJ", "こたつで寝ている猫",
    "宇宙管制センターの係員", "将棋の解説者", "植物の観察日記を書く小学生", "コンビニの店員", "独り言の多い探偵",
    "釣り船の船長", "時代劇の侍", "図書館の司書", "競馬の実況", "博物館の音声ガイド", "カーナビの案内音声",
]
RECENT_SHOWN = 4  # 題材がかぶっていないか比べる直近の一言の数
# 一言に1つは入っていてほしい語。どれも無ければ課題と関係ない話とみなす
ON_TOPIC = ["課題", "締切", "締め切", "〆切", "提出", "レポート", "宿題", "授業", "講義", "期限", "未提出", "あと",
            "時間", "ノート", "勉強", "答案", "原稿", "残り", "片付", "仕上", "取りかか", "取り掛か", "手をつけ",
            "終わ", "出した", "出し終", "完成", "済み"]
ZEN_DIGITS = str.maketrans("０１２３４５６７８９", "0123456789")

BANNED = ["順調", "その調子", "頑張", "がんば", "お疲れ", "ファイト", "きっと", "くすっ", "ひとこと", "課題の山"]

FALLBACK = [
    "締切は逃げないけど、こっちが先に片付けると気分がいい",
    "今日の自分、なかなか段取り上手かもしれない",
    "課題の山は、登り始めると案外なだらか",
    "提出ボタンの手触りを思い出しておこう",
    "未来の自分が、今の自分にそっと会釈している",
    "コーヒー1杯ぶんの集中で、1件は動かせる",
    "カレンダーが静かなうちに、一歩だけ先回り",
    "今日の天気は、ところにより締切のち晴れ",
    "やることリストも、たまには空を見たがっている",
    "小さく始めたものほど、気づけば終わっている",
    "締切の足音より先に、こちらから会いに行こう",
    "ノートを開くまでが一番重い。開けば勝ち",
    "提出済みの数だけ、週末が少し広くなる",
    "画面の向こうの教授も、たぶんコーヒーを飲んでいる",
    "今の一手が、三日後の余裕に化ける",
    "あと少しのところで休むのも、作戦のうち",
    "課題とは、未来の自分への置き手紙である",
    "今日は、明日の自分に貸しを作る日",
    "一行書けば、二行目は勝手についてくる",
    "締切前夜の自分に、楽をさせてあげよう",
]
# 出し終えているのに、まだ残っていると言う答えを見分ける語
STILL_LEFT = ["まだ残", "まだ終わ", "終わってねぇ", "終わってない", "残ってる", "まだ出して", "出してない", "まだだろ"]


def _http(path: str, body: dict | None = None, timeout: float = 5) -> dict:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(OLLAMA + path, data=data, method="POST" if data else "GET",
                                 headers={"Content-Type": "application/json"})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # 学内のプロキシを通さない
    with opener.open(req, timeout=timeout) as r:
        return json.loads(r.read() or b"{}")


def _ollama_exe() -> str | None:
    found = shutil.which("ollama")
    if found:
        return found
    p = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Ollama", "ollama.exe")
    return p if os.path.exists(p) else None


def ensure_running(wait_s: float = 20) -> bool:
    """Ollama が応えるか。応えなければ ollama serve を裏で起こして待つ。"""
    try:
        _http("/api/version")
        return True
    except Exception:
        pass
    exe = _ollama_exe()
    if not exe:
        return False
    flags = 0x00000008 | 0x00000200 | 0x08000000  # DETACHED_PROCESS, NEW_PROCESS_GROUP, NO_WINDOW
    try:
        subprocess.Popen([exe, "serve"], creationflags=flags, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True)
    except OSError:
        return False
    end = time.time() + wait_s
    while time.time() < end:
        time.sleep(1)
        try:
            _http("/api/version")
            return True
        except Exception:
            pass
    return False


def clean(text: str) -> str:
    """AI の答えから一言だけを取り出す。"""
    line = next((ln.strip() for ln in (text or "").split("\n") if ln.strip()), "")
    line = re.sub(r"^(一言|コメント|ひとこと)\s*[:：]\s*", "", line)
    line = line.strip(" 　\"'「」『』“”*_`>")
    return line[:70]


def too_similar(text: str, recent: list[str]) -> bool:
    return any(difflib.SequenceMatcher(None, text, r).ratio() > 0.55 for r in recent)


def words(text: str) -> set[str]:
    """題材の目安になる語。漢字2字以上かカタカナ3字以上のまとまり。"""
    return set(re.findall(r"[一-龥]{2,}|[ァ-ヴー]{3,}", text))


def same_motif(text: str, recent: list[str], facts: dict | None = None) -> bool:
    """直近の一言と同じ語を使っていれば、題材がかぶったとみなす。状況に出てくる語は除く。"""
    given = words(" ".join(f"{k} {v}" for k, v in (facts or {}).items()) + " " + " ".join(ON_TOPIC))
    return bool((words(text) - given) & set().union(*(words(r) for r in recent[-RECENT_SHOWN:]), set()))


def acceptable(text: str, recent: list[str], facts: dict | None = None) -> bool:
    done = (facts or {}).get("3日以内の未提出") == "0件"
    if not (6 <= len(text) <= 70):
        return False
    if any(b in text for b in BANNED):
        return False
    if not re.search(r"[ぁ-んァ-ン一-龥]", text):  # 日本語でない答えは捨てる
        return False
    if re.search(r"[A-Za-z]{2,}", text):  # 英語が混ざった答えも捨てる
        return False
    if not any(w in text for w in ON_TOPIC):  # 課題と関係ない話は捨てる
        return False
    if done and any(w in text for w in STILL_LEFT):
        return False  # 出し終えているのに、まだ残っていると言う答えは捨てる
    if facts is not None:  # 状況に無い数字を書いた答えは捨てる
        given = set(re.findall(r"\d+", " ".join(map(str, facts.values()))))
        if set(re.findall(r"\d+", text.translate(ZEN_DIGITS))) - given:
            return False
    return not too_similar(text, recent + FALLBACK) and not same_motif(text, recent, facts)


def prompt(facts: dict, angle: str, examples: list[str]) -> str:
    """直近の一言は見せない。見せると小さいモデルはかえって口調や例えを真似るので、似た文はこちらで捨てる。
    代わりに用意した文から毎回ちがう3つを、軽さの見本として見せる。見本に似すぎた答えは acceptable で捨てる。"""
    lines = "\n".join(f"- {k}: {v}" for k, v in facts.items())
    shown = "\n".join(f"- {e}" for e in examples)
    return (
        f"あなたは{angle}です。課題に追われる大学生ひとりに、{angle}らしい言い回しで短く話しかけます。\n"
        "相手の今の状況:\n"
        f"{lines}\n"
        f"軽さの見本。言い回しは真似せず、自分の言葉で:\n{shown}\n"
        "決まり:\n"
        "- 日本語で1文、40字以内。前置き、説明、引用符は付けない\n"
        "- 順調です、その調子、頑張って、のような励ましの決まり文句は使わない\n"
        "- 話題は相手の課題、締切、提出のこと。状況のどれか1つを語り手らしく面白がる。軽い冗談で、説教しない\n"
        "- 数字を書くなら状況にある数字だけ。英語は使わない\n"
        f"- {mood(facts)}\n"
        "ひとこと:"
    )


def mood(facts: dict) -> str:
    """状況に合わせた向き。小さいモデルは条件分けを読み違えるので、こちらで1つに決めて渡す。"""
    if facts.get("3日以内の未提出", "0件") == "0件":
        if facts.get("前回の確認から提出済みになった", "0件") != "0件":
            return "相手はついさっき課題を出し終えたところ。ねぎらうか、ひと息つく楽しみを言う。課題を急かさない"
        return "相手は3日以内の課題を全部出し終えている。暇なことを面白がるか、遊び心のある一言。課題を急かさない"
    if facts.get("今日が締切の未提出", "0件") != "0件":
        return "今日が締切の課題が残っている。焦らせすぎず、ちょっとだけ急がせる"
    return "未提出が残っている。さりげなく背中を押す"


def generate(facts: dict, recent: list[str], *, model: str = DEFAULT_MODEL, tries: int = 4,
             log=print) -> tuple[str, str]:
    """(一言, どこから) を返す。どこからは ai か fallback。"""
    if ensure_running():
        angles = random.sample(ANGLES, min(tries, len(ANGLES)))  # 作り直すときは別の語り手にする
        for i in range(tries):
            angle = angles[i % len(angles)]
            try:
                r = _http("/api/generate", {
                    "model": model, "prompt": prompt(facts, angle, random.sample(FALLBACK, 3)), "stream": False,
                    "keep_alive": "2m",
                    "options": {"temperature": 1.05, "top_p": 0.95, "num_predict": 80,
                                "seed": random.randint(1, 2**31 - 1)}}, timeout=180)
            except Exception as e:
                log(f"一言の生成に失敗した: {type(e).__name__} {e}")
                break
            text = clean(r.get("response", ""))
            if acceptable(text, recent, facts):
                return text, "ai"
            log(f"一言を作り直す {i + 1} {angle}: {text}")
    else:
        log("Ollama が動いていないので、用意した一言を使う")
    pool = [f for f in FALLBACK if not too_similar(f, recent) and not same_motif(f, recent)] or FALLBACK
    return random.choice(pool), "fallback"


def remember(state: dict, text: str) -> None:
    state["comments"] = (state.get("comments") or [])[-(KEEP - 1):] + [text]


if __name__ == "__main__":
    import datetime as dt
    import sys
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import kitnavi_sync as kn
    r = kn.load_json(kn.RESULT_JSON, {})
    st = kn.load_json(kn.STATE, {})
    recent = list(st.get("comments") or [])
    facts = kn.comment_facts(r, dt.datetime.now(), 0)
    print("状況:", json.dumps(facts, ensure_ascii=False))
    for _ in range(3):
        t0 = time.time()
        text, src = generate(facts, recent)
        recent.append(text)
        print(f"{time.time() - t0:5.1f}s {src}: {text}")
