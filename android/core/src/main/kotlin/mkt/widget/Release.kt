package mkt.widget

/** PC の置き場にあるアプリの版。 */
data class Release(val code: Int, val name: String, val sha256: String)

/** 置き場の知らせ「番号 版の名前 sha256」を読み、いまの番号より新しければ返す。読めないか、新しくなければ null。 */
fun newer(text: String, current: Int): Release? {
    val f = text.trim().split(" ")
    val code = f[0].toIntOrNull() ?: return null
    if (f.size != 3 || !Regex("[0-9a-f]{64}").matches(f[2])) return null
    return Release(code, f[1], f[2]).takeIf { code > current }
}
