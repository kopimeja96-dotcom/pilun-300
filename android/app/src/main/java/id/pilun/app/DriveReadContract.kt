package id.pilun.app

enum class DriveEntryKind {
    FOLDER, BERKAS, SHORTCUT, GOOGLE_NATIVE
}

class DriveEntry(
    val nama: String,
    val jenis: DriveEntryKind,
    val mime: String,
    val ukuran: Long?
)

object DriveReadLimits {
    // Batas awal untuk HP; perhitungkan salinan tambahan saat masuk Python.
    const val MAX_FILE_BYTES = 16 * 1024 * 1024
    const val MAX_LIST_PAGE_BYTES = 2 * 1024 * 1024
    const val MAX_LIST_ENTRIES = 10_000
    const val MAX_PATH_SEGMENTS = 64
    const val MAX_TOKEN_RESPONSE_BYTES = 16 * 1024
    const val CONNECT_TIMEOUT_MS = 8_000
    const val READ_TIMEOUT_MS = 12_000
}

enum class DriveErrorCode(val dapatDicobaUlang: Boolean = false) {
    KUNCI_BELUM_DIPASANG,
    KUNCI_RUSAK,
    AUTENTIKASI_GAGAL,
    AKSES_DITOLAK,
    JARINGAN_TIDAK_TERSEDIA(true),
    LAYANAN_SEMENTARA(true),
    TLS_TIDAK_SAH,
    ROOT_TIDAK_TERSEDIA,
    TIDAK_DITEMUKAN,
    JALUR_TIDAK_SAH,
    NAMA_AMBIGU,
    TIPE_TIDAK_DIDUKUNG,
    MELEBIHI_BATAS,
    FORMAT_TIDAK_SAH,
    RESPONS_TIDAK_SAH
}

// Jangan sertakan cause mentah: pesan parser/HTTP bisa memuat data sensitif.
internal class DriveFailure(val kode: DriveErrorCode) :
    Exception(kode.name)

internal fun driveFail(kode: DriveErrorCode): Nothing = throw DriveFailure(kode)

class DriveBridgeResult private constructor(
    val entri: List<DriveEntry>?,
    val isi: ByteArray?,
    val kodeGalat: String?,
    val dapatDicobaUlang: Boolean
) {
    val berhasil: Boolean get() = kodeGalat == null

    companion object {
        internal fun daftar(entri: List<DriveEntry>) =
            DriveBridgeResult(entri.toList(), null, null, false)

        // Kepemilikan array berpindah ke hasil; pemanggil tidak mengubahnya lagi.
        internal fun berkas(isi: ByteArray) =
            DriveBridgeResult(null, isi, null, false)

        internal fun gagal(kode: DriveErrorCode) =
            DriveBridgeResult(null, null, kode.name, kode.dapatDicobaUlang)
    }
}
