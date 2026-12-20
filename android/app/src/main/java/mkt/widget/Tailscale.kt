package mkt.widget

import android.content.Context
import android.content.Intent
import android.util.Log

/**
 * スマホの Tailscale に「つないで」と頼む（取れないとき。朝に Tailscale が切れていて取れないことが続いた 2026-12-19）。
 * Tailscale の Android 版が自動化アプリ向けに受け付ける合図で、公式の説明書には無い。版によって名前が違うという記録が
 * あるので両方送る。つながっているときに送っても何も起きない。裏から送ると Android に止められて効かないことがある。
 */
object Tailscale {
    private const val PACKAGE = "com.tailscale.ipn"
    private val ACTIONS = listOf("$PACKAGE.CONNECT_VPN", "$PACKAGE.VPN_CONNECT")

    fun connect(c: Context) {
        for (a in ACTIONS) {
            try {
                c.sendBroadcast(Intent(a).setClassName(PACKAGE, "$PACKAGE.IPNReceiver"))
            } catch (e: Exception) {
                Log.w("mkt", "Tailscale に頼めない", e)
            }
        }
    }
}
