package id.pilun.app

import android.provider.OpenableColumns
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Assert.fail
import org.junit.Test
import org.junit.runner.RunWith
import java.io.File
import java.security.MessageDigest

/**
 * Irisan 4 Fitur 4: bukti restart dua proses.
 * Tahap 1 mengimpor fixture lewat jalur yang sama dengan UI (provider ->
 * validasi -> brankas) ke direktori khusus di noBackupFilesDir, lalu
 * menulis SHA-256 hasil dekripsi ke filesDir. Skrip perangkat kemudian
 * force-stop aplikasi; Tahap 2 (proses baru) membaca kembali dan menulis
 * SHA-256 kedua. Skrip membandingkan keduanya.
 */
private object RestartBersama {
    const val NAMA_DIR = "kredensial-restart"
    const val NAMA_DIGEST_1 = "digest-restart-1.txt"
    const val NAMA_DIGEST_2 = "digest-restart-2.txt"

    fun direktori(): File {
        val konteks = InstrumentationRegistry.getInstrumentation().targetContext
        return File(konteks.noBackupFilesDir, NAMA_DIR)
    }

    fun berkasDigest(nama: String): File {
        val konteks = InstrumentationRegistry.getInstrumentation().targetContext
        return File(konteks.filesDir, nama)
    }

    fun sha256Hex(bytes: ByteArray): String =
        MessageDigest.getInstance("SHA-256").digest(bytes)
            .joinToString("") { "%02x".format(it) }
}

@RunWith(AndroidJUnit4::class)
class ProvisioningRestartTahap1Test {

    @Test
    fun imporFixtureDanTulisDigest() {
        val konteks = InstrumentationRegistry.getInstrumentation().targetContext
        val direktori = RestartBersama.direktori()
        direktori.deleteRecursively()
        RestartBersama.berkasDigest(RestartBersama.NAMA_DIGEST_1).delete()
        RestartBersama.berkasDigest(RestartBersama.NAMA_DIGEST_2).delete()

        // Envelope wajib tinggal di noBackupFilesDir (tidak ikut cadangan).
        assertTrue(
            direktori.absolutePath.startsWith(
                File(konteks.noBackupFilesDir.absolutePath).absolutePath,
            ),
        )

        val resolver = konteks.contentResolver
        val dilaporkan = resolver.query(
            ProviderBerkasUji.URI_SAH, arrayOf(OpenableColumns.SIZE), null, null, null,
        )?.use { kursor ->
            if (kursor.moveToFirst() && !kursor.isNull(0)) kursor.getLong(0) else -1L
        }
        assertTrue("ukuran provider tidak tersedia: $dilaporkan", dilaporkan != null && dilaporkan > 0)
        val terbaca = resolver.openInputStream(ProviderBerkasUji.URI_SAH)
            ?.use { masukan -> masukan.readBytes() }
        assertNotNull("isi fixture tidak terbaca", terbaca)
        val sah = when (val hasil = ValidasiAkunLayanan.validasi(terbaca!!)) {
            is ValidasiAkunLayanan.Hasil.Sah -> hasil
            is ValidasiAkunLayanan.Hasil.Tolak ->
                fail("validasi menolak fixture sah: ${hasil.alasan}")
        }

        val brankas = BrankasKredensial(direktori)
        assertEquals(
            BrankasKredensial.HasilImpor.TERSIMPAN,
            brankas.impor((sah as ValidasiAkunLayanan.Hasil.Sah).jsonAsli),
        )
        assertEquals(BrankasKredensial.Status.TERPASANG, brankas.status())
        val digest = brankas.pakaiJson { RestartBersama.sha256Hex(it) }
        assertNotNull(digest)
        RestartBersama.berkasDigest(RestartBersama.NAMA_DIGEST_1)
            .writeText(digest!! + "\n")
    }
}

@RunWith(AndroidJUnit4::class)
class ProvisioningRestartTahap2Test {

    @Test
    fun bacaKembaliSesudahForceStopDanTulisDigest() {
        val brankas = BrankasKredensial(RestartBersama.direktori())
        assertEquals(BrankasKredensial.Status.TERPASANG, brankas.status())
        val digest = brankas.pakaiJson { RestartBersama.sha256Hex(it) }
        assertNotNull(digest)
        RestartBersama.berkasDigest(RestartBersama.NAMA_DIGEST_2)
            .writeText(digest!! + "\n")
    }
}
