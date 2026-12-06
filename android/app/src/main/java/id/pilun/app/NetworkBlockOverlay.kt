package id.pilun.app

import android.content.Context
import android.graphics.Color
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.view.accessibility.AccessibilityNodeInfo
import android.view.inputmethod.InputMethodManager
import android.widget.FrameLayout
import android.widget.TextView

/** Buat di main thread, sebelum root dipasang melalui setContentView. */
internal class NetworkBlockOverlay(
    context: Context,
    private val content: ViewGroup
) {
    val root = FrameLayout(context)

    private val message = TextView(context).apply {
        gravity = Gravity.CENTER
        val pad = (24 * resources.displayMetrics.density).toInt()
        setPadding(pad, pad, pad, pad)
        textSize = 18f
        setTextColor(Color.BLACK)
        setBackgroundColor(Color.WHITE)
        isFocusableInTouchMode = true
        isClickable = true // Konsumsi sentuhan; tidak ada aksi atau tombol.
        importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_YES
        accessibilityLiveRegion = View.ACCESSIBILITY_LIVE_REGION_POLITE
    }

    private val originalAccessibility = content.importantForAccessibility
    private val originalFocusPolicy = content.descendantFocusability
    private var shown: NetworkGateStatus? = null

    init {
        require(content.parent == null) { "Kontainer konten sudah punya parent" }
        root.addView(content, fullSize())
        root.addView(message, fullSize())
        render(NetworkGateStatus.CHECKING)
    }

    fun render(status: NetworkGateStatus) {
        if (shown == status) return
        val wasLocked = shown != null && shown != NetworkGateStatus.OPEN
        shown = status

        if (status == NetworkGateStatus.OPEN) {
            message.clearFocus()
            message.visibility = View.GONE
            content.importantForAccessibility = originalAccessibility
            content.descendantFocusability = originalFocusPolicy
            content.visibility = View.VISIBLE
            return
        }

        if (!wasLocked) {
            val token = root.windowToken
            if (token != null) {
                root.context.getSystemService(InputMethodManager::class.java)
                    ?.hideSoftInputFromWindow(token, 0)
            }
            content.findFocus()?.clearFocus()
            content.descendantFocusability = ViewGroup.FOCUS_BLOCK_DESCENDANTS
            content.importantForAccessibility =
                View.IMPORTANT_FOR_ACCESSIBILITY_NO_HIDE_DESCENDANTS
            content.visibility = View.GONE
        }
        message.text = when (status) {
            NetworkGateStatus.CHECKING -> "Memeriksa koneksi internet…"
            else -> "Aplikasi memerlukan koneksi internet. " +
                "Layar ini akan terbuka otomatis setelah koneksi pulih."
        }
        message.visibility = View.VISIBLE
        message.requestFocus()
        if (!wasLocked && message.isAttachedToWindow && message.isShown) {
            val accessibility = root.context.getSystemService(
                android.view.accessibility.AccessibilityManager::class.java
            )
            if (accessibility?.isTouchExplorationEnabled == true) {
                message.performAccessibilityAction(
                    AccessibilityNodeInfo.ACTION_ACCESSIBILITY_FOCUS, null
                )
            }
        }
    }

    private fun fullSize() = FrameLayout.LayoutParams(
        ViewGroup.LayoutParams.MATCH_PARENT,
        ViewGroup.LayoutParams.MATCH_PARENT
    )
}
