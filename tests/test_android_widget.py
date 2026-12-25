"""Android のウィジェットの見た目（RemoteViews）に、ウィジェットで使えない部品が無いか。

使えない部品（素の View など）が一つでもあると、ホーム画面に「ウィジェットを読み込めません」と出る。
一覧は https://developer.android.com/develop/ui/views/appwidgets/overview の「サポートされるレイアウトとビュー」。
"""
import xml.etree.ElementTree as ET
from pathlib import Path

LAYOUT_DIR = Path(__file__).resolve().parent.parent / "android/app/src/main/res/layout"
ALLOWED = {
    "FrameLayout", "LinearLayout", "RelativeLayout", "GridLayout",
    "AnalogClock", "Button", "Chronometer", "ImageButton", "ImageView", "ProgressBar", "TextView",
    "ViewFlipper", "ListView", "GridView", "StackView", "AdapterViewFlipper", "ViewStub",
    "CheckBox", "RadioButton", "RadioGroup", "Switch",  # Android 12 から
}


def test_widget_layouts_use_only_remoteviews_widgets():
    files = sorted(LAYOUT_DIR.glob("widget*.xml"))  # ウィジェット本体と、ニュース一覧の 1 行
    assert len(files) >= 2
    for f in files:
        tags = {el.tag for el in ET.parse(f).iter()}
        assert tags - ALLOWED == set(), f.name


def test_network_jobs_have_the_permission_they_need():
    """通信を条件にした仕事の予約は、この許可が無いと Android に断られて例外になる（2026-12-26、仮想スマホで見つけた。
    0.9〜0.17 は予約が一度も入らず、取れなかったときにアプリが落ちていた）。"""
    main = LAYOUT_DIR.parent.parent
    code = "".join(f.read_text(encoding="utf-8") for f in main.rglob("*.kt"))
    assert "setRequiredNetworkType" in code
    names = {next(iter(p.attrib.values())) for p in ET.parse(main / "AndroidManifest.xml").iter("uses-permission")}
    assert "android.permission.ACCESS_NETWORK_STATE" in names
