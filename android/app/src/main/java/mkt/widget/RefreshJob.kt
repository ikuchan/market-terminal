package mkt.widget

import android.app.job.JobParameters
import android.app.job.JobService
import android.content.Context
import android.util.Log
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL

/** /api/widget を取りに行き、ウィジェットを描き直す。サーバーが冷えていると十数秒かかるので、別のスレッドで待つ。 */
class RefreshJob : JobService() {
    override fun onStartJob(params: JobParameters): Boolean {
        Thread {
            val fetched = try { fetch() } catch (e: Exception) { Log.w("mkt", "取れない", e); null }
            val shown = next(Store.load(this), fetched)
            Store.save(this, shown)
            MktWidget.draw(this, shown)
            jobFinished(params, false)
        }.start()
        return true
    }

    override fun onStopJob(params: JobParameters) = false

    private fun fetch(): Shown {
        val c = URL(BuildConfig.TERMINAL_URL.trimEnd('/') + "/api/widget").openConnection() as HttpURLConnection
        c.connectTimeout = 10_000
        c.readTimeout = 40_000  // 冷えたサーバーは指数・ニュース・翻訳を取りに行くので長めに
        try {
            check(c.responseCode == 200) { "HTTP ${c.responseCode}" }
            val j = JSONObject(c.inputStream.bufferedReader().readText())
            return Shown(j.getString("indices"), j.getString("news"), j.getString("updated"))
        } finally {
            c.disconnect()
        }
    }

    companion object {
        fun schedule(c: Context) { scheduler(c).schedule(jobInfo(c)) }
    }
}
