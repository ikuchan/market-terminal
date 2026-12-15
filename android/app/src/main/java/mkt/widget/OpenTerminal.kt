package mkt.widget

import android.annotation.SuppressLint
import android.app.Activity
import android.content.Intent
import android.graphics.Color
import android.net.Uri
import android.os.Bundle
import android.view.View
import android.view.WindowInsets
import android.webkit.WebResourceRequest
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.FrameLayout

/** 端末（market-terminal の画面）をアプリの中で開く。ニュースの記事など、外のページはブラウザで開く。 */
class OpenTerminal : Activity() {
    private lateinit var web: WebView

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        // アプリを開いたら、ウィジェットも描き直して取りに行く（入れ直しのあと、Android がウィジェットを最初の見た目のまま
        // 呼ばないことがある。押せばアプリが開くので、それで直る。起動時に動く仕組みは Play プロテクトに有害と判定されたので使わない）
        sendBroadcast(Intent(this, MktWidget::class.java).setAction(MktWidget.ACTION_REFRESH))
        // ウィジェットの見出しから：記事をブラウザで開いて、ここは閉じる
        val article = intent.getStringExtra(EXTRA_URL)
        if (savedInstanceState == null && article != null && (article.startsWith("https://") || article.startsWith("http://"))) {
            startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(article)))
            finish()
            return
        }
        val home = Uri.parse(BuildConfig.TERMINAL_URL)
        web = WebView(this).apply {
            setBackgroundColor(Color.BLACK)
            settings.javaScriptEnabled = true
            settings.domStorageEnabled = true
            webViewClient = object : WebViewClient() {
                override fun shouldOverrideUrlLoading(view: WebView, req: WebResourceRequest): Boolean {
                    if (req.url.host == home.host) return false  // 端末の中はここで
                    startActivity(Intent(Intent.ACTION_VIEW, req.url))
                    return true
                }
            }
        }
        // 画面の上下（時計の帯・操作の帯・キーボード）に重ならないように。WebView は自分の余白を無視するので、外の枠に余白を付ける
        val frame = FrameLayout(this).apply {
            setBackgroundColor(Color.BLACK)
            addView(web)
            setOnApplyWindowInsetsListener { v: View, insets: WindowInsets ->
                val bars = insets.getInsets(WindowInsets.Type.systemBars() or WindowInsets.Type.ime())
                v.setPadding(bars.left, bars.top, bars.right, bars.bottom)
                WindowInsets.CONSUMED
            }
        }
        window.decorView.setBackgroundColor(Color.BLACK)
        setContentView(frame)
        if (savedInstanceState == null) web.loadUrl(home.toString()) else web.restoreState(savedInstanceState)
    }

    override fun onSaveInstanceState(outState: Bundle) {
        super.onSaveInstanceState(outState)
        web.saveState(outState)
    }

    @Deprecated("戻るボタンで、端末の中の前の画面へ")
    override fun onBackPressed() {
        if (web.canGoBack()) web.goBack() else super.onBackPressed()
    }

    companion object {
        const val EXTRA_URL = "mkt.widget.URL"
    }
}
