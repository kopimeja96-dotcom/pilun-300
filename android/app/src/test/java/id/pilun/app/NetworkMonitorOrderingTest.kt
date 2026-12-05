package id.pilun.app

import org.junit.Assert.*
import org.junit.Test
import java.util.ArrayDeque

class NetworkMonitorOrderingTest {
    private class Callback(val signal: () -> Unit)

    private class Harness {
        val events = mutableListOf<String>()
        val queue = ArrayDeque<() -> Unit>()
        val callbacks = mutableListOf<Callback>()
        val removed = mutableListOf<Callback>()
        var reads = 0
        var failRegistration = false
        var denySnapshot = false
        var observed = NetworkGateStatus.OPEN
        val source = OrderedNetworkSource(
            checkThread = {},
            makeCallback = { signal -> Callback(signal) },
            register = { cb ->
                events += "register"
                callbacks += cb
                if (failRegistration) throw IllegalStateException("test")
            },
            unregister = { cb -> removed += cb },
            post = { task -> queue.addLast(task) },
            snapshot = {
                events += "snapshot"
                reads++
                if (denySnapshot) throw SecurityException("test")
                observed
            },
            changed = {}
        )
    }

    @Test fun eventLamaTidakMembacaSnapshotSesudahRestart() {
        val h = Harness()
        h.source.start()
        assertEquals(listOf("register", "snapshot"), h.events)
        val old = h.callbacks.single()
        val token = requireNotNull(h.source.state.openToken())

        old.signal()
        assertEquals(1, h.reads) // callback tidak membaca sinkron
        h.source.stop()
        assertSame(old, h.removed.single())
        assertEquals(NetworkGateStatus.CHECKING, h.source.state.status)
        h.source.start()
        assertFalse(h.source.state.accepts(token))
        assertEquals(2, h.reads)

        h.observed = NetworkGateStatus.BLOCKED
        h.queue.removeFirst().invoke()
        assertEquals(2, h.reads)
        assertEquals(NetworkGateStatus.OPEN, h.source.state.status)

        h.callbacks.last().signal()
        assertEquals(2, h.reads)
        h.queue.removeFirst().invoke()
        assertEquals(3, h.reads)
        assertEquals(NetworkGateStatus.BLOCKED, h.source.state.status)
    }

    @Test fun registrasiGagalTidakMembacaSnapshotDanBisaDicobaLagi() {
        val h = Harness()
        h.failRegistration = true
        h.source.start()
        h.callbacks.single().signal()
        h.queue.removeFirst().invoke()
        h.source.reconcile()
        assertEquals(0, h.reads)
        assertEquals(NetworkGateStatus.BLOCKED, h.source.state.status)
        h.failRegistration = false
        h.source.start()
        assertEquals(NetworkGateStatus.OPEN, h.source.state.status)
    }

    @Test fun startBerulangRekonsiliasiTanpaRegistrasiKedua() {
        val h = Harness()
        h.source.start()
        h.denySnapshot = true
        h.source.start()
        assertEquals(1, h.callbacks.size)
        assertEquals(2, h.reads)
        assertEquals(NetworkGateStatus.BLOCKED, h.source.state.status)
    }
}
