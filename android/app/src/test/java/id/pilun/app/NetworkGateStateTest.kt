package id.pilun.app

import org.junit.Assert.*
import org.junit.Test

class NetworkGateStateTest {
    @Test fun seluruhKombinasiKapabilitas() {
        val bits = listOf(false, true)
        for (internet in bits) for (validated in bits) for (portal in bits) {
            val expected = if (internet && validated && !portal)
                NetworkGateStatus.OPEN else NetworkGateStatus.BLOCKED
            assertEquals(
                "$internet/$validated/$portal", expected,
                NetworkGateState.fromCapabilities(internet, validated, portal)
            )
        }
    }

    @Test fun seluruhTransisiDanValiditasToken() {
        assertEquals(NetworkGateStatus.CHECKING, NetworkGateState().status)
        for (before in NetworkGateStatus.values()) {
            for (after in NetworkGateStatus.values()) {
                val old = NetworkGateState(before, 17L)
                val next = old.transitionTo(after)
                val invalidated = before == NetworkGateStatus.OPEN && before != after
                val gen = if (invalidated) 18L else 17L
                assertEquals(after, next.status)
                assertEquals(gen, next.generation)
                if (before == after) assertSame(old, next)
                if (after == NetworkGateStatus.OPEN) {
                    assertEquals(gen, requireNotNull(next.openToken()))
                    assertTrue(next.accepts(gen))
                } else {
                    assertNull(next.openToken())
                    assertFalse(next.accepts(gen))
                }
                assertFalse(next.accepts(gen - 1))
            }
        }
    }

    @Test fun pemulihanTidakMenghidupkanTokenLama() {
        val first = NetworkGateState().transitionTo(NetworkGateStatus.OPEN)
        for (closed in listOf(NetworkGateStatus.BLOCKED, NetworkGateStatus.CHECKING)) {
            val recovered = first.transitionTo(closed).transitionTo(NetworkGateStatus.OPEN)
            assertFalse(recovered.accepts(requireNotNull(first.openToken())))
            assertTrue(recovered.accepts(requireNotNull(recovered.openToken())))
        }
    }
}
