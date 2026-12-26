package mkt.widget

import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertTrue

class ShownTest {
    private val good = Shown(indices = "S&P 500  7,066.17  +0.28%", news = "・見出し", updated = "12/12 12:42")

    @Test fun 取れたら新しい中身を出す() {
        assertEquals(good, next(prev = null, fetched = good))
    }

    @Test fun 取れなかったら前の中身を残し古いと印を付ける() {
        assertEquals(good.copy(stale = true), next(prev = good, fetched = null))
    }

    @Test fun 一度も取れていなければ空で古い印() {
        assertEquals(Shown("", "", "", stale = true), next(prev = null, fetched = null))
    }

    @Test fun 見出しの行に更新時刻と古い印を出す() {
        assertEquals("MKT  12/12 12:42", header(good))
        assertEquals("MKT  12/12 12:42  つながらず", header(good.copy(stale = true)))
        assertEquals("MKT  つながらず", header(Shown("", "", "", stale = true)))
    }

    @Test fun 見出しを一行ずつに分ける() {
        assertEquals(listOf("・a", "・b"), newsLines(good.copy(news = "・a\n\n・b\n"), error = null))
    }

    @Test fun 見出しが無ければ理由か読み込み中を一行で() {
        assertEquals(listOf("取得できず（時間切れ）"), newsLines(null, error = "時間切れ"))
        assertEquals(listOf("読み込み中…"), newsLines(good.copy(news = ""), error = null))
    }

    @Test fun 見出しを押したら同じ順のリンクを開く() {
        val s = good.copy(news = "・a\n・b\n・c", links = listOf("https://x/a", "javascript:alert(1)", "http://x/c"))
        assertEquals("https://x/a", newsLink(s, 0))
        assertEquals(null, newsLink(s, 1))  // http(s) 以外は開かない
        assertEquals("http://x/c", newsLink(s, 2))
        assertEquals(null, newsLink(s, 3))
        assertEquals(null, newsLink(null, 0))
    }

    @Test fun 取れなかった理由を覚えて上の行の二行目に出す() {
        val s = next(prev = good, fetched = null, why = "14:46 名前を引けない")
        assertEquals("MKT  12/12 12:42  つながらず\n14:46 名前を引けない", header(s))
        assertEquals("", next(prev = s, fetched = good).why)  // 取れたら消す
    }

    @Test fun 例外を短い日本語の理由にする() {
        assertEquals("名前を引けない", reason(java.net.UnknownHostException("h")))
        assertEquals("時間切れ", reason(java.net.SocketTimeoutException("t")))
        assertEquals("つなげない", reason(java.net.ConnectException("c")))
        assertEquals("HTTP 502", reason(IllegalStateException("HTTP 502")))
        assertEquals("IOException: x", reason(java.io.IOException("x")))
    }

    @Test fun 名前が引けないときは住所で直接つなぐ先を作る() {
        assertEquals("https://100.1.2.3/api/widget", viaAddress("https://box.example.net/api/widget", "100.1.2.3"))
        assertEquals("https://100.1.2.3:8443/api/widget", viaAddress("https://box.example.net:8443/api/widget", "100.1.2.3"))
        assertEquals(null, viaAddress("https://box.example.net/api/widget", ""))  // 住所を置いていなければ回り道しない
    }

    @Test
    fun 時間内に終われば結果を返し_終わらなければ時間切れにする() {
        assertEquals("ok", within(1_000) { "ok" })
        val start = System.currentTimeMillis()
        val e = runCatching { within(200) { Thread.sleep(5_000); "遅い" } }.exceptionOrNull()
        assertTrue(e is java.net.SocketTimeoutException)
        assertTrue(System.currentTimeMillis() - start < 2_000)  // 名前を引く処理などで止まっても待ち続けない
        assertEquals("時間切れ", reason(e!!))
    }

    @Test
    fun 中で起きた失敗はそのまま返す() {
        val e = runCatching { within(1_000) { throw java.net.UnknownHostException("x") } }.exceptionOrNull()
        assertTrue(e is java.net.UnknownHostException)
    }

    @Test
    fun つながらずのときだけボタンを再接続にする() {
        assertEquals(false, reconnects(null))  // まだ一度も取っていないときは、ふつうに取りに行く
        assertEquals(false, reconnects(Shown("a", "b", "c")))
        assertEquals(true, reconnects(Shown("a", "b", "c", stale = true)))
        assertEquals("↻ 更新", refreshLabel(Shown("a", "b", "c")))
        assertEquals("↻ 再接続", refreshLabel(Shown("a", "b", "c", stale = true)))
    }

    @Test fun 新しい版だけを入れる() {
        val sha = "a".repeat(64)
        assertEquals(Release(19, "0.19", sha), newer("19 0.19 $sha\n", 18))
        assertEquals(null, newer("18 0.18 $sha", 18))
        assertEquals(null, newer("17 0.17 $sha", 18))
    }

    @Test fun 版の知らせが壊れていれば何もしない() {
        assertEquals(null, newer("", 18))
        assertEquals(null, newer("<html>つながりません</html>", 18))
        assertEquals(null, newer("19 0.19 短い", 18))
        assertEquals(null, newer("99999999999999999999 9 ${"a".repeat(64)}", 18))
    }
}
