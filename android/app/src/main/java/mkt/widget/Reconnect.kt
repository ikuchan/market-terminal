package mkt.widget

import android.app.Activity
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.widget.Toast

/**
 * ウィジェットの「↻ 再接続」から開く、見えない小さな画面。Tailscale に「つないで」と頼み、つながるのを少し待って
 * 取り直し、閉じる。画面を開いている間に頼むとつながる（裏から頼むと Android に止められる。2026-12-20 実機）。
 */
class Reconnect : Activity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        Toast.makeText(this, "Tailscale につないでいます…", Toast.LENGTH_SHORT).show()
        Tailscale.connect(this)
        Handler(Looper.getMainLooper()).postDelayed({
            sendBroadcast(MktWidget.refreshIntent(this))
            finish()
        }, WAIT_MS)
    }

    companion object {
        const val WAIT_MS = 3_000L
    }
}
