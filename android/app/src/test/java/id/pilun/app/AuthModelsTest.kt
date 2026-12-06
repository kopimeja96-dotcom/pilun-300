package id.pilun.app

import org.junit.Assert.*
import org.junit.Test

class AuthModelsTest {
    private fun identity(
        id: String = "personel-1",
        unit: String = "unit-1",
        peran: List<String> = listOf("anggota"),
        email: String = "a@example.test",
        ok: Boolean = true,
        ket: String = ""
    ): AuthIdentity = AuthIdentity(
        id = id,
        unit = unit,
        peran = peran,
        email = email,
        ok = ok,
        ket = ket
    )

    private fun marker() = AuthPinMarker("hash-uji-bukan-pin")

    private fun rejected(block: () -> Unit) {
        try {
            block()
            fail("Seharusnya menolak kontrak yang tidak sah")
        } catch (_: IllegalArgumentException) {
            return
        }
    }

    @Test fun kodePythonDikenaliPersis() {
        for (code in AuthCode.values()) {
            assertEquals(code, AuthCode.fromPython(code.name))
        }
        for (unknown in listOf("", "ok", "OK", "KODE_ASING")) {
            rejected { AuthCode.fromPython(unknown) }
        }
    }

    @Test fun identitasTidakMenormalisasiIdAtauEmail() {
        val value = AuthIdentity(" Personel-A ", "", emptyList(), "A@Example.test")
        assertEquals(" Personel-A ", value.id)
        assertEquals("A@Example.test", value.email)
        assertTrue(value.ok)
        assertEquals("", value.ket)
        rejected { AuthIdentity("", "", emptyList(), "") }
        rejected { AuthIdentity("p", "", emptyList(), "", ok = false) }
    }

    @Test fun peranDisalinDanTidakDapatDimutasi() {
        val roles = ArrayList<String>()
        roles.add("anggota")
        val value = identity(peran = roles)
        assertEquals(listOf("anggota"), value.peran)
        roles.add("pengelola")
        assertEquals(listOf("anggota"), value.peran)
        try {
            (value.peran as MutableList<String>).add("pengelola")
            fail("Peran harus tidak dapat dimutasi")
        } catch (_: UnsupportedOperationException) {
            assertEquals(listOf("anggota"), value.peran)
        }
    }

    @Test fun penandaHanyaDibukaSecaraEksplisit() {
        val value = marker()
        assertEquals("hash-uji-bukan-pin", value.forRevalidation())
        assertEquals("AuthPinMarker(redacted)", value.toString())
        rejected { AuthPinMarker("") }
    }

    @Test fun hasilOkMembukaAkses() {
        val person = identity()
        val pinMarker = marker()
        val value = AuthResult(
            AuthCode.OK,
            autentikasi = true,
            akses = true,
            identitas = person,
            validasiPin = pinMarker,
            sampai = "2030-01-31"
        )
        assertTrue(value.autentikasi)
        assertTrue(value.akses)
        assertSame(person, value.identitas)
        assertSame(pinMarker, value.validasiPin)
        assertEquals("2030-01-31", value.sampai)
        assertFalse(value.kegagalanKredensial)
        assertFalse(value.dapatDicobaLagi)
    }

    @Test fun hasilLanggananDitolakTetapTerautentikasi() {
        val value = AuthResult(
            AuthCode.LANGGANAN_DITOLAK,
            autentikasi = true,
            identitas = identity(),
            validasiPin = marker(),
            sampai = "2030-01-31",
            ket = "langganan berakhir 2030-01-31"
        )
        assertTrue(value.autentikasi)
        assertFalse(value.akses)
        assertFalse(value.kegagalanKredensial)
        assertFalse(value.dapatDicobaLagi)
        assertEquals("2030-01-31", value.sampai)
    }

    @Test fun hasilGalatTransportDapatDicobaUlang() {
        for (code in listOf(
            AuthCode.LAYANAN_SEMENTARA,
            AuthCode.JARINGAN_TIDAK_TERSEDIA
        )) {
            val value = AuthResult(
                code,
                autentikasi = true,
                identitas = identity(),
                validasiPin = marker(),
                dapatDicobaUlang = true
            )
            assertTrue(value.autentikasi)
            assertFalse(value.akses)
            assertTrue(value.dapatDicobaUlang)
            assertFalse(value.kegagalanKredensial)
        }
        assertFalse(AuthCode.dapatDicobaUlang(AuthCode.KREDENSIAL_DITOLAK))
        assertTrue(AuthCode.dapatDicobaUlang(AuthCode.LAYANAN_SEMENTARA))
        assertTrue(AuthCode.dapatDicobaUlang(AuthCode.JARINGAN_TIDAK_TERSEDIA))
        for (code in AuthCode.values()) {
            assertEquals(
                code in setOf(AuthCode.LAYANAN_SEMENTARA, AuthCode.JARINGAN_TIDAK_TERSEDIA),
                AuthCode.dapatDicobaUlang(code)
            )
        }
    }

    @Test fun hanyaKredensialDitolakDitandaiSebagaiPinGagal() {
        for (code in AuthCode.values()) {
            val authenticated =
                code == AuthCode.OK || code == AuthCode.LANGGANAN_DITOLAK
            val value = AuthResult(
                code,
                autentikasi = authenticated,
                akses = code == AuthCode.OK,
                identitas = if (authenticated) identity() else null,
                validasiPin = if (authenticated) marker() else null
            )
            assertEquals(
                code.name,
                code == AuthCode.KREDENSIAL_DITOLAK,
                value.kegagalanKredensial
            )
        }
    }

    @Test fun hasilTidakKonsistenDitolak() {
        rejected { AuthResult(AuthCode.OK) }
        rejected {
            AuthResult(AuthCode.DRIVE_GAGAL, akses = true)
        }
        rejected {
            AuthResult(AuthCode.DRIVE_GAGAL, identitas = identity())
        }
        rejected {
            AuthResult(AuthCode.DRIVE_GAGAL, validasiPin = marker())
        }
        rejected {
            AuthResult(
                AuthCode.DRIVE_GAGAL,
                autentikasi = true,
                identitas = identity()
            )
        }
        rejected { AuthResult(AuthCode.LANGGANAN_DITOLAK) }
        rejected {
            AuthResult(
                AuthCode.KREDENSIAL_DITOLAK,
                autentikasi = true,
                identitas = identity(),
                validasiPin = marker()
            )
        }
        rejected {
            AuthResult(AuthCode.KREDENSIAL_DITOLAK, dapatDicobaUlang = true)
        }
    }

    @Test fun representasiStringTidakMembocorkanIsiSensitif() {
        val person = identity()
        val pinMarker = marker()
        val value = AuthResult(
            AuthCode.OK,
            autentikasi = true,
            akses = true,
            identitas = person,
            validasiPin = pinMarker,
            ket = "keterangan-uji-jangan-dicatat"
        )
        val printed = listOf(person, pinMarker, value).joinToString()
        for (sensitive in listOf(
            "personel-1",
            "a@example.test",
            "hash-uji-bukan-pin",
            "keterangan-uji-jangan-dicatat"
        )) {
            assertFalse(sensitive, printed.contains(sensitive))
        }
    }
}
