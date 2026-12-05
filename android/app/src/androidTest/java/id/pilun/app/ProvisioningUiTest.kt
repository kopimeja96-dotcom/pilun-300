package id.pilun.app

import android.app.Activity
import android.content.Intent
import android.provider.OpenableColumns
import androidx.test.core.app.ActivityScenario
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Assert.fail
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith
import java.io.File
import java.security.KeyStore

/**
 * Irisan 3 Fitur 4: alur provisioning lewat UI — pemilih berkas digantikan
 * provider fixture; hasil pemilih disimulasikan lewat tanganiHasil/prosesUri.
 */
@RunWith(AndroidJUnit4::class)
class ProvisioningUiTest {

    private lateinit var direktoriKredensial: File
    private var skenario: ActivityScenario<MainActivity>? = null

    @Before
    fun siapkan() {
        val konteks = InstrumentationRegistry.getInstrumentation().targetContext
        direktoriKredensial = File(konteks.noBackupFilesDir, "kredensial")
        direktoriKredensial.deleteRecursively()
        val ks = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        if (ks.containsAlias(KunciPembungkusAndroid.ALIAS)) {
            ks.deleteEntry(KunciPembungkusAndroid.ALIAS)
        }
    }

    @After
    fun bersihkan() {
        skenario?.close()
        direktoriKredensial.deleteRecursively()
    }

    private fun luncurkan(): MainActivity {
        var aktivitas: MainActivity? = null
        skenario = ActivityScenario.launch(MainActivity::class.java).also { s ->
            s.onActivity { aktivitas = it }
        }
        return aktivitas!!
    }

    @Test
    fun intentPemilihMemakaiOpenDocumentJson() {
        val aktivitas = luncurkan()
        val ui = aktivitas.provisioningUi
        assertNotNull(ui)
        val intent = ui!!.buatIntentPilih()
        assertEquals(Intent.ACTION_OPEN_DOCUMENT, intent.action)
        assertEquals("application/json", intent.type)
        assertTrue(intent.categories.contains(Intent.CATEGORY_OPENABLE))
    }

    @Test
    fun imporLewatProviderMenandaiTerpasang() {
        val aktivitas = luncurkan()
        val ui = aktivitas.provisioningUi!!
        // Diagnosis bertahap jalur impor: pisahkan tahap query ukuran,
        // baca aliran, dan validasi, agar kegagalan menunjuk tahapnya.
        val resolver = aktivitas.contentResolver
        val ukuran = resolver.query(
            ProviderBerkasUji.URI_SAH, arrayOf(OpenableColumns.SIZE), null, null, null,
        )?.use { kursor ->
            if (kursor.moveToFirst() && !kursor.isNull(0)) kursor.getLong(0) else -1L
        }
        if (ukuran == null || ukuran <= 0) {
            val galat = try {
                resolver.openInputStream(ProviderBerkasUji.URI_GALAT)
                    ?.use { masukan -> masukan.readBytes().toString(Charsets.UTF_8) }
            } catch (e: Exception) {
                "galat tidak terbaca: $e"
            }
            fail("query ukuran provider gagal: $ukuran; galat provider: $galat")
        }
        val terbaca = resolver.openInputStream(ProviderBerkasUji.URI_SAH)
            ?.use { masukan -> masukan.readBytes() }
        assertNotNull("openInputStream provider mengembalikan null", terbaca)
        assertEquals("ukuran isi != SIZE provider", ukuran!!.toInt(), terbaca!!.size)
        when (val hasil = ValidasiAkunLayanan.validasi(terbaca)) {
            is ValidasiAkunLayanan.Hasil.Sah -> Unit
            is ValidasiAkunLayanan.Hasil.Tolak ->
                fail("validasi menolak fixture sah: ${hasil.alasan}")
        }
        // runOnMainSync: blokir sampai benar-benar jalan di utas utama
        // (runOnUiThread hanya memposting — asersi bisa mendahului proses).
        InstrumentationRegistry.getInstrumentation().runOnMainSync {
            ui.prosesUri(ProviderBerkasUji.URI_SAH)
        }
        // Impor kini asinkron (patch A3 Fitur 5): tunggu status akhir dari
        // utas instrumentasi, bukan mengasumsikan selesai saat panggilan kembali.
        skenario!!.tungguStatusProvisioning(ProvisioningKunciUi.TEKS_TERPASANG)
        assertEquals(ProvisioningKunciUi.TEKS_TERPASANG, ui.teksStatus.text.toString())
        assertEquals(
            BrankasKredensial.Status.TERPASANG,
            BrankasKredensial(direktoriKredensial).status(),
        )
    }

    @Test
    fun batalTidakMengubahStatus() {
        val aktivitas = luncurkan()
        val ui = aktivitas.provisioningUi!!
        val ditangani = ui.tanganiHasil(
            ProvisioningKunciUi.KODE_MINTA_BERKAS, Activity.RESULT_CANCELED, null,
        )
        assertTrue(ditangani)
        assertEquals(ProvisioningKunciUi.TEKS_BELUM, ui.teksStatus.text.toString())
        assertEquals(
            BrankasKredensial.Status.BELUM_DIPASANG,
            BrankasKredensial(direktoriKredensial).status(),
        )
    }

    @Test
    fun berkasTidakSahDitolakDenganPesanGenerik() {
        val aktivitas = luncurkan()
        val ui = aktivitas.provisioningUi!!
        InstrumentationRegistry.getInstrumentation().runOnMainSync {
            ui.prosesUri(ProviderBerkasUji.URI_RUSAK)
        }
        skenario!!.tungguStatusProvisioning(ProvisioningKunciUi.TEKS_TIDAK_SAH)
        assertEquals(ProvisioningKunciUi.TEKS_TIDAK_SAH, ui.teksStatus.text.toString())
        assertEquals(
            BrankasKredensial.Status.BELUM_DIPASANG,
            BrankasKredensial(direktoriKredensial).status(),
        )
    }
}
