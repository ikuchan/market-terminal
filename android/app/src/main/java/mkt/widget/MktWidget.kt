package mkt.widget

import android.app.PendingIntent
import android.app.job.JobInfo
import android.app.job.JobScheduler
import android.appwidget.AppWidgetManager
import android.appwidget.AppWidgetProvider
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.widget.RemoteViews

/** ホーム画面のウィジェット。取りに行くのは RefreshJob（ここでは待たない）。 */
class MktWidget : AppWidgetProvider() {
    override fun onUpdate(context: Context, manager: AppWidgetManager, ids: IntArray) {
        draw(context, Store.load(context))
        refreshNow(context)
    }

    override fun onReceive(context: Context, intent: Intent) {
        if (intent.action == ACTION_REFRESH) refreshNow(context) else super.onReceive(context, intent)
    }

    /** その場で取りに行く（受け取りの持ち時間は約 10 秒なので 8 秒まで）。間に合わなければ控えの仕事に回す。 */
    private fun refreshNow(context: Context) {
        val pending = goAsync()
        // 押したことが分かるように、取り終わって描き直すまで「更新中…」にする
        val busy = RemoteViews(context.packageName, R.layout.widget).apply { setTextViewText(R.id.refresh, "更新中…") }
        val manager = AppWidgetManager.getInstance(context)
        manager.partiallyUpdateAppWidget(manager.getAppWidgetIds(ComponentName(context, MktWidget::class.java)), busy)
        Thread {
            try {
                Refresher.run(context, 8_000)
                if (Store.load(context)?.stale != false) RefreshJob.schedule(context)
            } finally {
                pending.finish()
            }
        }.start()
    }

    companion object {
        const val ACTION_REFRESH = "mkt.widget.REFRESH"
        const val REFRESH_LABEL = "↻ 更新"

        fun draw(context: Context, s: Shown?, error: String? = null) {
            val v = RemoteViews(context.packageName, R.layout.widget)
            v.setTextViewText(R.id.header, if (s == null) "MKT" else header(s))
            v.setTextViewText(R.id.refresh, REFRESH_LABEL)
            v.setTextViewText(R.id.indices, s?.indices ?: "")
            val lines = RemoteViews.RemoteCollectionItems.Builder()
            newsLines(s, error).forEachIndexed { i, text ->
                val line = RemoteViews(context.packageName, R.layout.widget_news_item)
                line.setTextViewText(R.id.line, text)
                // 一覧の中は root の押下が届かないので、行ごとに。リンクがあれば記事を、無ければ端末を開く
                val fill = Intent()
                newsLink(s, i)?.let { fill.putExtra(OpenTerminal.EXTRA_URL, it) }
                line.setOnClickFillInIntent(R.id.line, fill)
                lines.addItem(i.toLong(), line)
            }
            v.setRemoteAdapter(R.id.news, lines.build())
            val refresh = Intent(context, MktWidget::class.java).setAction(ACTION_REFRESH)
            v.setOnClickPendingIntent(R.id.refresh,
                PendingIntent.getBroadcast(context, 0, refresh, PendingIntent.FLAG_IMMUTABLE))
            val open = Intent(context, OpenTerminal::class.java)  // 端末をアプリの中で開く
            v.setOnClickPendingIntent(R.id.root,
                PendingIntent.getActivity(context, 1, open, PendingIntent.FLAG_IMMUTABLE))
            v.setPendingIntentTemplate(R.id.news,  // 行の押下の元。行ごとの中身を足すので MUTABLE
                PendingIntent.getActivity(context, 2, open, PendingIntent.FLAG_MUTABLE))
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
        val links = p.getString("links", "")!!.lines().filter { it.isNotEmpty() }
        return Shown(indices, p.getString("news", "")!!, p.getString("updated", "")!!, p.getBoolean("stale", false), links)
    }
    fun save(c: Context, s: Shown) {
        c.getSharedPreferences(NAME, Context.MODE_PRIVATE).edit()
            .putString("indices", s.indices).putString("news", s.news).putString("updated", s.updated)
            .putBoolean("stale", s.stale).putString("links", s.links.joinToString("\n")).apply()
    }
}

internal fun scheduler(c: Context) = c.getSystemService(JobScheduler::class.java)

internal fun jobInfo(c: Context): JobInfo =
    JobInfo.Builder(1, ComponentName(c, RefreshJob::class.java))
        .setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY).build()
