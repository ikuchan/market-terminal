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
        applicationId = "mkt.widget"; minSdk = 31; targetSdk = 36; versionCode = 12; versionName = "0.12"
        buildConfigField("String", "TERMINAL_URL", "\"$terminalUrl\"")
        buildConfigField("String", "TERMINAL_IP", "\"$terminalIp\"")
    }
    buildFeatures { buildConfig = true }
}
dependencies { implementation(project(":core")) }
