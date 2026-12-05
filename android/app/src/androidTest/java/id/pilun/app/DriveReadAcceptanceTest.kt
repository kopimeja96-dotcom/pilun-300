package id.pilun.app

import androidx.test.ext.junit.runners.AndroidJUnit4
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class DriveReadAcceptanceTest {
    private fun reader(): PilunDriveReader = DriveFixture().let {
        it.impor()
        it.reader()
    }

    @Test fun pohonDanHalaman() {
        val r = reader()
        assertEquals(setOf("perkara", "template", "config.json", "data lama", "pintasan"),
            r.daftar("").map { it.nama }.toSet())
        assertEquals(listOf("CI-001", "CI-002"), r.daftar("perkara").map { it.nama }.sorted())
        assertTrue(r.daftar("perkara/CI-001").isEmpty())
        assertArrayEquals(byteArrayOf(0, -128, -1, 67, 73), r.bacaBytes("data lama/Arsip 'A.bin"))
        assertEquals(0, r.bacaBytes("data lama/kosong.bin").size)
        assertEquals(DriveEntryKind.SHORTCUT, r.daftar("").single { it.nama == "pintasan" }.jenis)
        expectDrive(DriveErrorCode.TIPE_TIDAK_DIDUKUNG) { r.bacaBytes("pintasan") }
        expectDrive(DriveErrorCode.TIDAK_DITEMUKAN) { r.bacaBytes("dibuang.bin") }
        expectDrive(DriveErrorCode.JALUR_TIDAK_SAH) { r.bacaBytes("../config.json") }
    }

    @Test fun ambigu() {
        val r = reader()
        expectDrive(DriveErrorCode.NAMA_AMBIGU) { r.bacaBytes("config.json") }
    }

    @Test fun halamanGagalTotal() {
        val f = DriveFixture()
        f.impor()
        f.pasang()
        val result = PilunDriveBridge.daftar("")
        assertEquals("LAYANAN_SEMENTARA", result.kodeGalat)
        assertNull(result.entri)
        assertNull(result.isi)
    }

    @Test fun izin403() {
        val r = reader()
        expectDrive(DriveErrorCode.AKSES_DITOLAK) { r.bacaBytes("template/contoh.docx") }
    }

    @Test fun media404() {
        val r = reader()
        expectDrive(DriveErrorCode.TIDAK_DITEMUKAN) { r.bacaBytes("template/contoh.docx") }
    }

    @Test fun laju403Pulih() {
        assertTrue(reader().bacaBytes("template/contoh.docx").isNotEmpty())
    }

    @Test fun laju429Pulih() {
        assertTrue(reader().bacaBytes("template/contoh.docx").isNotEmpty())
    }

    @Test fun putusDiTengah() {
        val r = reader()
        expectDrive(DriveErrorCode.JARINGAN_TIDAK_TERSEDIA) { r.bacaBytes("template/contoh.docx") }
    }

    @Test fun batasStreaming() {
        val r = reader()
        expectDrive(DriveErrorCode.MELEBIHI_BATAS) { r.bacaBytes("template/contoh.docx") }
    }
}
