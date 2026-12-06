package id.pilun.app

import java.util.Collections

/** Kode keluaran auth_hp dan GalatAuth; bukan pesan exception mentah. */
enum class AuthCode {
    OK,
    INPUT_TIDAK_SAH,
    KREDENSIAL_DITOLAK,
    LANGGANAN_DITOLAK,
    SESI_DIBATALKAN,
    PERSONEL_TIDAK_SAH,
    LAYANAN_SEMENTARA,
    JARINGAN_TIDAK_TERSEDIA,
    AKSES_DITOLAK,
    TIDAK_DITEMUKAN,
    KUNCI_RUSAK,
    KUNCI_BELUM_DIPASANG,
    NAMA_AMBIGU,
    FORMAT_TIDAK_SAH,
    TIPE_TIDAK_DIDUKUNG,
    DRIVE_GAGAL;

    companion object {
        /** Kode asing ditolak, tidak pernah dianggap OK atau PIN salah. */
        fun fromPython(value: String): AuthCode =
            values().firstOrNull { it.name == value }
            ?: throw IllegalArgumentException("Kode autentikasi tidak dikenal")
    }
}

/**
 * Identitas keluaran Python, bukan dokumen personel.
 * ID dan email dipertahankan persis seperti hasil Python.
 * Peran disalin agar perubahan koleksi asal tidak mengubah sesi.
 */
class AuthIdentity(
    val id: String,
    val unit: String,
    peran: List<String>,
    val email: String,
    val ok: Boolean = true,
    val ket: String = ""
) {
    val peran: List<String> =
        Collections.unmodifiableList(ArrayList(peran))

    init {
        require(id.isNotBlank()) { "Identitas tidak sah" }
        require(ok) { "Identitas tidak sah" }
    }

    override fun toString(): String = "AuthIdentity(redacted)"
}

/**
 * Hash tersimpan untuk revalidasi, bukan PIN dan bukan teks untuk UI.
 * Tidak memiliki componentN/copy atau representasi string berisi hash.
 * Pembukaan nilainya dibatasi ke modul untuk adapter revalidasi.
 */
class AuthPinMarker internal constructor(private val value: String) {
    init {
        require(value.isNotEmpty()) { "Penanda revalidasi kosong" }
    }

    internal fun forRevalidation(): String = value

    override fun toString(): String = "AuthPinMarker(redacted)"
}

/**
 * Hasil terstruktur auth_hp setelah adapter memvalidasi bentuk Python.
 *
 * validasi_pin kosong pada hasil tanpa autentikasi dipetakan ke null.
 *
 * Hasil autentikasi sah wajib memiliki identitas dan penanda revalidasi.
 *
 * Galat transport langganan boleh tetap memiliki autentikasi=true.
 */
class AuthResult(
    val kode: AuthCode,
    val autentikasi: Boolean = false,
    val akses: Boolean = false,
    val identitas: AuthIdentity? = null,
    internal val validasiPin: AuthPinMarker? = null,
    val sampai: String = "",
    val ket: String = "",
    val dapatDicobaUlang: Boolean = false
) {
    init {
        require(autentikasi == (identitas != null)) {
            "Identitas tidak konsisten dengan autentikasi"
        }
        require(autentikasi == (validasiPin != null)) {
            "Penanda tidak konsisten dengan autentikasi"
        }
        require(!akses || autentikasi) {
            "Akses memerlukan autentikasi"
        }
        require(akses == (kode == AuthCode.OK)) {
            "Kode tidak konsisten dengan akses"
        }
        if (kode == AuthCode.LANGGANAN_DITOLAK) {
            require(autentikasi) { "Langganan memerlukan autentikasi" }
        }
        if (kode == AuthCode.KREDENSIAL_DITOLAK ||
            kode == AuthCode.INPUT_TIDAK_SAH ||
            kode == AuthCode.SESI_DIBATALKAN ||
            kode == AuthCode.PERSONEL_TIDAK_SAH
        ) {
            require(!autentikasi) { "Kode tidak konsisten dengan autentikasi" }
        }
        require(
            !dapatDicobaUlang ||
            kode == AuthCode.LAYANAN_SEMENTARA ||
            kode == AuthCode.JARINGAN_TIDAK_TERSEDIA
        ) { "Kode tidak mendukung percobaan ulang" }
    }

    val kegagalanKredensial: Boolean
        get() = kode == AuthCode.KREDENSIAL_DITOLAK

    val dapatDicobaLagi: Boolean
        get() = kode in GALAT_DAPAT_DICOBA_ULANG

    companion object {
        /** Galat transport; auth_hp mengangkatnya sebagai GalatAuth. */
        private val GALAT_DAPAT_DICOBA_ULANG = setOf(
            AuthCode.LAYANAN_SEMENTARA,
            AuthCode.JARINGAN_TIDAK_TERSEDIA
        )
        
        /** Kode galat transport yang dapat dicoba ulang dari Python. */
        fun dapatDicobaUlang(kode: AuthCode): Boolean =
            kode in GALAT_DAPAT_DICOBA_ULANG
    }
}
