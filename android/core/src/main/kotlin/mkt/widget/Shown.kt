package mkt.widget

/** ウィジェットに出す中身。サーバーの /api/widget の文字をそのまま持つ。 */
data class Shown(val indices: String, val news: String, val updated: String, val stale: Boolean = false)

/** 取れたら新しい中身。取れなければ（Tailscale が切れているなど）前の中身を残し、古いと印を付ける。 */
fun next(prev: Shown?, fetched: Shown?): Shown =
    fetched ?: prev?.copy(stale = true) ?: Shown("", "", "", stale = true)

/** いちばん上の行：「MKT  更新時刻」、古ければ「つながらず」を添える。 */
fun header(s: Shown): String =
    listOf("MKT", s.updated, if (s.stale) "つながらず" else "").filter { it.isNotEmpty() }.joinToString("  ")
