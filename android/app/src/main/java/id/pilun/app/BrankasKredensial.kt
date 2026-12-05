package id.pilun.app

import java.io.File
import javax.crypto.Cipher
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

/**
 * Brankas kredensial akun layanan (Fitur 4, irisan 2).
 * Envelope berversi di direktori aplikasi: [versi][IV 12 byte][ciphertext+tag GCM].
 * Tulis atomik (berkas sementara + rename); impor kedua ditolak;
 * status TERPASANG hanya bila dekripsi terautentikasi berhasil.
 */
class BrankasKredensial(
    private val direktori: File,
    private val pembungkus: KunciPembungkusAndroid = KunciPembungkusAndroid,
) {

    enum class Status { BELUM_DIPASANG, TERPASANG, RUSAK_ATAU_TIDAK_TERBACA }
    enum class HasilImpor { TERSIMPAN, DITOLAK_SUDAH_ADA }

    val berkasEnvelope: File = File(direktori, NAMA_ENVELOPE)

    @Synchronized
    fun status(): Status {
        if (!berkasEnvelope.isFile) return Status.BELUM_DIPASANG
        return if (dekripsi() != null) Status.TERPASANG else Status.RUSAK_ATAU_TIDAK_TERBACA
    }

    @Synchronized
    fun impor(json: ByteArray): HasilImpor {
        if (berkasEnvelope.exists()) return HasilImpor.DITOLAK_SUDAH_ADA
        val kunci = pembungkus.ambilAtauBuatKunci()
        val envelope = enkripsi(kunci, json)
        direktori.mkdirs()
        val sementara = File(direktori, "$NAMA_ENVELOPE.tmp")
        sementara.outputStream().use { out ->
            out.write(envelope)
            out.flush()
            out.fd.sync()
        }
        check(sementara.renameTo(berkasEnvelope)) { "gagal memindahkan envelope ke tempatnya" }
        return HasilImpor.TERSIMPAN
    }

    /** Beri byte JSON hasil dekripsi ke blok sebentar; salinan internal dihapus sesudahnya. */
    @Synchronized
    fun <T> pakaiJson(blok: (ByteArray) -> T): T? {
        val json = dekripsi() ?: return null
        try {
            return blok(json)
        } finally {
            json.fill(0)
        }
    }

    private fun dekripsi(): ByteArray? {
        val kunci = pembungkus.ambilKunciBaca() ?: return null
        val data = try {
            berkasEnvelope.readBytes()
        } catch (e: Exception) {
            return null
        }
        if (data.size <= 1 + PANJANG_IV + 16 || data[0] != VERSI) return null
        val iv = data.copyOfRange(1, 1 + PANJANG_IV)
        return try {
            val cipher = Cipher.getInstance(TRANSFORMASI)
            cipher.init(Cipher.DECRYPT_MODE, kunci, GCMParameterSpec(128, iv))
            cipher.doFinal(data, 1 + PANJANG_IV, data.size - 1 - PANJANG_IV)
        } catch (e: Exception) {
            null
        }
    }

    private fun enkripsi(kunci: SecretKey, json: ByteArray): ByteArray {
        // IV dibuat oleh Keystore sendiri: kunci AndroidKeyStore menolak
        // IV dari pemanggil saat enkripsi ("Caller-provided IV not permitted",
        // terbukti Run #26). IV hasil dibaca dari cipher dan disimpan di envelope.
        val cipher = Cipher.getInstance(TRANSFORMASI)
        cipher.init(Cipher.ENCRYPT_MODE, kunci)
        val iv = cipher.iv
        require(iv.size == PANJANG_IV) { "panjang IV Keystore tidak sesuai rancangan envelope" }
        return byteArrayOf(VERSI) + iv + cipher.doFinal(json)
    }

    private companion object {
        const val NAMA_ENVELOPE = "kredensial.v1.bin"
        const val VERSI: Byte = 1
        const val PANJANG_IV = 12
        const val TRANSFORMASI = "AES/GCM/NoPadding"
    }
}
