package mkt.widget

/** ウィジェットに出す中身。サーバーの /api/widget の文字をそのまま持つ。 */
data class Shown(
    val indices: String, val news: String, val updated: String, val stale: Boolean = false,
    val links: List<String> = emptyList(),  // news の行と同じ順の記事のリンク（サーバーが返すとき）
    val why: String = "",  // 取れなかったときの「時刻 理由」。取れたら空
)

/** 取れたら新しい中身。取れなければ（Tailscale が切れているなど）前の中身を残し、古いと印を付ける。 */
fun next(prev: Shown?, fetched: Shown?, why: String = ""): Shown =
    fetched ?: prev?.copy(stale = true, why = why) ?: Shown("", "", "", stale = true, why = why)

/** 取れなかった例外を短い日本語に（上の行に出して、何で止まっているかを本人とこちらが見られるように）。 */
fun reason(e: Throwable): String = when (e) {
    is java.net.UnknownHostException -> "名前を引けない"
    is java.net.SocketTimeoutException -> "時間切れ"
    is java.net.ConnectException -> "つなげない"
    is IllegalStateException -> e.message ?: "IllegalStateException"
    else -> e.javaClass.simpleName + (e.message?.let { ": $it" } ?: "")
}

/** いちばん上の行：「MKT  更新時刻」、古ければ「つながらず」を添え、理由があれば二行目に。 */
fun header(s: Shown): String =
    listOf("MKT", s.updated, if (s.stale) "つながらず" else "").filter { it.isNotEmpty() }.joinToString("  ") +
        (if (s.stale && s.why.isNotEmpty()) "\n" + s.why else "")

/** ニュースの一覧に出す行。見出しが無ければ、取れなかった理由か「読み込み中…」を一行だけ。 */
fun newsLines(s: Shown?, error: String?): List<String> =
    s?.news?.lines()?.filter { it.isNotBlank() }?.takeIf { it.isNotEmpty() }
        ?: listOf(error?.let { "取得できず（$it）" } ?: "読み込み中…")

/** i 行目の見出しの記事のリンク。無いか http(s) でなければ null（そのときは端末を開く）。 */
fun newsLink(s: Shown?, i: Int): String? =
    s?.links?.getOrNull(i)?.takeIf { it.startsWith("https://") || it.startsWith("http://") }

/** 名前が引けないとき（スマホがウィジェットからだけ Tailscale の名前を引けないことがある）に、住所で直接つなぐ先。住所が無ければ null。 */
fun viaAddress(url: String, ip: String): String? {
    if (ip.isEmpty()) return null
    val u = java.net.URI(url)
    return java.net.URI(u.scheme, null, ip, u.port, u.path, u.query, null).toString()
}

/**
 * block を別のスレッドで動かし、ms までに終わらなければ時間切れにする。名前を引く処理には待つ上限が無く、ウィジェットの
 * 受け取りがそこで止まると、あとから押した分まで Android に待たされる（2026-12-19 実機）。止まったスレッドは放っておく。
 */
fun <T> within(ms: Long, block: () -> T): T {
    val box = java.util.concurrent.atomic.AtomicReference<Result<T>?>(null)
    Thread { box.set(runCatching(block)) }.apply { isDaemon = true; start() }.join(ms)
    return (box.get() ?: throw java.net.SocketTimeoutException("$ms ms で打ち切り")).getOrThrow()
}

/**
 * つながらずのときは、ボタンを「再接続」にする。押すと見えない小さな画面を開いて Tailscale に頼む。裏から頼んでも
 * Android に止められてつながらず、画面を開いたときに頼むとつながった（2026-12-20 実機。本人の承認）。
 */
fun reconnects(s: Shown?) = s?.stale == true

fun refreshLabel(s: Shown?) = if (reconnects(s)) "↻ 再接続" else "↻ 更新"
