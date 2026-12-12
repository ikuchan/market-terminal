package mkt.widget

import android.app.PendingIntent
import android.app.job.JobInfo
import android.app.job.JobScheduler
import android.appwidget.AppWidgetManager
import android.appwidget.AppWidgetProvider
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.widget.RemoteViews

/** ホーム画面のウィジェット。取りに行くのは RefreshJob（ここでは待たない）。 */
class MktWidget : AppWidgetProvider() {
    override fun onUpdate(context: Context, manager: AppWidgetManager, ids: IntArray) {
        draw(context, Store.load(context))
        RefreshJob.schedule(context)
    }

    override fun onReceive(context: Context, intent: Intent) {
        if (intent.action == ACTION_REFRESH) RefreshJob.schedule(context) else super.onReceive(context, intent)
    }

    companion object {
        const val ACTION_REFRESH = "mkt.widget.REFRESH"

        fun draw(context: Context, s: Shown?) {
            val v = RemoteViews(context.packageName, R.layout.widget)
            v.setTextViewText(R.id.header, (if (s == null) "MKT" else header(s)) + "  ↻")
            v.setTextViewText(R.id.indices, s?.indices ?: "")
            v.setTextViewText(R.id.news, s?.news ?: "読み込み中…")
            val refresh = Intent(context, MktWidget::class.java).setAction(ACTION_REFRESH)
            v.setOnClickPendingIntent(R.id.header,
                PendingIntent.getBroadcast(context, 0, refresh, PendingIntent.FLAG_IMMUTABLE))
            val open = Intent(Intent.ACTION_VIEW, Uri.parse(BuildConfig.TERMINAL_URL))
            v.setOnClickPendingIntent(R.id.root,
                PendingIntent.getActivity(context, 1, open, PendingIntent.FLAG_IMMUTABLE))
            val manager = AppWidgetManager.getInstance(context)
            manager.updateAppWidget(ComponentName(context, MktWidget::class.java), v)
        }
    }
}

/** 前に取れた中身を残しておく（つながらないときに空にしない）。 */
object Store {
    private const val NAME = "shown"
    fun load(c: Context): Shown? {
        val p = c.getSharedPreferences(NAME, Context.MODE_PRIVATE)
        val indices = p.getString("indices", null) ?: return null
        return Shown(indices, p.getString("news", "")!!, p.getString("updated", "")!!, p.getBoolean("stale", false))
    }
    fun save(c: Context, s: Shown) {
        c.getSharedPreferences(NAME, Context.MODE_PRIVATE).edit()
            .putString("indices", s.indices).putString("news", s.news).putString("updated", s.updated)
            .putBoolean("stale", s.stale).apply()
    }
}

internal fun scheduler(c: Context) = c.getSystemService(JobScheduler::class.java)

internal fun jobInfo(c: Context): JobInfo =
    JobInfo.Builder(1, ComponentName(c, RefreshJob::class.java))
        .setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY).build()
