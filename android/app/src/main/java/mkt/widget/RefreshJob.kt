package mkt.widget

import android.app.job.JobParameters
import android.app.job.JobScheduler
import android.app.job.JobService
import android.content.Context
import android.util.Log
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.InetSocketAddress
import java.net.Socket
import javax.net.ssl.HttpsURLConnection
import javax.net.ssl.SNIHostName
import javax.net.ssl.SSLPeerUnverifiedException
import javax.net.ssl.SSLSocket
import javax.net.ssl.SSLSocketFactory
import java.net.URL

/** /api/widget を取りに行き、覚えておいて、ウィジェットを描き直す。待つので、呼ぶのは別のスレッドから。 */
object Refresher {
    /** 取れたら true。名前を引く処理も含めて、deadlineMs で必ず打ち切る。取れなければ Tailscale に「つないで」と頼む。 */
    fun run(c: Context, connectTimeoutMs: Int, readTimeoutMs: Int, deadlineMs: Long): Boolean {
        var error: String? = null
        val fetched = try { within(deadlineMs) { fetch(connectTimeoutMs, readTimeoutMs) } } catch (e: Exception) {
            Log.w("mkt", "取れない", e)
            error = reason(e)
            null
        }
        if (fetched == null) Tailscale.connect(c)
        val at = java.text.SimpleDateFormat("HH:mm", java.util.Locale.JAPAN).format(java.util.Date())
        val shown = next(Store.load(c), fetched, why = error?.let { "$at $it" } ?: "")
        Store.save(c, shown)
        MktWidget.draw(c, shown, error)
        return fetched != null
    }

    private fun fetch(connectTimeoutMs: Int, readTimeoutMs: Int): Shown {
        val url = BuildConfig.TERMINAL_URL.trimEnd('/') + "/api/widget"
        val body = try {
            get(URL(url), connectTimeoutMs, readTimeoutMs)
        } catch (e: java.net.UnknownHostException) {
            // ウィジェットからだけ Tailscale の名前が引けないことがある（2026-12-15 実機）。住所で直接つなぎ、名前は添える
            viaAddress(url, BuildConfig.TERMINAL_IP) ?: throw e
            Log.w("mkt", "名前を引けないので住所で", e)
            getByAddress(URL(url), BuildConfig.TERMINAL_IP, connectTimeoutMs, readTimeoutMs)
        }
        val j = JSONObject(body)
        val links = j.optJSONArray("links")?.let { a -> List(a.length()) { a.optString(it) } } ?: emptyList()
        return Shown(j.getString("indices"), j.getString("news"), j.getString("updated"), links = links)
    }

    private fun get(u: URL, connectTimeoutMs: Int, readTimeoutMs: Int): String {
        val c = u.openConnection() as HttpURLConnection
        c.connectTimeout = connectTimeoutMs
        c.readTimeout = readTimeoutMs
        try {
            check(c.responseCode == 200) { "HTTP ${c.responseCode}" }
            return c.inputStream.bufferedReader().readText()
        } finally {
            c.disconnect()
        }
    }

    /**
     * 住所（ip）でつなぎ、名前を添えて（SNI と Host）、証明書もその名前で確かめる。HttpURLConnection は住所の URL だと
     * 名前を添えられないので、TLS の通信を直に組む。HTTP/1.0 で頼むので、返事はそのまま本文が来て、切れたら終わり。
     */
    private fun getByAddress(u: URL, ip: String, connectTimeoutMs: Int, readTimeoutMs: Int): String {
        val port = if (u.port > 0) u.port else 443
        val raw = Socket().apply { connect(InetSocketAddress(ip, port), connectTimeoutMs); soTimeout = readTimeoutMs }
        val s = (SSLSocketFactory.getDefault() as SSLSocketFactory).createSocket(raw, u.host, port, true) as SSLSocket
        s.use {
            s.sslParameters = s.sslParameters.apply { serverNames = listOf(SNIHostName(u.host)) }
            s.startHandshake()
            if (!HttpsURLConnection.getDefaultHostnameVerifier().verify(u.host, s.session)) {
                throw SSLPeerUnverifiedException("証明書が ${u.host} のものでない")
            }
            s.outputStream.write("GET ${u.file} HTTP/1.0\r\nHost: ${u.host}\r\nConnection: close\r\n\r\n".toByteArray())
            s.outputStream.flush()
            val text = s.inputStream.readBytes().toString(Charsets.UTF_8)
            val status = text.substringBefore("\r\n")
            check(status.split(" ").getOrNull(1) == "200") { "HTTP ${status.split(" ").getOrNull(1)}" }
            return text.substringAfter("\r\n\r\n")
        }
    }
}

/** 取りに行く仕事。その場で取れなかったときに MktWidget が予約する（長めに待てる）。 */
class RefreshJob : JobService() {
    override fun onStartJob(params: JobParameters): Boolean {
        Thread {
            // 取れなければ、Tailscale に頼んだので、つながるのを少し待ってもう一度だけ
            if (!Refresher.run(this, CONNECT_TIMEOUT_MS, READ_TIMEOUT_MS, DEADLINE_MS)) {
                Thread.sleep(TAILSCALE_WAIT_MS)
                Refresher.run(this, CONNECT_TIMEOUT_MS, READ_TIMEOUT_MS, DEADLINE_MS)
            }
            jobFinished(params, false)
        }.start()
        return true
    }

    override fun onStopJob(params: JobParameters) = false

    companion object {
        // 急ぎの仕事は少なくとも 1 分動けるので、その中に収める。サーバーは裏で中身を作っておくのでふだんは 1 秒以内。
        // 久しぶりに Tailscale がつながるときや、サーバーを立て直した直後のために長めに待つ（2026-12-14 本人の希望）
        // 2 回試すので 1 回 25 秒まで（返事は 45 秒から 20 秒に。サーバーは中身を作り置きしてふだん 0.1 秒以内）
        const val CONNECT_TIMEOUT_MS = 10_000
        const val READ_TIMEOUT_MS = 20_000
        const val DEADLINE_MS = 25_000L
        const val TAILSCALE_WAIT_MS = 5_000L
        /** 30 分ごとの仕事を、まだ無ければ入れる（入れ直すと次の回が先に延びるので、あるときは触らない）。 */
        fun schedulePeriodic(c: Context) {
            try {
                if (scheduler(c).getPendingJob(PERIODIC_JOB) == null) scheduler(c).schedule(periodicJobInfo(c))
            } catch (e: Exception) {
                Log.w("mkt", "30 分ごとの仕事を入れられない", e)
            }
        }

        /** 急ぎの仕事で頼み、断られたらふつうの仕事で（Android の都合のよいときに回る）。 */
        fun schedule(c: Context) {
            val r = try { scheduler(c).schedule(jobInfo(c, expedited = true)) } catch (e: Exception) {
                Log.w("mkt", "急ぎの仕事を断られた", e)
                JobScheduler.RESULT_FAILURE
            }
            if (r != JobScheduler.RESULT_SUCCESS) scheduler(c).schedule(jobInfo(c, expedited = false))
        }
    }
}
