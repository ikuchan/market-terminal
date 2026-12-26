package mkt.widget

import android.annotation.SuppressLint
import android.app.Activity
import android.content.Intent
import android.graphics.Color
import android.net.Uri
import android.os.Bundle
import android.provider.Settings
import android.view.View
import android.view.WindowInsets
import android.webkit.WebResourceError
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import android.view.Gravity
import android.widget.FrameLayout
import android.widget.TextView

/** 端末（market-terminal の画面）をアプリの中で開く。ニュースの記事など、外のページはブラウザで開く。 */
class OpenTerminal : Activity() {
    private lateinit var web: WebView
    private lateinit var note: TextView  // 読み込めないときに黒い画面の代わりに出す
    private lateinit var bar: TextView   // いちばん下の帯。自動更新の知らせと、許可のお願い
    private var failed = false
    private var tries = 0
    private val retry = Runnable { if (failed && Updater.screen === this) load() }

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        // アプリを開いたら、ウィジェットも描き直して取りに行く（入れ直しのあと、Android がウィジェットを最初の見た目のまま
        // 呼ばないことがある。押せばアプリが開くので、それで直る。起動時に動く仕組みは Play プロテクトに有害と判定されたので使わない）
        sendBroadcast(MktWidget.refreshIntent(this))
        // ウィジェットの見出しから：記事をブラウザで開いて、ここは閉じる
        val article = intent.getStringExtra(EXTRA_URL)
        if (savedInstanceState == null && article != null && (article.startsWith("https://") || article.startsWith("http://"))) {
            browse(Uri.parse(article))
            finish()
            return
        }
        val home = Uri.parse(BuildConfig.TERMINAL_URL)
        web = WebView(this).apply {
            setBackgroundColor(Color.BLACK)
            settings.javaScriptEnabled = true
            settings.domStorageEnabled = true
            settings.cacheMode = WebSettings.LOAD_NO_CACHE  // 控えが出ると、つながらないのに読めたことになり、下のつなぎ直しが動かない
            webViewClient = object : WebViewClient() {
                override fun shouldOverrideUrlLoading(view: WebView, req: WebResourceRequest): Boolean {
                    if (req.url.host == home.host) return false  // 端末の中はここで
                    browse(req.url)
                    return true
                }

                // 読み込めなければ（朝に Tailscale が切れていて黒い画面になった 2026-12-19）、Tailscale に頼んで読み込み直す
                override fun onReceivedError(view: WebView, req: WebResourceRequest, err: WebResourceError) {
                    if (!req.isForMainFrame || failed) return
                    if (tries < RETRIES) Tailscale.connect(this@OpenTerminal)
                    retryLater(if (tries < RETRIES) "Tailscale につないでいます…（${tries + 1}/$RETRIES）"
                        else "つながりません（${err.description}）\nTailscale のアプリを開いて、つながっているか見てください\n（つながれば、このまま画面が出ます）")
                }

                // PC には届くがサーバーが止まっている（立て直しの間、Tailscale が 502 を返す。2026-12-26 に絵だけの画面で止まった）
                override fun onReceivedHttpError(view: WebView, req: WebResourceRequest, res: WebResourceResponse) {
                    if (!req.isForMainFrame || failed || res.statusCode < 500) return
                    retryLater("サーバーを待っています…（${res.statusCode}）\n（戻れば、このまま画面が出ます）")
                }

                override fun onPageFinished(view: WebView, url: String) {
                    if (failed) return
                    note.visibility = View.GONE
                    if (tries > 0) sendBroadcast(MktWidget.refreshIntent(this@OpenTerminal))  // つなぎ直せたので「つながらず」のウィジェットも
                    tries = 0
                    Updater.check(this@OpenTerminal)
                }
            }
        }
        // 画面の上下（時計の帯・操作の帯・キーボード）に重ならないように。WebView は自分の余白を無視するので、外の枠に余白を付ける
        val frame = FrameLayout(this).apply {
            setBackgroundColor(Color.BLACK)
            addView(web)
            note = TextView(this@OpenTerminal).apply {
                setBackgroundColor(Color.BLACK)
                setTextColor(Color.rgb(0xFF, 0xB0, 0x00))
                textSize = 16f
                gravity = Gravity.CENTER
                setPadding(48, 48, 48, 48)
                visibility = View.GONE
            }
            addView(note)
            bar = TextView(this@OpenTerminal).apply {
                setBackgroundColor(Color.rgb(0x33, 0x24, 0x00))
                setTextColor(Color.rgb(0xFF, 0xB0, 0x00))
                textSize = 14f
                gravity = Gravity.CENTER
                setPadding(32, 40, 32, 40)
                visibility = View.GONE
            }
            addView(bar, FrameLayout.LayoutParams(FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.WRAP_CONTENT, Gravity.BOTTOM))
            setOnApplyWindowInsetsListener { v: View, insets: WindowInsets ->
                val bars = insets.getInsets(WindowInsets.Type.systemBars() or WindowInsets.Type.ime())
                v.setPadding(bars.left, bars.top, bars.right, bars.bottom)
                WindowInsets.CONSUMED
            }
        }
        window.decorView.setBackgroundColor(Color.BLACK)
        setContentView(frame)
        if (savedInstanceState == null) load() else web.restoreState(savedInstanceState)
    }

    private fun load() {
        web.removeCallbacks(retry)
        failed = false
        web.loadUrl(BuildConfig.TERMINAL_URL)
    }

    /** 案内を出し、画面を見ている間は試し続ける。隠れている間は休み、戻ったら onResume が試す。 */
    private fun retryLater(text: String) {
        failed = true
        tries++
        note.text = text
        note.visibility = View.VISIBLE
        web.postDelayed(retry, RETRY_WAIT_MS)
    }

    /** 記事はブラウザの側の束で開く。この画面と同じ束に入ると、次に見出しや数字を押しても前の記事が前に出るだけになる。 */
    private fun browse(url: Uri) = startActivity(Intent(Intent.ACTION_VIEW, url).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))

    fun showBar(text: String) {
        bar.text = text
        bar.visibility = if (text.isEmpty()) View.GONE else View.VISIBLE
        bar.setOnClickListener(null)
    }

    override fun onResume() {
        super.onResume()
        if (!::bar.isInitialized) return  // 記事を開くだけのとき
        Updater.screen = this
        if (failed) load()
        if (packageManager.canRequestPackageInstalls()) {
            showBar("")
            Updater.check(this)
        } else {
            showBar("ここを押して「MKT」のインストールを許可すると、次からアプリが自分で新しくなります")
            bar.setOnClickListener {
                startActivity(Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.parse("package:$packageName")))
            }
        }
    }

    override fun onPause() {
        if (Updater.screen === this) Updater.screen = null
        super.onPause()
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
        const val ACTION_ARTICLE = "mkt.widget.ARTICLE"
        const val EXTRA_URL = "mkt.widget.URL"
        const val RETRIES = 3
        const val RETRY_WAIT_MS = 5_000L
    }
}
