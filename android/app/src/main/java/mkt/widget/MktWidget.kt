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

/** ホーム画面のウィジェット。押したらその場で取りに行き、取れなければ RefreshJob に回す。 */
class MktWidget : AppWidgetProvider() {
    override fun onUpdate(context: Context, manager: AppWidgetManager, ids: IntArray) {
        draw(context, Store.load(context))
        refreshNow(context)
    }

    override fun onDisabled(context: Context) {  // 最後のウィジェットを消したら、30 分ごとの仕事もやめる
        scheduler(context).cancel(PERIODIC_JOB)
    }

    override fun onReceive(context: Context, intent: Intent) {
        when (intent.action) {
            ACTION_REFRESH -> refreshNow(context)
            else -> super.onReceive(context, intent)
        }
    }

    /**
     * 取りに行く。まずその場で（受け取りの持ち時間は約 10 秒なので 9 秒まで。サーバーは中身を作っておくのでふつうは 1 秒以内）。
     * 取れなければ仕事（RefreshJob、45 秒まで待つ）に回す。どちらでも最後に描き直すので「更新中…」のまま残らない。
     */
    private fun refreshNow(context: Context) {
        // 押したことが分かるように、取り終わって描き直すまで「更新中…」にする
        val busy = RemoteViews(context.packageName, R.layout.widget).apply { setTextViewText(R.id.refresh, "更新中…") }
        val manager = AppWidgetManager.getInstance(context)
        manager.partiallyUpdateAppWidget(manager.getAppWidgetIds(ComponentName(context, MktWidget::class.java)), busy)
        RefreshJob.schedulePeriodic(context)  // 予約が無ければ入れる（再起動で消えるので、押したとき・開いたときに入れ直す）
        val pending = goAsync()
        Thread {
            try {
                // 受け取りの持ち時間は約 10 秒。名前を引く処理で止まっても 8 秒で必ず終える（止まると次に押した分が待たされる）
                if (!Refresher.run(context, connectTimeoutMs = 4_000, readTimeoutMs = 5_000, deadlineMs = 8_000)) {
                    RefreshJob.schedule(context)
                }
            } finally {
                pending.finish()
            }
        }.start()
    }

    companion object {
        const val ACTION_REFRESH = "mkt.widget.REFRESH"

        /** 押した分は、前面扱いで Android に早く回してもらう（公式の文書にある印）。 */
        fun refreshIntent(c: Context): Intent =
            Intent(c, MktWidget::class.java).setAction(ACTION_REFRESH).addFlags(Intent.FLAG_RECEIVER_FOREGROUND)

        fun draw(context: Context, s: Shown?, error: String? = null) {
            val v = RemoteViews(context.packageName, R.layout.widget)
            v.setTextViewText(R.id.header, if (s == null) "MKT" else header(s))
            v.setTextViewText(R.id.refresh, refreshLabel(s))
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
            v.setOnClickPendingIntent(R.id.refresh,
                if (reconnects(s)) PendingIntent.getActivity(context, 3, Intent(context, Reconnect::class.java),
                    PendingIntent.FLAG_IMMUTABLE)
                else PendingIntent.getBroadcast(context, 0, refreshIntent(context), PendingIntent.FLAG_IMMUTABLE))
            val open = Intent(context, OpenTerminal::class.java)  // 端末をアプリの中で開く
            v.setOnClickPendingIntent(R.id.root,
                PendingIntent.getActivity(context, 1, open, PendingIntent.FLAG_IMMUTABLE))
            v.setPendingIntentTemplate(R.id.news,  // 行の押下の元。行ごとの中身を足すので MUTABLE
                // 数字の押下と同じ名前だと、端末が開いたままのとき Android は端末を前に出すだけで、記事の番地を渡さない
                PendingIntent.getActivity(context, 2, Intent(open).setAction(OpenTerminal.ACTION_ARTICLE), PendingIntent.FLAG_MUTABLE))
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
        return Shown(indices, p.getString("news", "")!!, p.getString("updated", "")!!, p.getBoolean("stale", false), links,
            p.getString("why", "")!!)
    }
    fun save(c: Context, s: Shown) {
        c.getSharedPreferences(NAME, Context.MODE_PRIVATE).edit()
            .putString("indices", s.indices).putString("news", s.news).putString("updated", s.updated)
            .putBoolean("stale", s.stale).putString("links", s.links.joinToString("\n"))
            .putString("why", s.why).apply()
    }
}

internal fun scheduler(c: Context) = c.getSystemService(JobScheduler::class.java)

internal const val PERIODIC_JOB = 2

/**
 * 30 分ごとに取りに行く仕事（2026-12-21）。ウィジェットの updatePeriodMillis だけでは、Android が 10 時間呼ばないことがあった
 * （サーバーの記録）。公式は仕事の予約を勧める。再起動のあとも残す設定（setPersisted）は起動時に動く許可が要り、それは
 * Play プロテクトに有害と判定されたので使わない。
 */
internal fun periodicJobInfo(c: Context): JobInfo =
    JobInfo.Builder(PERIODIC_JOB, ComponentName(c, RefreshJob::class.java))
        .setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY).setPeriodic(30 * 60 * 1000L).build()

// expedited は急ぎの仕事：Android が待たせずに回し、少なくとも 1 分は動ける。ただし電池の設定などで断られることがある
internal fun jobInfo(c: Context, expedited: Boolean): JobInfo =
    JobInfo.Builder(1, ComponentName(c, RefreshJob::class.java))
        .setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY).setExpedited(expedited).build()
