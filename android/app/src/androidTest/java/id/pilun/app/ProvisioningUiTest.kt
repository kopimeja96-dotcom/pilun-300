package id.pilun.app

import android.app.Activity
import android.content.Intent
import android.content.IntentFilter
import android.net.ConnectivityManager
import android.net.NetworkCapabilities
import android.os.ParcelFileDescriptor
import android.provider.OpenableColumns
import androidx.test.core.app.ActivityScenario
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import org.junit.After
import org.junit.Assert.*
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith
import java.io.File
import java.security.KeyStore
import java.security.MessageDigest

@RunWith(AndroidJUnit4::class)
class ProvisioningUiTest {
    private val ins get() = InstrumentationRegistry.getInstrumentation()
    private lateinit var direktori: File
    private var skenario: ActivityScenario<MainActivity>? = null
    private val kode = ProvisioningKunciUi.KODE_MINTA_BERKAS

    @Before fun siapkan() {
        direktori = File(ins.targetContext.noBackupFilesDir, "kredensial")
        check(direktori.deleteRecursively())
        val ks = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        if (ks.containsAlias(KunciPembungkusAndroid.ALIAS)) {
            ks.deleteEntry(KunciPembungkusAndroid.ALIAS)
        }
    }

    @After fun bersihkan() {
        try {
            skenario?.close()
            tungguAntreanImporProvisioning()
        } finally {
            direktori.deleteRecursively()
        }
    }

    private fun buka(): ActivityScenario<MainActivity> =
        ActivityScenario.launch(MainActivity::class.java).also {
            skenario = it
            it.tungguPanelProvisioningTerbuka()
        }

    private fun hasilSah() = Intent().setData(ProviderBerkasUji.URI_SAH)

    private fun mulaiPicker(s: ActivityScenario<MainActivity>) {
        val filter = IntentFilter(Intent.ACTION_OPEN_DOCUMENT).apply {
            addCategory(Intent.CATEGORY_OPENABLE)
            addDataType("application/json")
        }
        val monitor = ins.addMonitor(filter, null, true)
        try {
            s.onActivity { it.provisioningUi!!.mulaiPilih() }
            assertEquals("startActivityForResult tidak mencapai picker", 1, monitor.hits)
        } finally {
            ins.removeMonitor(monitor)
        }
    }

    private fun isiBrankas(): Map<String, List<Byte>> =
        direktori.walkTopDown().filter { it.isFile }.associate {
            it.relativeTo(direktori).path to
                MessageDigest.getInstance("SHA-256").digest(it.readBytes()).toList()
        }

    private fun pastikanTidakBerubah(sebelum: Map<String, List<Byte>>) {
        tungguAntreanImporProvisioning()
        assertEquals("Isi berkas brankas berubah", sebelum, isiBrankas())
        assertEquals(BrankasKredensial.Status.BELUM_DIPASANG,
            BrankasKredensial(direktori).status())
    }

    private fun shell(perintah: String): String {
        val fd = ins.uiAutomation.executeShellCommand(perintah)
        return ParcelFileDescriptor.AutoCloseInputStream(fd).bufferedReader().use {
            it.readText().trim()
        }
    }

    private fun tervalidasi(): Boolean {
        val cm = ins.targetContext.getSystemService(ConnectivityManager::class.java)
        val caps = cm.getNetworkCapabilities(cm.activeNetwork) ?: return false
        return caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET) &&
            caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED) &&
            !caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_CAPTIVE_PORTAL)
    }

    private fun radioAwal(kunci: String): String =
        when (val nilai = shell("settings get global $kunci")) {
            "0" -> "disable"
            "1" -> "enable"
            else -> throw AssertionError(
                "Tidak akan mengubah radio: $kunci='$nilai', keadaan awal tidak pasti"
            )
        }

    @Test fun intentPemilihMemakaiOpenDocumentJson() {
        buka().onActivity {
            val intent = it.provisioningUi!!.buatIntentPilih()
            assertEquals(Intent.ACTION_OPEN_DOCUMENT, intent.action)
            assertEquals("application/json", intent.type)
            assertTrue(intent.hasCategory(Intent.CATEGORY_OPENABLE))
        }
    }

    @Test fun imporLewatProviderMenandaiTerpasang() {
        val s = buka()
        val resolver = ins.targetContext.contentResolver
        val ukuran = resolver.query(
            ProviderBerkasUji.URI_SAH, arrayOf(OpenableColumns.SIZE), null, null, null,
        )?.use { if (it.moveToFirst() && !it.isNull(0)) it.getLong(0) else -1L }
        if (ukuran == null || ukuran <= 0) {
            val galat = runCatching {
                resolver.openInputStream(ProviderBerkasUji.URI_GALAT)
                    ?.bufferedReader()?.use { it.readText() }
            }.getOrElse { it.javaClass.simpleName }
            fail("query ukuran provider gagal: $ukuran; galat provider: $galat")
        }
        val bytes = checkNotNull(resolver.openInputStream(ProviderBerkasUji.URI_SAH))
            .use { it.readBytes() }
        try {
            assertEquals("ukuran isi != SIZE provider", ukuran!!, bytes.size.toLong())
            when (val h = ValidasiAkunLayanan.validasi(bytes)) {
                is ValidasiAkunLayanan.Hasil.Sah -> Unit
                is ValidasiAkunLayanan.Hasil.Tolak -> fail("fixture sah ditolak: ${h.alasan}")
            }
        } finally {
            bytes.fill(0)
        }
        s.onActivity { it.provisioningUi!!.prosesUri(ProviderBerkasUji.URI_SAH) }
        s.tungguStatusProvisioning(ProvisioningKunciUi.TEKS_TERPASANG)
        assertEquals(BrankasKredensial.Status.TERPASANG,
            BrankasKredensial(direktori).status())
    }

    @Test fun hasilSahTanpaPickerAktifDiabaikan() {
        val s = buka()
        val sebelum = isiBrankas()
        s.onActivity {
            assertTrue(it.provisioningUi!!.tanganiHasil(kode, Activity.RESULT_OK, hasilSah()))
        }
        pastikanTidakBerubah(sebelum)
        s.tungguStatusProvisioning(ProvisioningKunciUi.TEKS_BELUM)
    }

    @Test fun batalPickerAktifMengonsumsiSlotTanpaImpor() {
        val s = buka()
        val sebelum = isiBrankas()
        mulaiPicker(s)
        s.onActivity {
            assertTrue(it.provisioningUi!!.tanganiHasil(kode, Activity.RESULT_CANCELED, null))
        }
        pastikanTidakBerubah(sebelum)
        s.tungguStatusProvisioning(ProvisioningKunciUi.TEKS_BELUM)
        // Hit kedua hanya mungkin jika pembatalan pertama membebaskan slot.
        mulaiPicker(s)
        s.onActivity {
            assertTrue(it.provisioningUi!!.tanganiHasil(kode, Activity.RESULT_CANCELED, null))
        }
    }

    @Test fun berkasTidakSahDitolakDenganPesanGenerik() {
        val s = buka()
        s.onActivity { it.provisioningUi!!.prosesUri(ProviderBerkasUji.URI_RUSAK) }
        s.tungguStatusProvisioning(ProvisioningKunciUi.TEKS_TIDAK_SAH)
        assertEquals(BrankasKredensial.Status.BELUM_DIPASANG,
            BrankasKredensial(direktori).status())
    }

    @Test fun hasilPickerSesiLamaSesudahPulihTidakMengubahBrankas() {
        check(shell("getprop ro.kernel.qemu") == "1" ||
            shell("getprop ro.boot.qemu") == "1") { "Tes radio hanya untuk emulator uji" }
        val wifi = radioAwal("wifi_on")
        val data = radioAwal("mobile_data")
        val s = buka()
        lateinit var asal: MainActivity
        var token: Long? = null
        s.onActivity {
            asal = it
            token = checkNotNull(it.tokenGerbangUji())
        }
        val sebelum = isiBrankas()
        mulaiPicker(s)
        fun pulihkan() {
            shell("svc data $data")
            shell("svc wifi $wifi")
        }
        try {
            shell("svc wifi disable")
            shell("svc data disable")
            tungguKondisiProvisioning("default OS kehilangan validasi", 30_000) {
                !tervalidasi()
            }
            tungguKondisiProvisioning("sesi asal ditutup dan panel disembunyikan", 15_000) {
                var tutup = false
                s.onActivity {
                    assertSame(asal, it)
                    tutup = it.tokenGerbangUji() == null &&
                        !it.provisioningUi!!.teksStatus.terlihatDiJendelaUji()
                }
                tutup
            }
            pulihkan()
            tungguKondisiProvisioning("default OS pulih", 60_000) { tervalidasi() }
            s.tungguPanelProvisioningTerbuka()
            s.onActivity {
                assertSame(asal, it)
                assertNotEquals(token, checkNotNull(it.tokenGerbangUji()))
                // onActivityResult adalah protected. Panggil override produksi:
                // reconcile terlebih dahulu, lalu tanganiHasil, keduanya di main.
                val m = MainActivity::class.java.getDeclaredMethod(
                    "onActivityResult", Integer.TYPE, Integer.TYPE, Intent::class.java,
                )
                m.isAccessible = true
                m.invoke(it, kode, Activity.RESULT_OK, hasilSah())
                // mulaiImpor memasang sedangImpor secara sinkron. Callback
                // penyelesaiannya tidak bisa menyela callback main ini.
                assertEquals(ProvisioningKunciUi.TEKS_BELUM,
                    it.provisioningUi!!.teksStatus.text.toString())
            }
            pastikanTidakBerubah(sebelum)
            s.tungguStatusProvisioning(ProvisioningKunciUi.TEKS_BELUM)
        } finally {
            pulihkan()
        }
    }
}
