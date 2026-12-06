package id.pilun.app

import android.view.ViewGroup
import android.webkit.WebView
import android.widget.FrameLayout
import androidx.test.platform.app.InstrumentationRegistry
import org.junit.Assert.*
import org.junit.Test

class NetworkGateInFlightTest {
    private class Source(val notify: (NetworkGateState) -> Unit) : NetworkGateSource {
        override var state = NetworkGateState()
            private set
        fun send(status: NetworkGateStatus) {
            state = state.transitionTo(status)
            notify(state)
        }
        override fun start() = Unit
        override fun reconcile() = Unit
        override fun stop() = send(NetworkGateStatus.CHECKING)
    }

    @Test fun pemulihanTidakMemasangHalamanDariSesiLama() {
        val ins = InstrumentationRegistry.getInstrumentation()
        ins.runOnMainSync {
            val ctx = ins.targetContext
            val container = FrameLayout(ctx)
            lateinit var src: Source
            val opened = mutableListOf<Long>()
            var closed = 0
            val gate = NetworkGateController(
                NetworkBlockOverlay(ctx, container),
                { notify -> Source(notify).also { src = it } },
                { token -> opened += token },
                { closed++ }
            )
            try {
                src.send(NetworkGateStatus.OPEN)
                val old = requireNotNull(gate.openToken())
                val first = WebView(ctx)
                assertTrue(gate.attachWeb(old, container, first))
                src.send(NetworkGateStatus.BLOCKED)
                assertNull(gate.openToken())
                assertNull(first.parent)
                assertEquals(0, container.childCount)

                src.send(NetworkGateStatus.OPEN)
                val fresh = requireNotNull(gate.openToken())
                src.send(NetworkGateStatus.OPEN)
                assertEquals(listOf(old, fresh), opened)
                assertEquals(1, closed)
                assertFalse(gate.accepts(old))

                val current = WebView(ctx)
                assertTrue(gate.attachWeb(fresh, container, current))
                assertFalse(gate.attachWeb(old, container, WebView(ctx)))
                assertSame(current, container.getChildAt(0))
                assertSame(container as ViewGroup, current.parent)
            } finally {
                gate.dispose()
            }
            assertNull(gate.openToken())
            assertEquals(2, closed)
            assertEquals(0, container.childCount)
        }
    }
}
