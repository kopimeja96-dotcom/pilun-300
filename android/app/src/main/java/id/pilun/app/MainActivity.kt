package id.pilun.app

import android.app.Activity
import android.content.Intent
import android.os.Bundle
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
    private var web: WebView? = null

    /** Kait provisioning Fitur 4; terlihat untuk uji instrumentasi. */
    var provisioningUi: ProvisioningKunciUi? = null

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        wadah = FrameLayout(this)
        // Panel provisioning di atas konten mesin; aplikasi TIDAK diblokir
        // walau kunci belum terpasang (keputusan rancangan Fitur 4).
        val brankas = BrankasProses.ambil(this)
        PilunDriveBridge.pasang(brankas, BuildConfig.PILUN_DRIVE_ROOT_ID)
        val ui = ProvisioningKunciUi(this, brankas)
        provisioningUi = ui
        val akar = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            addView(ui.buatTampilan())
            addView(wadah)
        }
        setContentView(akar)
        pesan("Memulai mesin PILUN…")

        val konteks = applicationContext
        pekerja.execute {
            try {
                val info = MesinLokal.mulai(konteks)
                runOnUiThread {
                    if (!isFinishing && !isDestroyed) tampilkan(info)
                }
            } catch (e: Exception) {
                val jenis = e.javaClass.simpleName
                runOnUiThread {
                    if (!isFinishing && !isDestroyed) {
                        pesan("Mesin PILUN gagal dimulai ($jenis).")
                    }
                }
            }
        }
    }

    private fun pesan(teks: String) {
        wadah.removeAllViews()
        wadah.addView(TextView(this).apply { text = teks })
    }

    private fun tampilkan(info: InfoMesin) {
        val tujuan = info.urlBukti
        val halaman = WebView(this)
        web = halaman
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
            ): Boolean {
                // loadUrl awal dipanggil aplikasi; tidak ada navigasi pengguna
                // atau redirect yang diperlukan dalam halaman bukti.
                return true
            }

            override fun shouldInterceptRequest(
                view: WebView,
                request: WebResourceRequest
            ): WebResourceResponse? {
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

        wadah.removeAllViews()
        wadah.addView(halaman)
        halaman.loadUrl(tujuan, info.headerBukti())
    }

    @Deprecated("Delegasi hasil pemilih berkas provisioning")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        if (provisioningUi?.tanganiHasil(requestCode, resultCode, data) == true) return
        super.onActivityResult(requestCode, resultCode, data)
    }

    override fun onDestroy() {
        web?.let {
            it.stopLoading()
            wadah.removeView(it)
            it.destroy()
        }
        web = null
        // Activity bukan pemilik mesin. Rotasi tidak menghentikan listener.
        super.onDestroy()
    }
}
