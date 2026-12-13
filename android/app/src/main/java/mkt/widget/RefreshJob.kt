package mkt.widget

import android.app.job.JobParameters
import android.app.job.JobService
import android.content.Context
import android.util.Log
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL

/** /api/widget を取りに行き、覚えておいて、ウィジェットを描き直す。待つので、呼ぶのは別のスレッドから。 */
object Refresher {
    fun run(c: Context, readTimeoutMs: Int) {
        var error: String? = null
        val fetched = try { fetch(readTimeoutMs) } catch (e: Exception) {
            Log.w("mkt", "取れない", e)
            error = e.javaClass.simpleName + (e.message?.let { ": $it" } ?: "")
            null
        }
        val shown = next(Store.load(c), fetched)
        Store.save(c, shown)
        MktWidget.draw(c, shown, error)
    }

    private fun fetch(readTimeoutMs: Int): Shown {
        val c = URL(BuildConfig.TERMINAL_URL.trimEnd('/') + "/api/widget").openConnection() as HttpURLConnection
        c.connectTimeout = RefreshJob.CONNECT_TIMEOUT_MS
        c.readTimeout = readTimeoutMs
        try {
            check(c.responseCode == 200) { "HTTP ${c.responseCode}" }
            val j = JSONObject(c.inputStream.bufferedReader().readText())
            val links = j.optJSONArray("links")?.let { a -> List(a.length()) { a.optString(it) } } ?: emptyList()
            return Shown(j.getString("indices"), j.getString("news"), j.getString("updated"), links = links)
        } finally {
            c.disconnect()
        }
    }
}

/** 取りに行く仕事。押したとき・置いたとき・30 分ごとの更新で MktWidget が予約する。 */
class RefreshJob : JobService() {
    override fun onStartJob(params: JobParameters): Boolean {
        Thread {
            Refresher.run(this, READ_TIMEOUT_MS)
            jobFinished(params, false)
        }.start()
        return true
    }

    override fun onStopJob(params: JobParameters) = false

    companion object {
        // 急ぎの仕事は少なくとも 1 分動けるので、その中に収める。サーバーは裏で中身を作っておくのでふだんは 1 秒以内。
        // 久しぶりに Tailscale がつながるときや、サーバーを立て直した直後のために長めに待つ（2026-12-14 本人の希望）
        const val CONNECT_TIMEOUT_MS = 10_000
        const val READ_TIMEOUT_MS = 45_000
        fun schedule(c: Context) { scheduler(c).schedule(jobInfo(c)) }
    }
}
