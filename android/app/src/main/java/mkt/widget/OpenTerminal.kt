package mkt.widget

import android.app.Activity
import android.content.Intent
import android.net.Uri
import android.os.Bundle

/** アプリのアイコンを押したとき：端末（PWA）をブラウザで開くだけ。一度開くと、ウィジェットも確実に動き出す。 */
class OpenTerminal : Activity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(BuildConfig.TERMINAL_URL)))
        finish()
    }
}
