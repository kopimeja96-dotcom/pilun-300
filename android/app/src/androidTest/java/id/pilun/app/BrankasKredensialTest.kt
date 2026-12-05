package id.pilun.app

import android.content.Context
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith
import java.io.File
import java.security.KeyStore

/**
 * Irisan 2 Fitur 4: brankas kredensial di perangkat (Keystore asli).
 * Payload uji sintetis; brankas menyimpan byte apa adanya (validasi isi
 * adalah tugas ValidasiAkunLayanan, sudah dibuktikan di irisan 1).
 */
@RunWith(AndroidJUnit4::class)
class BrankasKredensialTest {

    private lateinit var konteks: Context
    private lateinit var direktoriUji: File
    private lateinit var brankas: BrankasKredensial

    private val payload = "{\"type\":\"service_account\",\"client_email\":\"fixture@pilun.invalid\"}"
        .toByteArray(Charsets.UTF_8)
    private val payloadLain = "{\"type\":\"service_account\",\"client_email\":\"lain@pilun.invalid\"}"
        .toByteArray(Charsets.UTF_8)

    @Before
    fun siapkan() {
        konteks = InstrumentationRegistry.getInstrumentation().targetContext
        direktoriUji = File(konteks.noBackupFilesDir, "uji-brankas").apply {
            deleteRecursively()
            mkdirs()
        }
        hapusAlias()
        brankas = BrankasKredensial(direktoriUji)
    }

    @After
    fun bersihkan() {
        direktoriUji.deleteRecursively()
        hapusAlias()
    }

    private fun keyStore(): KeyStore =
        KeyStore.getInstance("AndroidKeyStore").apply { load(null) }

    private fun hapusAlias() {
        val ks = keyStore()
        if (ks.containsAlias(KunciPembungkusAndroid.ALIAS)) {
            ks.deleteEntry(KunciPembungkusAndroid.ALIAS)
        }
    }

    @Test
    fun statusAwalBelumDipasang() {
        assertEquals(BrankasKredensial.Status.BELUM_DIPASANG, brankas.status())
        assertNull(brankas.pakaiJson { it })
    }

    @Test
    fun imporLaluBacaKembaliIdentik() {
        assertEquals(BrankasKredensial.HasilImpor.TERSIMPAN, brankas.impor(payload))
        assertEquals(BrankasKredensial.Status.TERPASANG, brankas.status())
        val kembali = brankas.pakaiJson { it.copyOf() }
        assertTrue(payload.contentEquals(kembali))
    }

    @Test
    fun kunciTidakDapatDiekspor() {
        brankas.impor(payload)
        val entri = keyStore().getEntry(KunciPembungkusAndroid.ALIAS, null)
        val kunci = (entri as KeyStore.SecretKeyEntry).secretKey
        assertNull("kunci Keystore tidak boleh dapat diekspor", kunci.encoded)
    }

    @Test
    fun imporKeduaDitolakDataPertamaUtuh() {
        assertEquals(BrankasKredensial.HasilImpor.TERSIMPAN, brankas.impor(payload))
        assertEquals(BrankasKredensial.HasilImpor.DITOLAK_SUDAH_ADA, brankas.impor(payloadLain))
        val kembali = brankas.pakaiJson { it.copyOf() }
        assertTrue(payload.contentEquals(kembali))
    }

    @Test
    fun ubahSatuByteStatusRusak() {
        brankas.impor(payload)
        val berkas = brankas.berkasEnvelope
        val isi = berkas.readBytes()
        isi[isi.size - 1] = (isi[isi.size - 1].toInt() xor 0x01).toByte()
        berkas.writeBytes(isi)
        assertEquals(BrankasKredensial.Status.RUSAK_ATAU_TIDAK_TERBACA, brankas.status())
        assertNull(brankas.pakaiJson { it })
    }

    @Test
    fun hapusAliasStatusRusakDanTidakDibuatUlang() {
        brankas.impor(payload)
        hapusAlias()
        assertEquals(BrankasKredensial.Status.RUSAK_ATAU_TIDAK_TERBACA, brankas.status())
        assertTrue(
            "jalur baca tidak boleh membuat alias pengganti",
            !keyStore().containsAlias(KunciPembungkusAndroid.ALIAS),
        )
        assertNull(brankas.pakaiJson { it })
    }
}
