package id.pilun.app

import android.app.Activity
import android.content.Intent
import androidx.test.core.app.ActivityScenario
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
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
        // runOnMainSync: blokir sampai benar-benar jalan di utas utama
        // (runOnUiThread hanya memposting — asersi bisa mendahului proses).
        InstrumentationRegistry.getInstrumentation().runOnMainSync {
            ui.prosesUri(ProviderBerkasUji.URI_SAH)
        }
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
        assertEquals(ProvisioningKunciUi.TEKS_TIDAK_SAH, ui.teksStatus.text.toString())
        assertEquals(
            BrankasKredensial.Status.BELUM_DIPASANG,
            BrankasKredensial(direktoriKredensial).status(),
        )
    }
}
