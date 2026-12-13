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
        c.connectTimeout = 8_000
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

/** 30 分ごとの更新の控え。Android が後回しにすることがあるので、押したときと置いたときは MktWidget がその場で取りに行く。 */
class RefreshJob : JobService() {
    override fun onStartJob(params: JobParameters): Boolean {
        Thread {
            Refresher.run(this, 40_000)  // 冷えたサーバーは指数・ニュース・翻訳を取りに行くので長めに
            jobFinished(params, false)
        }.start()
        return true
    }

    override fun onStopJob(params: JobParameters) = false

    companion object {
        fun schedule(c: Context) { scheduler(c).schedule(jobInfo(c)) }
    }
}
