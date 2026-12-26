"""Android のウィジェットを PC の仮想スマホで端から端まで動かし、画面の文字で合否を決める。だめなら終了コード 1。

使い方: python .claude/skills/verify/emu.py <作業用の空のフォルダ> [--keep]
  --keep  終わっても仮想スマホとサーバーを止めない（手で触りたいとき。次の回は残した仮想スマホを使う）
要るもの: gradle が PATH に、ANDROID_HOME に emulator と system-images;android-36;default;x86_64、/dev/kvm を使えること。
画面の写しと記録は <フォルダ> に残る（市場のデータが写るので、リポジトリに入れない）。
"""
from __future__ import annotations

import hashlib
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
SDK = Path(os.environ["ANDROID_HOME"])
IMAGE = "system-images;android-36;default;x86_64"
AVD, PORT = "mkt", 5580
ADB = [str(SDK / "platform-tools/adb"), "-s", f"emulator-{PORT}"]  # つないである本物のスマホには決して触らない
APK = REPO / "android/app/build/outputs/apk/emu/app-emu.apk"
ID = "mkt.widget:id/"


def adb(*args: str, timeout: int = 60) -> str:
    return subprocess.run([*ADB, *args], capture_output=True, text=True, timeout=timeout, check=False).stdout


def shell(cmd: str) -> str:
    return adb("shell", cmd)


def nodes() -> list[dict]:
    """いま画面にあるもの。画面が動いていて取れなければ空。"""
    out = adb("exec-out", "uiautomator dump /dev/tty")
    end = out.rfind("</hierarchy>")
    if end < 0:
        return []
    return [n.attrib for n in ET.fromstring(out[out.index("<?xml"): end + 12]).iter("node")]


def find(ns: list[dict] | None = None, **want: str) -> dict | None:
    """属性が正規表現に当たる最初のもの（例 text="ADD", rid="…:id/refresh"）。画面を読むのに約 2 秒かかるので、続けて探すときは ns を渡す。"""
    keys = {"rid": "resource-id", "desc": "content-desc", "cls": "class"}
    for n in nodes() if ns is None else ns:
        if all(re.search(v, n.get(keys.get(k, k), "")) for k, v in want.items()):
            return n
    return None


def wait(what: str, f, seconds: float = 30):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if r := f():
            return r
        time.sleep(0.5)
    raise AssertionError(f"{seconds:.0f} 秒待っても：{what}")


def tap(n: dict) -> None:
    x1, y1, x2, y2 = map(int, re.findall(r"\d+", n["bounds"]))
    shell(f"input tap {(x1 + x2) // 2} {(y1 + y2) // 2}")


def text(name: str) -> str:
    n = find(rid=f"^{ID}{name}$")
    return n["text"] if n else ""


def widget_is(label: str, header: str) -> bool:
    ns = {n["resource-id"]: n["text"] for n in nodes() if n["resource-id"].startswith(ID)}
    return ns.get(ID + "refresh") == label and bool(re.search(header, ns.get(ID + "header", "")))


def top_activity() -> str:
    return "\n".join(ln for ln in shell("dumpsys activity activities").splitlines() if "ResumedActivity" in ln)


def home() -> None:
    """ウィジェットの見えるホーム画面へ（1 ページ目に入りきらず 2 ページ目に置かれるので、見えなければ次のページへ送る）。"""
    def there():
        if "launcher" not in top_activity():
            shell("input keyevent HOME")
            time.sleep(1)  # 開きかけの画面があとから前に出ることがあるので、少し置いてから見る
            return False
        if find(rid=f"^{ID}refresh$"):
            return True
        shell("input swipe 1200 1500 150 1500 200" if find(rid="workspace") else "input keyevent HOME")
        time.sleep(1)
        return False
    wait("ウィジェットの見えるホーム画面に戻らない", there, 20)


class Run:
    def __init__(self, work: Path):
        self.work, self.shots, self.emu, self.booted = work, 0, None, False

    def shot(self, name: str) -> None:
        self.shots += 1
        png = subprocess.run([*ADB, "exec-out", "screencap", "-p"], capture_output=True, timeout=60, check=False).stdout
        (self.work / f"{self.shots:02d}_{name}.png").write_bytes(png)

    # --- サーバー
    def server_up(self) -> None:
        env = {**os.environ, "PY": sys.executable}
        with open(self.work / "up.log", "a") as log:  # 裏に残る子が出力をつかむので、パイプでは待たない
            subprocess.run([HERE / "up.sh", self.work / "srv"], check=True, env=env, stdout=log, stderr=log, timeout=120)

    def server_signal(self, sig: int) -> None:
        os.kill(int((self.work / "srv/server.pid").read_text()), sig)

    def server_down(self) -> None:
        self.server_signal(signal.SIGKILL)
        time.sleep(1)

    def hits(self) -> int:
        return (self.work / "srv/server.log").read_text().count('"GET /api/widget')

    # --- 仮想スマホ
    def boot(self) -> None:
        if f"emulator-{PORT}\tdevice" in subprocess.run([ADB[0], "devices"], capture_output=True, text=True, check=False).stdout:
            adb("uninstall", "mkt.widget")  # --keep で残したものを使う。前のアプリとウィジェットは消してから
            shell("am force-stop com.android.launcher3")  # 消した版の置き場所を覚えていて「Can't load widget」になることがある
            adb("logcat", "-b", "all", "-c")
            return
        if not os.access("/dev/kvm", os.R_OK | os.W_OK):
            raise AssertionError("/dev/kvm を使えない。sudo usermod -aG kvm $USER のあと、ログインし直す（PC の再起動が確実）")
        avds = subprocess.run([SDK / "emulator/emulator", "-list-avds"], capture_output=True, text=True, check=False).stdout.split()
        if AVD not in avds:
            subprocess.run([SDK / "cmdline-tools/latest/bin/avdmanager", "create", "avd", "-n", AVD, "-k", IMAGE,
                            "-d", "pixel_8_pro"], input="no\n", text=True, check=True, stdout=subprocess.DEVNULL)
        with open(self.work / "emulator.log", "w") as log:
            self.emu = subprocess.Popen(
                [SDK / "emulator/emulator", "-avd", AVD, "-port", str(PORT), "-no-window", "-no-audio", "-no-boot-anim",
                 "-no-snapshot", "-wipe-data", "-memory", "2560", "-gpu", "swiftshader_indirect", "-no-metrics"],
                stdout=log, stderr=log)
        wait("仮想スマホが起動しない", lambda: self._alive() and shell("getprop sys.boot_completed").strip() == "1", 180)

    def _alive(self) -> bool:
        if self.emu.poll() is not None:
            raise AssertionError("仮想スマホが落ちた：" + (self.work / "emulator.log").read_text()[-600:])
        return True

    def close(self) -> None:
        if self.emu:
            adb("emu", "kill")
            try:
                self.emu.wait(30)
            except subprocess.TimeoutExpired:
                self.emu.kill()
        for p in ("server", "proxy"):
            try:
                os.kill(int((self.work / f"srv/{p}.pid").read_text()), signal.SIGKILL)
            except (OSError, ValueError):
                pass


def place(r: Run) -> None:
    """アプリを入れ、ホーム画面の長押し → Widgets → MKT → ADD で置く。置くと、数字とニュースが出る。"""
    # 「ファイル」アプリから入れた形にする（自動更新の 1 回目に確認が出るかに関わる）
    assert "Success" in adb("install", "-r", "-i", "com.android.documentsui", str(APK), timeout=120), "APK が入らない"
    shell("input keyevent HOME")

    def placed():
        # いま出ている画面から次の一手を決める。起動したては一覧がひとりでに閉じることがあり、そのときは長押しからやり直しになる
        # Android の「置いた」という記録は置く動きの途中で出て、そこでホームを押すと取り消されるので、画面に見えたことで決める
        ns = nodes()
        if find(ns, rid="launcher3:id/workspace$") and find(ns, rid=f"^{ID}refresh$"):
            return True
        if n := find(ns, rid="widget_add_button", desc="MKT"):
            tap(n)
            time.sleep(2)  # 表示が動いている途中の位置を押すと外れる。外れたら次の回で押し直す
        elif n := find(ns, cls="WidgetCell$", desc="^MKT widget"):
            if int(re.findall(r"\d+", n["bounds"])[1]) > 1500:  # 画面の下にはみ出しているので上へ送る
                shell("input swipe 672 2400 672 1400 500")
            else:
                tap(n)
            time.sleep(1.5)
        elif n := find(ns, text="^MKT$", rid="app_title") or find(ns, text="^Widgets$", cls="TextView$", rid="bubble_text"):
            tap(n)
            time.sleep(1.5)  # 「MKT」は押すたびに開閉するので、開く動きの途中でまた押さない
        elif find(ns, rid="workspace"):
            if "provider=ProviderId" in shell("dumpsys appwidget | grep 'provider=.*mkt.widget'"):
                time.sleep(1)  # 置いている途中
            else:
                shell("input swipe 672 1500 672 1500 1000")
        return False
    wait("長押し → Widgets → MKT → ADD で置けない", placed, 90)
    wait("置いたのに時刻と「↻ 更新」が出ない", lambda: widget_is("↻ 更新", r"^MKT  \d\d/\d\d \d\d:\d\d$"))
    rows = text("indices").split("\n")
    assert len(rows) == 8 and not any("取得できず" in x for x in rows), f"数字がそろっていない：{rows}"
    assert find(rid=f"^{ID}line$", text="^・"), "ニュースが出ていない"


def refresh(r: Run) -> None:
    """「↻ 更新」を続けて 2 回押すと、2 回ともサーバーに届き、アプリの画面は開かない。"""
    before = r.hits()
    for i in (1, 2):
        tap(wait("ボタンが無い", lambda: find(rid=f"^{ID}refresh$", text="更新$")))
        wait(f"{i} 回目に押した分がサーバーに届かない", lambda i=i: r.hits() >= before + i, 15)
    wait("「更新中…」のまま戻らない", lambda: widget_is("↻ 更新", r"\d\d:\d\d$"), 15)
    assert "OpenTerminal" not in top_activity(), "更新を押したらアプリが開いた"


def periodic(r: Run) -> None:
    """30 分ごとの仕事が予約されていて、動かすと取りに行く（本物のスマホで Android がいつ動かすかは、ここでは分からない）。"""
    assert re.search(r"/2 mkt\.widget/\.RefreshJob", shell("dumpsys jobscheduler mkt.widget")), "予約が無い"
    before = r.hits()
    shell("cmd jobscheduler run -f mkt.widget 2")
    wait("仕事を動かしても取りに来ない", lambda: r.hits() > before, 20)


def open_headline(i: int) -> None:
    adb("logcat", "-c")
    lines = wait("見出しが無い", lambda: [n for n in nodes() if n["resource-id"] == ID + "line"][i:])
    tap(lines[0])
    wait(f"{i + 1} 本目の記事を開こうとしない",
         lambda: re.search(r"START .*act=android\.intent\.action\.VIEW dat=https?:", adb("logcat", "-d")), 10)
    wait("記事の画面が前に出ない", lambda: not re.search("launcher|mkt.widget", top_activity()), 15)
    home()


def article(r: Run) -> None:
    """見出しを続けて 2 本押すと、2 本ともそれぞれの記事を開く（前の記事が前に出るだけ、にならない）。"""
    open_headline(0)
    open_headline(1)


def terminal(r: Run) -> None:
    """数字を押すと、アプリの中に端末の画面が出る。端末を開いたあとでも、見出しを押せば記事が開く。"""
    tap(wait("数字が無い", lambda: find(rid=f"^{ID}indices$")))
    wait("端末の画面が出ない", lambda: "OpenTerminal" in top_activity() and find(text="主要 ニュース|^GO$"), 25)
    r.shot("端末の画面")
    home()
    open_headline(0)


def cut(r: Run) -> None:
    """サーバーが落ちると「つながらず」と理由と「↻ 再接続」。前の数字は残る。"""
    before = text("indices")
    assert "SP500" in before
    r.server_down()
    tap(find(rid=f"^{ID}refresh$"))
    wait("「つながらず」と「↻ 再接続」にならない", lambda: widget_is("↻ 再接続", r"つながらず\n\d\d:\d\d つなげない"), 25)
    assert text("indices") == before, "前の数字が消えた"


def reconnect_while_cut(r: Run) -> None:
    """落ちたまま「↻ 再接続」を押しても、アプリは開かず、また「↻ 再接続」に戻る。"""
    tap(find(rid=f"^{ID}refresh$", text="再接続"))
    wait("見えない画面が開かない", lambda: "Reconnect" in top_activity(), 5)
    wait("見えない画面が閉じない", lambda: "Reconnect" not in top_activity(), 10)
    wait("「↻ 再接続」に戻らない", lambda: widget_is("↻ 再接続", "つながらず"), 25)
    assert "OpenTerminal" not in top_activity(), "再接続を押したらアプリが開いた"


def app_while_cut(r: Run) -> None:
    """落ちたままアプリを開くと、黒い画面でなく案内が出る。サーバーが戻ると、触らなくても端末が出る。"""
    shell("am force-stop mkt.widget")  # 前の画面が残っていると読み込み直さないので、開き直す
    shell("am start -n mkt.widget/.OpenTerminal")
    wait("案内が出ない", lambda: find(text="Tailscale につないでいます…"), 15)
    r.shot("つなぎ直しの案内")
    r.server_up()
    wait("サーバーが戻っても端末が出ない", lambda: find(text="主要 ニュース|^GO$"), 40)
    home()
    wait("アプリを開いたのにウィジェットが戻らない", lambda: widget_is("↻ 更新", r"\d\d:\d\d$"), 30)


class BadGateway(BaseHTTPRequestHandler):
    """サーバーを立て直している間の Tailscale の返事（中身の無い 502）。"""
    def do_GET(self) -> None:
        self.send_response(502)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def log_message(self, *a) -> None:
        pass


def app_while_502(r: Run) -> None:
    """サーバーの代わりに中継が 502 を返している間にアプリを開くと、案内が出る。サーバーが戻ると、触らなくても端末が出る（2026-12-26 に実機で止まった）。"""
    r.server_down()
    stub = ThreadingHTTPServer(("127.0.0.1", 8100), BadGateway)
    threading.Thread(target=stub.serve_forever, daemon=True).start()
    try:
        shell("am force-stop mkt.widget")
        shell("am start -n mkt.widget/.OpenTerminal")
        wait("案内が出ない", lambda: find(text="サーバーを待っています…（502）"), 15)
        r.shot("502の案内")
    finally:
        stub.shutdown()
        stub.server_close()
        r.server_up()
    wait("サーバーが戻っても端末が出ない", lambda: find(text="主要 ニュース|^GO$"), 40)
    home()


def reconnect(r: Run) -> None:
    """落ちて「↻ 再接続」になり、サーバーが戻ってから押すと、数字が戻る。"""
    r.server_down()
    tap(wait("ボタンが無い", lambda: find(rid=f"^{ID}refresh$", text="更新$")))
    wait("「↻ 再接続」にならない", lambda: widget_is("↻ 再接続", "つながらず"), 25)
    time.sleep(12)  # 裏の仕事のやり直し（5 秒後に 1 回）が済むまで。ここで戻すと、押さなくても直ってしまい試せない
    r.server_up()
    tap(wait("「↻ 再接続」が無い", lambda: find(rid=f"^{ID}refresh$", text="再接続"), 10))
    wait("押しても戻らない", lambda: widget_is("↻ 更新", r"^MKT  \d\d/\d\d \d\d:\d\d$"), 25)


def hang(r: Run) -> None:
    """サーバーがつながったまま返事をしなくても、「更新中…」で固まらず「時間切れ」になる（2026-12-19 に実機で固まった）。"""
    r.server_signal(signal.SIGSTOP)
    try:
        tap(find(rid=f"^{ID}refresh$"))
        wait("「時間切れ」にならない", lambda: widget_is("↻ 再接続", "時間切れ"), 25)
    finally:
        r.server_signal(signal.SIGCONT)


def version() -> str:
    return (re.search(r"versionCode=(\d+)", shell("dumpsys package mkt.widget")) or [""] * 2)[1]


def publish(r: Run, code: int, sha: str = "") -> None:
    """新しい版を置き場に出す。番号だけ違う同じ中身（build_apks が作ったもの）。"""
    d, apk = r.work / "srv/app/data/app", r.work / f"{code}.apk"
    d.mkdir(parents=True, exist_ok=True)
    shutil.copy(apk, d / "mkt.apk")
    (d / "version.txt").write_text(f"{code} 0.{code} {sha or hashlib.sha256(apk.read_bytes()).hexdigest()}\n")


def open_app() -> None:
    home()
    shell("am start -n mkt.widget/.OpenTerminal")


def update(r: Run) -> None:
    """自動更新：許可が無ければお願いを出す。中身が合わなければ入れない。1 回目は（確認が出れば押して）、2 回目は確認なしで入れ替わる。"""
    before, new = version(), UPDATES
    publish(r, new[0], sha="0" * 64)
    open_app()
    wait("許可のお願いが出ない", lambda: find(text="インストールを許可すると"))
    shell("appops set mkt.widget REQUEST_INSTALL_PACKAGES allow")
    got = lambda: (r.work / "srv/server.log").read_text().count('"GET /app/mkt.apk')
    n = got()
    open_app()
    wait("新しい版を取りに来ない", lambda: got() > n)
    time.sleep(5)
    assert version() == before, "中身の合わないものが入った"
    publish(r, new[0])
    open_app()

    def asked_or_done():
        if n := find(text="^(Update|UPDATE)$", cls="Button$"):
            print("  （1 回目に確認の画面が出た）", flush=True)
            tap(n)
            time.sleep(2)
        return version() == str(new[0])
    wait("1 回目が入れ替わらない", asked_or_done)
    home()
    wait("入れ替えたあと、ウィジェットに数字が無い", lambda: widget_is("↻ 更新", r"^MKT  \d\d/\d\d \d\d:\d\d$"), 20)
    time.sleep(35)  # Android は、30 秒以内に続く入れ替えには確認を出す
    publish(r, new[1])
    open_app()

    def silently():
        assert not find(text="^(Update|UPDATE)$", cls="Button$"), "2 回目も確認の画面が出た"
        return version() == str(new[1])
    wait("2 回目が入れ替わらない", silently)
    home()
    wait("2 回目のあと、ウィジェットに数字が無い", lambda: widget_is("↻ 更新", r"^MKT  \d\d/\d\d \d\d:\d\d$"), 20)


def build_apks(work: Path) -> None:
    """新しい版の役の 2 つを先に作って取っておき、最後にいまの版を作る（出力先が同じなので順番に）。"""
    for code in (*UPDATES, None):
        subprocess.run(["gradle", "--offline", "-q", ":app:assembleEmu", *([f"-Pmkt.code={code}"] if code else [])],
                       cwd=REPO / "android", check=True, timeout=300)
        if code:
            shutil.copy(APK, work / f"{code}.apk")


UPDATES = (9001, 9002)
STEPS = [place, refresh, periodic, article, terminal, cut, reconnect_while_cut, app_while_cut, app_while_502, reconnect, hang, update]


def main() -> int:
    work = Path(sys.argv[1]).resolve()
    work.mkdir(parents=True, exist_ok=True)
    r = Run(work)
    ok = False
    t0 = time.monotonic()
    try:
        build = ThreadPoolExecutor(1).submit(build_apks, work)
        r.server_up()
        r.boot()
        r.booted = True
        build.result()  # だめなら例外
        for step in STEPS:
            print(f"… {step.__doc__.splitlines()[0]}", flush=True)
            t = time.monotonic()
            step(r)
            r.shot(step.__name__)
            print(f"  合格（{time.monotonic() - t:.0f} 秒）", flush=True)
        crash = adb("logcat", "-d", "-b", "crash")
        assert "mkt.widget" not in crash, "アプリが落ちた記録がある：\n" + crash[-1500:]
        ok = True
    except (AssertionError, subprocess.SubprocessError, TypeError) as e:
        print(f"  不合格：{e}", flush=True)
        if r.booted:
            r.shot("不合格")
            (work / "logcat.txt").write_text(adb("logcat", "-d"))
    finally:
        if "--keep" not in sys.argv:
            r.close()
    print(f"{'全部合格' if ok else '不合格あり'}（{time.monotonic() - t0:.0f} 秒）。写しと記録：{work}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
