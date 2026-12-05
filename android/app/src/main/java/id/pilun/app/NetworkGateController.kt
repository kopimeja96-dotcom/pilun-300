package id.pilun.app

import android.view.ViewGroup
import android.webkit.WebView

/**
 * Satu instance per Activity. Semua metode, termasuk accepts(), hanya
 * dipanggil di main thread. Factory tidak mengirim event dari konstruktor.
 */
internal class NetworkGateController(
    private val overlay: NetworkBlockOverlay,
    sourceFactory: ((NetworkGateState) -> Unit) -> NetworkGateSource,
    private val onSessionOpened: (Long) -> Unit,
    private val onSessionClosed: () -> Unit
) {
    private val source = sourceFactory(::onStateChanged)
    private var web: WebView? = null
    private var activeToken: Long? = null
    private var disposed = false

    init {
        overlay.render(source.state.status)
    }

    fun start() {
        if (!disposed) source.start()
    }

    fun reconcile() {
        if (!disposed) source.reconcile()
    }

    fun stop() {
        if (!disposed) source.stop()
    }

    fun openToken(): Long? {
        if (disposed) return null
        return activeToken?.takeIf { source.state.accepts(it) }
    }

    fun accepts(token: Long): Boolean =
        !disposed && activeToken == token && source.state.accepts(token)

    /**
     * Activity membuat halaman baru di main thread, belum terpasang dan
     * belum loadUrl. Setelah metode ini dipanggil, controller pemiliknya,
     * juga bila token ditolak. loadUrl hanya jika hasilnya true.
     */
    fun attachWeb(token: Long, container: ViewGroup, page: WebView): Boolean {
        require(page.parent == null && page !== web) {
            "attachWeb memerlukan WebView baru tanpa parent"
        }
        if (!accepts(token)) {
            page.destroy()
            return false
        }
        discardWeb()
        container.removeAllViews()
        container.addView(page)
        web = page
        return true
    }

    /** Panggil di onDestroy, juga ketika Activity dibuat ulang. */
    fun dispose() {
        if (disposed) return
        disposed = true
        try {
            source.stop()
        } finally {
            lock(NetworkGateStatus.CHECKING)
        }
    }

    private fun onStateChanged(state: NetworkGateState) {
        if (disposed) return
        val token = state.openToken()
        if (token == null) {
            lock(state.status)
            return
        }
        if (activeToken == token) return
        activeToken = token
        overlay.render(NetworkGateStatus.OPEN)
        // Ini notifikasi untuk memulai tampilan baru, bukan replay aksi.
        onSessionOpened(token)
    }

    private fun lock(status: NetworkGateStatus) {
        val hadSession = activeToken != null
        activeToken = null
        overlay.render(status)
        discardWeb()
        if (hadSession) onSessionClosed()
    }

    private fun discardWeb() {
        val old = web ?: return
        web = null
        old.stopLoading()
        (old.parent as? ViewGroup)?.removeView(old)
        old.destroy()
    }
}
