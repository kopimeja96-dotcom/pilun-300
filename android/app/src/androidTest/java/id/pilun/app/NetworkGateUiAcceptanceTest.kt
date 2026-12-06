package id.pilun.app

import android.view.View
import android.view.ViewGroup
import android.widget.FrameLayout
import android.widget.TextView
import androidx.test.platform.app.InstrumentationRegistry
import org.junit.Assert.*
import org.junit.Test

class NetworkGateUiAcceptanceTest {
    @Test fun kunciMenyembunyikanKontenDanPulihMengembalikanKebijakanAsli() {
        val ins = InstrumentationRegistry.getInstrumentation()
        ins.runOnMainSync {
            val content = FrameLayout(ins.targetContext)
            content.importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_YES
            content.descendantFocusability = ViewGroup.FOCUS_AFTER_DESCENDANTS
            val overlay = NetworkBlockOverlay(ins.targetContext, content)
            val msg = overlay.root.getChildAt(1) as TextView

            fun locked(text: String) {
                assertEquals(text, msg.text.toString())
                assertEquals(View.VISIBLE, msg.visibility)
                assertTrue(msg.isClickable)
                assertEquals(View.GONE, content.visibility)
                assertEquals(
                    View.IMPORTANT_FOR_ACCESSIBILITY_NO_HIDE_DESCENDANTS,
                    content.importantForAccessibility
                )
                assertEquals(ViewGroup.FOCUS_BLOCK_DESCENDANTS, content.descendantFocusability)
            }

            locked("Memeriksa koneksi internet…")
            repeat(2) {
                overlay.render(NetworkGateStatus.BLOCKED)
                locked("Aplikasi memerlukan koneksi internet. " +
                    "Layar ini akan terbuka otomatis setelah koneksi pulih.")
                overlay.render(NetworkGateStatus.OPEN)
                assertEquals(View.GONE, msg.visibility)
                assertEquals(View.VISIBLE, content.visibility)
                assertEquals(View.IMPORTANT_FOR_ACCESSIBILITY_YES, content.importantForAccessibility)
                assertEquals(ViewGroup.FOCUS_AFTER_DESCENDANTS, content.descendantFocusability)
            }
        }
    }
}
