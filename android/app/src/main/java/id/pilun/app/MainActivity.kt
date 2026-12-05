package id.pilun.app

import android.app.Activity
import android.content.Intent
import android.os.Bundle
import android.view.View
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.TextView
import java.io.ByteArrayInputStream
import java.util.concurrent.Executors

class MainActivity : Activity() {
    companion object {
        private val pekerja = Executors.newSingleThreadExecutor()
    }

    private lateinit var wadah: FrameLayout
    private lateinit var overlay: NetworkBlockOverlay
    private lateinit var gate: NetworkGateController

    /** Kait provisioning Fitur 4; terlihat untuk uji instrumentasi. */
    var provisioningUi: ProvisioningKunciUi? = null

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val brankas = BrankasProses.ambil(this)
        PilunDriveBridge.pasang(brankas, BuildConfig.PILUN_DRIVE_ROOT_ID)
        wadah = FrameLayout(this)
        val konten = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
        }
        overlay = NetworkBlockOverlay(this, konten)
        gate = NetworkGateController(
            overlay = overlay,
            sourceFactory = { listener -> AndroidNetworkMonitor(this, listener) },
            onSessionOpened = { token ->
                provisioningUi?.segarkanStatus()
                mulaiMesin(token)
            },
            onSessionClosed = {
                provisioningUi?.batalkanSesi()
                wadah.removeAllViews()
            }
        )
        val ui = ProvisioningKunciUi(this, brankas, gate::openToken, gate::accepts)
        provisioningUi = ui
        konten.addView(ui.buatTampilan())
        konten.addView(wadah)
        // Overlay sudah CHECKING, konten GONE. Belum ada loadUrl atau pekerja.
        setContentView(overlay.root)
    }

    override fun onStart() {
        super.onStart()
        // start() juga merekonsiliasi bila callback sudah terdaftar.
        gate.start()
        overlay.root.visibility = View.VISIBLE
    }

    override fun onResume() {
        super.onResume()
        gate.reconcile()
    }

    override fun onStop() {
        // Picker dapat menghentikan Activity tanpa mengakhiri sesi jaringan.
        overlay.root.visibility = View.INVISIBLE
        super.onStop()
    }

    private fun mulaiMesin(token: Long) {
        if (!bolehTampil(token)) return
        pesan("Memulai mesin PILUN…")
        val konteks = applicationContext
        pekerja.execute {
            try {
                val info = MesinLokal.mulai(konteks)
                runOnUiThread {
                    if (bolehTampil(token)) tampilkan(info, token)
                }
            } catch (e: Exception) {
                val jenis = e.javaClass.simpleName
                runOnUiThread {
                    if (bolehTampil(token)) pesan("Mesin PILUN gagal dimulai ($jenis).")
                }
            }
        }
    }

    private fun bolehTampil(token: Long): Boolean =
        !isFinishing && !isDestroyed && gate.accepts(token)

    private fun pesan(teks: String) {
        wadah.removeAllViews()
        wadah.addView(TextView(this).apply { text = teks })
    }

    private fun tampilkan(info: InfoMesin, token: Long) {
        if (!bolehTampil(token)) return
        val tujuan = info.urlBukti
        val halaman = WebView(this)
        halaman.settings.apply {
            javaScriptEnabled = false
            domStorageEnabled = false
            allowFileAccess = false
            allowContentAccess = false
            cacheMode = WebSettings.LOAD_NO_CACHE
            mixedContentMode = WebSettings.MIXED_CONTENT_NEVER_ALLOW
            setSupportMultipleWindows(false)
        }

        halaman.webViewClient = object : WebViewClient() {
            override fun shouldOverrideUrlLoading(
                view: WebView,
                request: WebResourceRequest
            ): Boolean = true

            override fun shouldInterceptRequest(
                view: WebView,
                request: WebResourceRequest
            ): WebResourceResponse? {
                // Callback ini bukan tempat membaca gate yang main-thread-only.
                if (request.isForMainFrame &&
                    request.method == "GET" &&
                    request.url.toString() == tujuan
                ) return null

                return WebResourceResponse(
                    "text/plain", "UTF-8", 403, "Forbidden",
                    mapOf("Cache-Control" to "no-store"),
                    ByteArrayInputStream(ByteArray(0))
                )
            }
        }

        // attachWeb mengambil kepemilikan, termasuk jika token ditolak.
        if (gate.attachWeb(token, wadah, halaman)) {
            halaman.loadUrl(tujuan, info.headerBukti())
        }
    }

    @Deprecated("Delegasi hasil pemilih berkas provisioning")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        if (requestCode == ProvisioningKunciUi.KODE_MINTA_BERKAS) {
            gate.reconcile()
            provisioningUi?.tanganiHasil(requestCode, resultCode, data)
            return
        }
        super.onActivityResult(requestCode, resultCode, data)
    }

    // Tidak ada handler Back untuk overlay atau riwayat WebView.
    // Back mengikuti perilaku Activity/sistem; tidak dapat menyingkap konten.
    override fun onDestroy() {
        provisioningUi?.lepaskan()
        gate.dispose()
        provisioningUi = null
        // MesinLokal dimiliki proses, bukan Activity.
        super.onDestroy()
    }
}
