package com.example.trackerv2.unified
import android.annotation.SuppressLint
import android.graphics.Bitmap
import android.graphics.Color
import android.os.Bundle
import android.text.InputType
import android.view.Gravity
import android.view.View
import android.view.WindowManager
import android.webkit.CookieManager
import android.webkit.WebResourceError
import android.webkit.WebResourceRequest
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.*
import androidx.activity.OnBackPressedCallback
import androidx.appcompat.app.AppCompatActivity
import androidx.recyclerview.widget.LinearLayoutManager
import androidx.recyclerview.widget.RecyclerView
import com.google.android.material.button.MaterialButton
import com.google.android.material.card.MaterialCardView
import com.google.android.material.dialog.MaterialAlertDialogBuilder
import java.util.concurrent.ExecutorService
import java.util.concurrent.Executors
class MainActivity : AppCompatActivity() {
    private lateinit var store: SecureStore
    private val network: ExecutorService = Executors.newSingleThreadExecutor()
    private var pageCursor: String? = null
    private lateinit var status: TextView
    private lateinit var adapter: EvidenceAdapter
    private var loading = false
    private var currentScreen = "home"
    private var trackingWebView: WebView? = null
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.setFlags(WindowManager.LayoutParams.FLAG_SECURE, WindowManager.LayoutParams.FLAG_SECURE)
        store = SecureStore(this)
        onBackPressedDispatcher.addCallback(this, object : OnBackPressedCallback(true) {
            override fun handleOnBackPressed() {
                val web = trackingWebView
                if (currentScreen == "tracking" && web?.canGoBack() == true) web.goBack()
                else if (currentScreen != "home") showHome()
                else finish()
            }
        })
        showHome()
    }
    private fun showHome() {
        destroyTrackingWebView()
        currentScreen = "home"
        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setBackgroundColor(Color.rgb(16, 19, 26))
            setPadding(18.dp(this@MainActivity), 20.dp(this@MainActivity), 18.dp(this@MainActivity), 20.dp(this@MainActivity))
        }
        root.addView(label("Tracker V2", 28, Color.WHITE))
        root.addView(label("追跡操作とC2PA証拠を1つのアプリで管理", 14, Color.rgb(184, 201, 214)).apply {
            setPadding(0, 6.dp(this@MainActivity), 0, 20.dp(this@MainActivity))
        })
        root.addView(homeCard("追跡を開く", "Pi映像上で対象を選択し、追跡・停止・ARM・非常停止を操作します。") { showTracking() })
        root.addView(homeCard("C2PA証拠を開く", "サーバに保存された対象画像、SHA-256、C2PA来歴と再検証結果を表示します。") {
            if (store.load().ready()) showEvidenceList() else showSettings(true)
        })
        root.addView(homeCard("接続と認証の設定", "追跡Piのアドレスと、証拠閲覧専用のCloudflare認証情報を設定します。") { showSettings(false) })
        setContentView(root)
    }
    @SuppressLint("SetJavaScriptEnabled")
    private fun showTracking() {
        destroyTrackingWebView()
        currentScreen = "tracking"
        val root = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setBackgroundColor(Color.rgb(16, 19, 26)) }
        root.addView(toolbar("追跡操作", "ホーム") { showHome() })
        val controls = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            setPadding(10.dp(this@MainActivity), 4.dp(this@MainActivity), 10.dp(this@MainActivity), 4.dp(this@MainActivity))
        }
        val address = edit("Piアドレス", store.load().trackingUrl, false)
        controls.addView(address, LinearLayout.LayoutParams(0, 50.dp(this), 1f))
        controls.addView(MaterialButton(this).apply { text = "接続"; isAllCaps = false }, LinearLayout.LayoutParams(-2, 50.dp(this)))
        root.addView(controls)
        val trackingStatus = label("未接続", 12, Color.rgb(180, 196, 210)).apply {
            setPadding(14.dp(this@MainActivity), 2.dp(this@MainActivity), 14.dp(this@MainActivity), 5.dp(this@MainActivity))
        }
        root.addView(trackingStatus)
        val progress = ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal).apply { max = 100; visibility = View.GONE }
        root.addView(progress, LinearLayout.LayoutParams(-1, 3.dp(this)))
        val web = WebView(this).apply {
            settings.apply {
                javaScriptEnabled = true
                domStorageEnabled = true
                allowFileAccess = false
                allowContentAccess = false
                mixedContentMode = WebSettings.MIXED_CONTENT_NEVER_ALLOW
                setSupportMultipleWindows(false)
                javaScriptCanOpenWindowsAutomatically = false
                builtInZoomControls = false
                displayZoomControls = false
            }
            CookieManager.getInstance().setAcceptThirdPartyCookies(this, false)
            webChromeClient = object : android.webkit.WebChromeClient() {
                override fun onProgressChanged(view: WebView?, newProgress: Int) {
                    progress.progress = newProgress
                    progress.visibility = if (newProgress in 1..99) View.VISIBLE else View.GONE
                }
            }
            webViewClient = object : WebViewClient() {
                override fun shouldOverrideUrlLoading(view: WebView?, request: WebResourceRequest?): Boolean {
                    val target = request?.url?.toString() ?: return true
                    return !TrackingAddress.sameOrigin(address.text.toString(), target)
                }
                override fun onPageStarted(view: WebView?, url: String?, favicon: Bitmap?) { trackingStatus.text = "接続中…" }
                override fun onPageFinished(view: WebView?, url: String?) { trackingStatus.text = "接続済み（API tokenはPi画面内へ入力）" }
                override fun onReceivedError(view: WebView?, request: WebResourceRequest?, error: WebResourceError?) {
                    if (request?.isForMainFrame == true) trackingStatus.text = "接続失敗: ${error?.description ?: "unknown"}"
                }
            }
        }
        trackingWebView = web
        root.addView(web, LinearLayout.LayoutParams(-1, 0, 1f))
        (controls.getChildAt(1) as MaterialButton).setOnClickListener {
            try {
                val normalized = TrackingAddress.normalize(address.text.toString())
                address.setText(normalized)
                val current = store.load()
                store.save(current.copy(trackingUrl = normalized))
                web.loadUrl(normalized)
            } catch (error: Exception) { toast(error.message ?: "追跡先を確認してください") }
        }
        setContentView(root)
        try {
            val normalized = TrackingAddress.normalize(address.text.toString())
            address.setText(normalized)
            web.loadUrl(normalized)
        } catch (error: Exception) { trackingStatus.text = error.message }
    }
    private fun showEvidenceList() {
        destroyTrackingWebView()
        currentScreen = "evidence"
        val root = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setBackgroundColor(Color.rgb(16, 19, 26)) }
        root.addView(toolbar("C2PA証拠", "ホーム") { showHome() })
        status = label("保存済みの対象画像を読み込みます…", 13, Color.rgb(180, 196, 210)).apply {
            setPadding(18.dp(this@MainActivity), 10.dp(this@MainActivity), 18.dp(this@MainActivity), 8.dp(this@MainActivity))
        }
        root.addView(status)
        adapter = EvidenceAdapter { showDetail(it) }
        val list = RecyclerView(this).apply {
            layoutManager = LinearLayoutManager(this@MainActivity)
            adapter = this@MainActivity.adapter
            overScrollMode = RecyclerView.OVER_SCROLL_IF_CONTENT_SCROLLS
        }
        root.addView(list, LinearLayout.LayoutParams(-1, 0, 1f))
        root.addView(MaterialButton(this).apply {
            text = "さらに読み込む"; isAllCaps = false; setOnClickListener { loadEvidence(true) }
        }, LinearLayout.LayoutParams(-1, -2).apply { setMargins(18.dp(this@MainActivity), 4.dp(this@MainActivity), 18.dp(this@MainActivity), 12.dp(this@MainActivity)) })
        setContentView(root)
        pageCursor = null
        loadEvidence(false)
    }
    private fun loadEvidence(append: Boolean) {
        if (loading) return
        val settings = store.load()
        if (!settings.ready()) { showSettings(true); return }
        loading = true
        status.text = "安全に同期中…"
        network.execute {
            try {
                val page = EvidenceApi(settings).list(if (append) pageCursor else null)
                runOnUiThread {
                    if (append) adapter.append(page.items) else adapter.replace(page.items)
                    pageCursor = page.nextCursor
                    status.text = if (page.items.isEmpty() && !append) "まだ証拠は保存されていません" else "最新の証拠を同期しました"
                }
            } catch (_: Exception) {
                runOnUiThread { status.text = "同期できません。設定・Cloudflare Access・通信を確認してください。" }
            } finally { loading = false }
        }
    }
    private fun showDetail(item: EvidenceItem) {
        currentScreen = "detail"
        setContentView(loadingScreen("証拠を検証中…"))
        val settings = store.load()
        network.execute {
            try {
                val api = EvidenceApi(settings)
                val detail = api.detail(item.uploadId)
                val provenance = api.provenance(item.uploadId)
                val image = api.image(item.uploadId)
                runOnUiThread { renderDetail(detail, provenance, image) }
            } catch (_: Exception) {
                runOnUiThread {
                    MaterialAlertDialogBuilder(this).setTitle("表示できません")
                        .setMessage("証拠の取得または再検証に失敗しました。通信と認証設定を確認してください。")
                        .setPositiveButton("一覧へ") { _, _ -> showEvidenceList() }.show()
                }
            }
        }
    }
    private fun renderDetail(detail: EvidenceDetail, provenance: Provenance, image: Bitmap) {
        currentScreen = "detail"
        val scroll = ScrollView(this)
        val root = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setBackgroundColor(Color.rgb(16, 19, 26)); setPadding(0, 0, 0, 20.dp(this@MainActivity)) }
        root.addView(toolbar("証拠の詳細", "一覧") { showEvidenceList() })
        root.addView(ImageView(this).apply {
            setImageBitmap(image); adjustViewBounds = true; scaleType = ImageView.ScaleType.FIT_CENTER
            contentDescription = "保存された対象画像"
            setPadding(12.dp(this@MainActivity), 8.dp(this@MainActivity), 12.dp(this@MainActivity), 8.dp(this@MainActivity))
        }, LinearLayout.LayoutParams(-1, -2))
        val verified = provenance.ok && provenance.trusted && provenance.shaOk
        val summary = ManifestSummaryParser.summarize(provenance.manifest)
        root.addView(infoCard("検証結果", if (verified) "✓ 検証済み証拠" else "! 検証に失敗しました", if (verified) Color.rgb(92, 220, 145) else Color.rgb(255, 190, 83)))
        root.addView(infoCard("検証の根拠", "画像ハッシュ: ${if (provenance.shaOk) "SHA-256一致" else "SHA-256不一致"}\nC2PA署名: ${if (provenance.trusted) "Trusted（信頼アンカーで検証済み）" else provenance.state}\n再検証時刻: ${formatTimestamp(provenance.verifiedAt)}"))
        root.addView(infoCard("記録", "受信: ${formatTimestamp(detail.item.receivedAt)}\n端末: ${detail.item.deviceId}\nイベント: ${detail.item.eventType}\nサイズ: ${formatBytes(detail.item.sizeBytes)}"))
        val provenanceText = listOfNotNull(
            summary.title?.let { "タイトル: $it" },
            summary.generator?.let { "生成元: $it" },
            summary.manifestId?.let { "マニフェストID: $it" },
            summary.assertionLabels.takeIf { it.isNotEmpty() }?.let { "来歴の主張: ${it.joinToString("、")}" },
        ).ifEmpty { listOf("表示できるC2PA要約項目はありません") }.joinToString("\n")
        root.addView(infoCard("C2PA来歴の要約", provenanceText))
        root.addView(infoCard("照合用ID", "画像SHA-256\n${detail.item.sha256}\n\n保存記録ID\n${detail.recordHash}", monospace = true))
        root.addView(MaterialButton(this).apply {
            text = "技術詳細（C2PA JSON）を表示"; isAllCaps = false
            setOnClickListener { showRawManifest(provenance.manifest) }
        }, LinearLayout.LayoutParams(-1, -2).apply { setMargins(14.dp(this@MainActivity), 8.dp(this@MainActivity), 14.dp(this@MainActivity), 6.dp(this@MainActivity)) })
        scroll.addView(root); setContentView(scroll)
    }
    private fun showRawManifest(manifest: org.json.JSONObject) {
        val content = TextView(this).apply {
            text = manifest.toString(2); textSize = 12f; setTextColor(Color.rgb(220, 228, 236))
            typeface = android.graphics.Typeface.MONOSPACE; setPadding(18.dp(this@MainActivity), 14.dp(this@MainActivity), 18.dp(this@MainActivity), 14.dp(this@MainActivity))
        }
        MaterialAlertDialogBuilder(this).setTitle("技術詳細（C2PA JSON）")
            .setView(ScrollView(this).apply { addView(content) })
            .setPositiveButton("閉じる", null).show()
    }
    private fun showSettings(firstLaunch: Boolean) {
        destroyTrackingWebView()
        currentScreen = "settings"
        val current = store.load()
        val scroll = ScrollView(this)
        val root = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setBackgroundColor(Color.rgb(16, 19, 26)); setPadding(18.dp(this@MainActivity), 10.dp(this@MainActivity), 18.dp(this@MainActivity), 24.dp(this@MainActivity)) }
        root.addView(toolbar("統合アプリ設定", "ホーム") { showHome() })
        root.addView(label("入力値はAndroid Keystoreで暗号化保存します。Pi送信用の証拠トークンは入力しないでください。", 14, Color.rgb(190, 205, 218)).apply { setPadding(0, 8.dp(this@MainActivity), 0, 14.dp(this@MainActivity)) })
        val tracking = edit("追跡Pi URL（LANまたはTailscale）", current.trackingUrl, false)
        val url = edit("証拠サーバURL（HTTPS）", current.baseUrl.ifBlank { ServerAddress.DEFAULT }, false)
        val viewer = edit("閲覧専用Bearerトークン", current.viewerToken, true)
        val clientId = edit("Cloudflare Access Client ID", current.cloudflareClientId, true)
        val clientSecret = edit("Cloudflare Access Client Secret", current.cloudflareClientSecret, true)
        listOf(tracking, url, viewer, clientId, clientSecret).forEach { root.addView(it, LinearLayout.LayoutParams(-1, -2).apply { setMargins(0, 6.dp(this@MainActivity), 0, 6.dp(this@MainActivity)) }) }
        root.addView(MaterialButton(this).apply {
            text = if (firstLaunch) "保存して証拠一覧を開く" else "設定を保存"; isAllCaps = false
            setOnClickListener {
                try {
                    val value = ViewerSettings(
                        trackingUrl = tracking.text.toString(), baseUrl = url.text.toString(),
                        viewerToken = viewer.text.toString(), cloudflareClientId = clientId.text.toString(),
                        cloudflareClientSecret = clientSecret.text.toString())
                    TrackingAddress.normalize(value.trackingUrl)
                    store.save(value)
                    if (firstLaunch && store.load().ready()) showEvidenceList() else showHome()
                } catch (error: Exception) { toast(error.message ?: "設定を保存できません") }
            }
        })
        if (!firstLaunch) root.addView(MaterialButton(this).apply {
            text = "端末内の設定と認証情報を削除"; isAllCaps = false
            setOnClickListener { store.clear(); showHome() }
        })
        scroll.addView(root); setContentView(scroll)
    }
    private fun homeCard(title: String, description: String, action: () -> Unit) = MaterialCardView(this).apply {
        radius = 18.dp(this@MainActivity).toFloat(); cardElevation = 3f; strokeWidth = 1.dp(this@MainActivity)
        strokeColor = Color.rgb(53, 68, 85); setCardBackgroundColor(Color.rgb(29, 36, 47)); isClickable = true; isFocusable = true
        val content = LinearLayout(this@MainActivity).apply { orientation = LinearLayout.VERTICAL; setPadding(18.dp(this@MainActivity), 17.dp(this@MainActivity), 18.dp(this@MainActivity), 17.dp(this@MainActivity)) }
        content.addView(label(title, 19, Color.WHITE)); content.addView(label(description, 13, Color.rgb(190, 205, 218)).apply { setPadding(0, 7.dp(this@MainActivity), 0, 0) })
        addView(content); setOnClickListener { action() }
        layoutParams = LinearLayout.LayoutParams(-1, -2).apply { setMargins(0, 7.dp(this@MainActivity), 0, 7.dp(this@MainActivity)) }
    }
    private fun toolbar(title: String, action: String, listener: () -> Unit): LinearLayout = LinearLayout(this).apply {
        gravity = Gravity.CENTER_VERTICAL; setPadding(0, 8.dp(this@MainActivity), 0, 6.dp(this@MainActivity))
        addView(label(title, 22, Color.WHITE), LinearLayout.LayoutParams(0, -2, 1f))
        addView(MaterialButton(this@MainActivity).apply { text = action; isAllCaps = false; setOnClickListener { listener() } })
    }
    private fun infoCard(title: String, text: String, color: Int = Color.rgb(224, 231, 238), monospace: Boolean = false) = MaterialCardView(this).apply {
        radius = 16.dp(this@MainActivity).toFloat(); cardElevation = 2f; setCardBackgroundColor(Color.rgb(29, 36, 47))
        val inside = LinearLayout(this@MainActivity).apply { orientation = LinearLayout.VERTICAL; setPadding(16.dp(this@MainActivity), 14.dp(this@MainActivity), 16.dp(this@MainActivity), 14.dp(this@MainActivity)) }
        inside.addView(label(title, 15, Color.WHITE)); inside.addView(label(text, 13, color).apply { setPadding(0, 8.dp(this@MainActivity), 0, 0); if (monospace) typeface = android.graphics.Typeface.MONOSPACE })
        addView(inside); layoutParams = LinearLayout.LayoutParams(-1, -2).apply { setMargins(14.dp(this@MainActivity), 7.dp(this@MainActivity), 14.dp(this@MainActivity), 7.dp(this@MainActivity)) }
    }
    private fun label(text: String, size: Int, color: Int) = TextView(this).apply { this.text = text; textSize = size.toFloat(); setTextColor(color) }
    private fun edit(hint: String, value: String, secret: Boolean) = EditText(this).apply {
        this.hint = hint; setText(value); setTextColor(Color.WHITE); setHintTextColor(Color.rgb(165, 180, 195))
        inputType = if (secret) InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_PASSWORD else InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_URI
    }
    private fun loadingScreen(message: String) = FrameLayout(this).apply { setBackgroundColor(Color.rgb(16, 19, 26)); addView(label(message, 17, Color.WHITE), FrameLayout.LayoutParams(-2, -2, Gravity.CENTER)) }
    private fun toast(message: String) = Toast.makeText(this, message, Toast.LENGTH_LONG).show()
    private fun destroyTrackingWebView() {
        trackingWebView?.apply { stopLoading(); loadUrl("about:blank"); clearHistory(); removeAllViews(); destroy() }
        trackingWebView = null
    }
    override fun onDestroy() { destroyTrackingWebView(); network.shutdownNow(); super.onDestroy() }
}
