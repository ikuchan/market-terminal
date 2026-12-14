import java.util.Properties

plugins { id("com.android.application") }

// サーバー（Tailscale の中の market-terminal）のアドレス。公開リポジトリには入れず、local.properties の terminal.url から読む
val terminalUrl: String = Properties().apply {
    rootProject.file("local.properties").takeIf { it.exists() }?.inputStream()?.use { load(it) }
}.getProperty("terminal.url", "")

android {
    namespace = "mkt.widget"
    compileSdk = 36
    defaultConfig {
        applicationId = "mkt.widget"; minSdk = 31; targetSdk = 36; versionCode = 11; versionName = "0.11"
        buildConfigField("String", "TERMINAL_URL", "\"$terminalUrl\"")
    }
    buildFeatures { buildConfig = true }
}
dependencies { implementation(project(":core")) }
