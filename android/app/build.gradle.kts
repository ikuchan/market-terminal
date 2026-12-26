import java.util.Properties

plugins { id("com.android.application") }

// サーバー（Tailscale の中の market-terminal）のアドレス。公開リポジトリには入れず、local.properties の terminal.url から読む
// terminal.ip はそのサーバーの Tailscale の住所（100.x）。名前が引けないときだけ使う
val local = Properties().apply {
    rootProject.file("local.properties").takeIf { it.exists() }?.inputStream()?.use { load(it) }
}
val terminalUrl: String = local.getProperty("terminal.url", "")
val terminalIp: String = local.getProperty("terminal.ip", "")

android {
    namespace = "mkt.widget"
    compileSdk = 36
    defaultConfig {
        applicationId = "mkt.widget"; minSdk = 31; targetSdk = 36; versionCode = 21; versionName = "0.21"
        // 自動更新を試すとき（emu.py）だけ、中身が同じで番号の新しいものを作る
        (findProperty("mkt.code") as String?)?.let { versionCode = it.toInt(); versionName = "0.$it" }
        buildConfigField("String", "TERMINAL_URL", "\"$terminalUrl\"")
        buildConfigField("String", "TERMINAL_IP", "\"$terminalIp\"")
    }
    buildTypes {
        // スマホに入れるのもこれ（鍵を変えると上書きできないので debug の鍵のまま）。中身を外から調べられる開発用の印は、要らないので外す
        debug { isDebuggable = false }
        // PC の仮想スマホで試すためだけのもの（.claude/skills/verify/emu.py）。暗号なしの http を許すので、スマホに入れる debug とは分ける。
        // 10.0.2.2 は仮想スマホから見た PC の 127.0.0.1
        create("emu") {
            initWith(getByName("debug"))
            matchingFallbacks += "debug"
            buildConfigField("String", "TERMINAL_URL", "\"http://10.0.2.2:8100\"")
            buildConfigField("String", "TERMINAL_IP", "\"\"")
        }
    }
    buildFeatures { buildConfig = true }
}
dependencies { implementation(project(":core")) }
