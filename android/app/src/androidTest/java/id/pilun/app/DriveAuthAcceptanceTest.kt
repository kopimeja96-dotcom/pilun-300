package id.pilun.app

import androidx.test.ext.junit.runners.AndroidJUnit4
import java.util.concurrent.Callable
import java.util.concurrent.CountDownLatch
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicLong
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class DriveAuthAcceptanceTest {
    @Test fun refreshBersama() {
        val f = DriveFixture()
        f.impor()
        val jam = AtomicLong(1000)
        val provider = DriveTokenProvider(ServiceAccountJwt(f.brankas), f.tokenHttp(), jam::get)
        val first = provider.ambil()
        assertSame(first, provider.ambil())
        // TTL fixture 300 detik; margin produksi 60 detik.
        jam.addAndGet(241_000)
        val pool = Executors.newFixedThreadPool(4)
        try {
            val start = CountDownLatch(1)
            val jobs = (1..4).map {
                pool.submit(Callable {
                    start.await()
                    provider.ambil()
                })
            }
            start.countDown()
            val leases = jobs.map { it.get(15, TimeUnit.SECONDS) }
            assertNotSame(first, leases.first())
            leases.forEach { assertSame(leases.first(), it) }
            provider.tolak401(first)
            assertSame(leases.first(), provider.ambil())
        } finally {
            pool.shutdownNow()
        }
    }

    @Test fun satu401Pulih() {
        val f = DriveFixture()
        f.impor()
        assertTrue(f.reader().bacaBytes("template/contoh.docx").isNotEmpty())
    }

    @Test fun dua401Berhenti() {
        val f = DriveFixture()
        f.impor()
        expectDrive(DriveErrorCode.AUTENTIKASI_GAGAL) {
            f.reader().bacaBytes("template/contoh.docx")
        }
    }

    @Test fun gantiKunciMembuangToken() {
        val f = DriveFixture()
        f.impor()
        f.pasang()
        assertTrue(PilunDriveBridge.daftar("").berhasil)
        // Kunci RSA kedua valid secara lokal tetapi bukan milik verifier server.
        // Hapus state fixture di dalam gerbang yang sama dengan perubahan.
        // Ini BUKAN API hapus/ganti baru untuk UI produksi.
        PilunDriveBridge.ubahKredensial {
            val dir = java.io.File(f.ctx.noBackupFilesDir, "kredensial")
            check(dir.listFiles()?.all { it.deleteRecursively() } == true)
            check(f.brankas.status() == BrankasKredensial.Status.BELUM_DIPASANG)
            f.impor("other.json")
        }
        val result = PilunDriveBridge.daftar("")
        assertFalse(result.berhasil)
        assertEquals("AUTENTIKASI_GAGAL", result.kodeGalat)
    }

    @Test fun belumTanpaRequest() {
        val f = DriveFixture()
        f.pasang()
        assertEquals("KUNCI_BELUM_DIPASANG", PilunDriveBridge.daftar("").kodeGalat)
    }

    @Test fun rusakTanpaRequest() {
        val f = DriveFixture()
        f.impor()
        f.rusakkanCiphertext()
        f.pasang()
        assertEquals("KUNCI_RUSAK", PilunDriveBridge.daftar("").kodeGalat)
    }
}
