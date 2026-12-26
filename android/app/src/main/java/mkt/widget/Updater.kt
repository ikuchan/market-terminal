package mkt.widget

import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.pm.PackageInstaller
import android.util.Log
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL
import java.security.MessageDigest

/**
 * 自分で新しい版に入れ替わる（2026-12-26 本人の希望）。端末の画面を開いて PC につながったときに置き場を見て、新しければ取って入れる。
 * 画面を閉じたら入れない。署名が違うものは Android が断る。手本は G-bowl の Updater.kt。
 */
object Updater {
    @Volatile private var busy = false
    @Volatile private var tried = 0  // 一度入れようとした番号。確認画面で断られたあと、くり返し出さないため
    /** いま見えている端末の画面。無ければ入れない。 */
    @Volatile var screen: OpenTerminal? = null

    fun check(context: Context) {
        val c = context.applicationContext
        if (busy || !c.packageManager.canRequestPackageInstalls()) return
        busy = true
        Thread {
            try { update(c) } catch (e: Exception) {
                Log.w("mkt", "入れ替えられない", e)
                say("")  // 次に開いたときにやり直す
            } finally { busy = false }
        }.start()
    }

    fun say(text: String) { screen?.let { it.runOnUiThread { it.showBar(text) } } }

    private fun update(c: Context) {
        val r = open("version.txt") { newer(it.inputStream.bufferedReader().readText(), BuildConfig.VERSION_CODE) } ?: return
        if (r.code == tried) return
        say("新しい版 ${r.name} を取っています…")
        val installer = c.packageManager.packageInstaller
        installer.mySessions.forEach { installer.abandonSession(it.sessionId) }  // 前に途中で終わったもの
        val id = installer.createSession(PackageInstaller.SessionParams(PackageInstaller.SessionParams.MODE_FULL_INSTALL).apply {
            setAppPackageName(c.packageName)
            setRequireUserAction(PackageInstaller.SessionParams.USER_ACTION_NOT_REQUIRED)
        })
        var committed = false
        try {
            installer.openSession(id).use { s ->
                val sha = MessageDigest.getInstance("SHA-256")
                open("mkt.apk") { h ->
                    s.openWrite("apk", 0, h.contentLengthLong).use { out ->
                        val buf = ByteArray(65536)
                        h.inputStream.use { i -> while (true) { val n = i.read(buf); if (n < 0) break; sha.update(buf, 0, n); out.write(buf, 0, n) } }
                        s.fsync(out)
                    }
                }
                if (sha.digest().joinToString("") { "%02x".format(it) } != r.sha256) throw IOException("中身が知らせと合わない")
                if (screen == null) return  // 取っている間に画面を閉じた。次に開いたときに
                say("${r.name} に入れ替えます。画面が閉じたら、もう一度開いてください")
                tried = r.code
                s.commit(PendingIntent.getBroadcast(c, id, Intent(c, UpdateResult::class.java),
                    PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_MUTABLE).intentSender)  // 結果を書き込んでもらうので MUTABLE
                committed = true
            }
        } finally { if (!committed) installer.abandonSession(id) }
    }

    private fun <T> open(file: String, use: (HttpURLConnection) -> T): T {
        val h = URL("${BuildConfig.TERMINAL_URL.trimEnd('/')}/app/$file").openConnection() as HttpURLConnection
        h.connectTimeout = 8_000; h.readTimeout = 15_000; h.useCaches = false
        try {
            if (h.responseCode != 200) throw IOException("HTTP ${h.responseCode}")
            return use(h)
        } finally { h.disconnect() }
    }
}

/** 入れ替えの結果。確認が要ると言われたら Android の確認画面を出す。入れ替わったら、新しい版でウィジェットを描き直す。 */
class UpdateResult : BroadcastReceiver() {
    override fun onReceive(c: Context, i: Intent) {
        when (val st = i.getIntExtra(PackageInstaller.EXTRA_STATUS, PackageInstaller.STATUS_FAILURE)) {
            PackageInstaller.STATUS_PENDING_USER_ACTION -> {
                Updater.say("確認の画面で「更新」を押してください")
                @Suppress("DEPRECATION")  // 新しい書き方は Android 13 から
                i.getParcelableExtra<Intent>(Intent.EXTRA_INTENT)?.let { Updater.screen?.startActivity(it) }
            }
            PackageInstaller.STATUS_SUCCESS -> c.sendBroadcast(MktWidget.refreshIntent(c))
            PackageInstaller.STATUS_FAILURE_ABORTED -> Updater.say("")  // 本人が確認の画面で断った
            else -> Updater.say("新しい版を入れられませんでした（$st）")
        }
    }
}
