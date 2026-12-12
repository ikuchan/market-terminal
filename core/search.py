"""検索窓の文字列検索。暗号資産・日米の主要な株価（指数と大型株）・日米の主要な年限の国債を、名前や記号で探す。

載せるのは時価総額などで広く知られた銘柄の固定の一覧で、個人の保有やウォッチリストではない。
値は取りに行かない（押すと GP で取る）。
"""
from __future__ import annotations

import unicodedata

from .data import BadSymbol, normalize_symbol

# （種類、画面の名前、記号、ほかの呼び方）。種類も検索に当たる（「暗号資産」で暗号資産の全部）
CATALOG: list[tuple[str, str, str, str]] = [
    ("株価指数 米国", "S&P 500", "^GSPC", "SP500 SPX エスアンドピー"),
    ("株価指数 米国", "NASDAQ 総合", "^IXIC", "ナスダック COMP"),
    ("株価指数 米国", "NYダウ", "^DJI", "ダウ平均 DOW INDU"),
    ("株価指数 日本", "日経平均", "^N225", "日経225 225 NKY にっけいへいきん"),
    ("株価指数 日本", "TOPIX（ETF 1306）", "1306.T", "トピックス TPX"),
    ("米国株", "アップル", "AAPL", "Apple"),
    ("米国株", "アンソロピック", "ANT", "Anthropic Claude"),  # 2026-11-19 に Nasdaq に上場
    ("米国株", "マイクロソフト", "MSFT", "Microsoft"),
    ("米国株", "エヌビディア", "NVDA", "NVIDIA"),
    ("米国株", "アマゾン", "AMZN", "Amazon"),
    ("米国株", "アルファベット（グーグル）", "GOOGL", "Alphabet Google"),
    ("米国株", "メタ（フェイスブック）", "META", "Meta Facebook"),
    ("米国株", "テスラ", "TSLA", "Tesla"),
    ("米国株", "ブロードコム", "AVGO", "Broadcom"),
    ("米国株", "バークシャー・ハサウェイ", "BRK-B", "Berkshire"),
    ("米国株", "JPモルガン", "JPM", "JPMorgan"),
    ("米国株", "イーライリリー", "LLY", "Eli Lilly"),
    ("米国株", "ビザ", "V", "Visa"),
    ("米国株", "マスターカード", "MA", "Mastercard"),
    ("米国株", "ウォルマート", "WMT", "Walmart"),
    ("米国株", "エクソンモービル", "XOM", "Exxon"),
    ("米国株", "ユナイテッドヘルス", "UNH", "UnitedHealth"),
    ("米国株", "コストコ", "COST", "Costco"),
    ("米国株", "ネットフリックス", "NFLX", "Netflix"),
    ("米国株", "オラクル", "ORCL", "Oracle"),
    ("米国株", "AMD", "AMD", "エーエムディー Advanced Micro Devices"),
    ("米国株", "パランティア", "PLTR", "Palantir"),
    ("米国株", "コカ・コーラ", "KO", "コカコーラ Coca-Cola"),
    ("日本株", "トヨタ自動車", "7203.T", "Toyota とよた"),
    ("日本株", "ソニーグループ", "6758.T", "Sony"),
    ("日本株", "三菱UFJ", "8306.T", "MUFG みつびしゆーえふじぇー"),
    ("日本株", "キーエンス", "6861.T", "Keyence"),
    ("日本株", "ソフトバンクグループ", "9984.T", "SoftBank SBG"),
    ("日本株", "ファーストリテイリング（ユニクロ）", "9983.T", "Fast Retailing Uniqlo"),
    ("日本株", "東京エレクトロン", "8035.T", "Tokyo Electron 東エレク とうきょうえれくとろん とうえれく"),
    ("日本株", "日立製作所", "6501.T", "Hitachi ひたち"),
    ("日本株", "NTT", "9432.T", "日本電信電話 エヌティーティー にっぽんでんしんでんわ"),
    ("日本株", "三井住友FG", "8316.T", "SMFG 三井住友フィナンシャルグループ みついすみとも"),
    ("日本株", "信越化学", "4063.T", "Shin-Etsu しんえつかがく"),
    ("日本株", "任天堂", "7974.T", "Nintendo にんてんどう"),
    ("日本株", "三菱商事", "8058.T", "Mitsubishi Corp みつびししょうじ"),
    ("日本株", "伊藤忠商事", "8001.T", "Itochu いとうちゅう"),
    ("日本株", "リクルート", "6098.T", "Recruit"),
    ("日本株", "武田薬品", "4502.T", "Takeda たけだやくひん"),
    ("日本株", "ホンダ", "7267.T", "本田技研 Honda ほんだ"),
    ("日本株", "KDDI", "9433.T", "ケーディーディーアイ au"),
    ("日本株", "みずほFG", "8411.T", "Mizuho"),
    ("日本株", "アドバンテスト", "6857.T", "Advantest"),
    ("日本株", "三菱重工", "7011.T", "Mitsubishi Heavy みつびしじゅうこう"),
    ("暗号資産", "ビットコイン（円）", "BTC-JPY", "Bitcoin BTC 仮想通貨"),
    ("暗号資産", "イーサリアム（円）", "ETH-JPY", "Ethereum ETH 仮想通貨"),
    ("暗号資産", "ソラナ（円）", "SOL-JPY", "Solana SOL 仮想通貨"),
    ("暗号資産", "XRP（円）", "XRP-JPY", "リップル Ripple 仮想通貨"),
    ("暗号資産", "ドージコイン（円）", "DOGE-JPY", "Dogecoin DOGE 仮想通貨"),
    ("暗号資産", "BNB（円）", "BNB-JPY", "バイナンスコイン Binance 仮想通貨"),
    ("暗号資産", "カルダノ（円）", "ADA-JPY", "Cardano ADA エイダ 仮想通貨"),
    ("米国債 利回り", "米国債 3か月", "^IRX", "13週 USGG3M"),
    ("米国債 利回り", "米国債 2年（先物の利回り）", "2YY=F", "USGG2YR"),  # 現物の 2 年は Yahoo に無いので、CBOT の 2 年利回り先物で代える
    ("米国債 利回り", "米国債 5年", "^FVX", "USGG5YR"),
    ("米国債 利回り", "米国債 10年", "^TNX", "USGG10 USGG10YR 米10年"),
    ("米国債 利回り", "米国債 30年", "^TYX", "USGG30YR"),
    ("日本国債 利回り", "日本国債 2年", "JGB2", "JPGG2 JGBS2"),
    ("日本国債 利回り", "日本国債 5年", "JGB5", "JPGG5 JGBS5"),
    ("日本国債 利回り", "日本国債 10年", "JGB10", "JPGG10 JGBS10 日10年"),
    ("日本国債 利回り", "日本国債 20年", "JGB20", "JPGG20 JGBS20"),
    ("日本国債 利回り", "日本国債 30年", "JGB30", "JPGG30 JGBS30"),
    ("日本国債 利回り", "日本国債 40年", "JGB40", "JPGG40 JGBS40"),
]
# 種類の読み（漢字の種類名を、ひらがなでも探せるように）
KIND_READINGS = {"米国株": "べいこくかぶ", "日本株": "にほんかぶ", "暗号資産": "あんごうしさん かそうつうか",
                 "米国債": "べいこくさい", "日本国債": "にほんこくさい にっぽんこくさい", "株価指数": "かぶかしすう"}
LIMIT = 50  # 出す行の上限
VERBS = {"GP", "N", "BT", "WEI"}  # コマンドの語は記号として出さない


def _fold(s: str) -> str:
    """全角・半角、大文字・小文字、ひらがな・カタカナの違いをならす。"""
    s = unicodedata.normalize("NFKC", s).casefold()
    return "".join(chr(ord(c) + 0x60) if "ぁ" <= c <= "ゖ" else c for c in s)


def _readings(kind: str) -> str:
    return " ".join(r for k, r in KIND_READINGS.items() if k in kind)


_HAYSTACK = [_fold(" ".join((kind, _readings(kind), name, sym, sym.removesuffix(".T"), aliases)))
             for kind, name, sym, aliases in CATALOG]


def search(q: str) -> dict:
    """語をすべて含む行。一覧に無くても、一語で記号の形（例 IBM）ならその記号を一行出す。"""
    words = _fold(q).split()
    results = [
        {"kind": kind, "name": name, "symbol": sym}
        for (kind, name, sym, _), hay in zip(CATALOG, _HAYSTACK, strict=True)
        if words and all(w in hay for w in words)
    ]
    results = sorted(results, key=lambda r: _fold(r["symbol"]) != _fold(q.strip()))[:LIMIT]  # 記号がそのまま一致するものを先に
    if not results and len(words) == 1 and words[0].upper() not in VERBS:
        try:
            results = [{"kind": "", "name": "（一覧に無い記号）", "symbol": normalize_symbol(q)}]
        except BadSymbol:
            pass
    return {"query": q.strip(), "results": results}
