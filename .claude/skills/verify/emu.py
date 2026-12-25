"""Android のウィジェットを PC の仮想スマホで端から端まで動かし、画面の文字で合否を決める。だめなら終了コード 1。

使い方: python .claude/skills/verify/emu.py <作業用の空のフォルダ> [--keep]
  --keep  終わっても仮想スマホとサーバーを止めない（手で触りたいとき。次の回は残した仮想スマホを使う）
要るもの: gradle が PATH に、ANDROID_HOME に emulator と system-images;android-36;default;x86_64、/dev/kvm を使えること。
画面の写しと記録は <フォルダ> に残る（市場のデータが写るので、リポジトリに入れない）。
"""
from __future__ import annotations

import os
import re
import signal
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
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


def find(**want: str) -> dict | None:
    """属性が正規表現に当たる最初のもの（例 text="ADD", rid="…:id/refresh"）。"""
    keys = {"rid": "resource-id", "desc": "content-desc", "cls": "class"}
    for n in nodes():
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
    assert "Success" in adb("install", "-r", str(APK), timeout=120), "APK が入らない"
    shell("input keyevent HOME")

    def menu():
        shell("input swipe 672 1500 672 1500 1000")
        return find(text="^Widgets$")
    tap(wait("長押しのメニューに Widgets が出ない", menu))
    tap(wait("部品の一覧に MKT が出ない", lambda: find(text="^MKT$", rid="app_title")))

    def add():
        if n := find(rid="widget_add_button", desc="MKT"):
            return n
        if n := find(cls="WidgetCell$", desc="^MKT widget"):
            if int(re.findall(r"\d+", n["bounds"])[1]) > 1500:  # 画面の下にはみ出しているので上へ送る
                shell("input swipe 672 2400 672 1400 500")
            else:
                tap(n)
        return None
    def added():
        # 表示が動いている途中の位置を押すと外れるので、置けたかを Android に聞きながら
        if n := add():
            tap(n)
            time.sleep(2)
        return "provider=ProviderId" in shell("dumpsys appwidget | grep 'provider=.*mkt.widget'")
    wait("ADD を押しても置けない", added, 40)
    shell("input keyevent HOME")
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


def article(r: Run) -> None:
    """見出しを押すと、その記事のアドレスを開こうとする。"""
    adb("logcat", "-c")
    tap(wait("見出しが無い", lambda: find(rid=f"^{ID}line$")))
    wait("記事を開こうとしない", lambda: re.search(r"START .*act=android\.intent\.action\.VIEW dat=https?:", adb("logcat", "-d")), 15)
    shell("input keyevent HOME")


def terminal(r: Run) -> None:
    """数字を押すと、アプリの中に端末の画面が出る。"""
    tap(wait("数字が無い", lambda: find(rid=f"^{ID}indices$")))
    wait("端末の画面が出ない", lambda: "OpenTerminal" in top_activity() and find(text="主要 ニュース|^GO$"), 40)
    r.shot("端末の画面")
    shell("input keyevent HOME")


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
    shell("input keyevent HOME")
    wait("アプリを開いたのにウィジェットが戻らない", lambda: widget_is("↻ 更新", r"\d\d:\d\d$"), 30)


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


STEPS = [place, refresh, periodic, article, terminal, cut, reconnect_while_cut, app_while_cut, reconnect, hang]


def main() -> int:
    work = Path(sys.argv[1]).resolve()
    work.mkdir(parents=True, exist_ok=True)
    r = Run(work)
    ok = False
    t0 = time.monotonic()
    try:
        build = subprocess.Popen(["gradle", "--offline", "-q", ":app:assembleEmu"], cwd=REPO / "android")
        r.server_up()
        r.boot()
        r.booted = True
        if build.wait(300) != 0:
            raise AssertionError("ビルドが通らない")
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
