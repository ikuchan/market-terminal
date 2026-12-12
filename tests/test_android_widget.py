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


def test_widget_layout_uses_only_remoteviews_widgets():
    tags = {el.tag for el in ET.parse(LAYOUT_DIR / "widget.xml").iter()}
    assert tags - ALLOWED == set()
