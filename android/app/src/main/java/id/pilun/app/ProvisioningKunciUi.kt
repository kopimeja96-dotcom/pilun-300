package id.pilun.app

import android.app.Activity
import android.content.Intent
import android.net.Uri
import android.provider.OpenableColumns
import android.view.View
import android.widget.Button
import android.widget.LinearLayout
import android.widget.TextView
import java.io.ByteArrayOutputStream

/**
 * UI provisioning kunci akun layanan (Fitur 4, irisan 3).
 * Pemilih berkas sistem (ACTION_OPEN_DOCUMENT, baca saja, tanpa izin
 * penyimpanan luas); isi dibaca terbatas, divalidasi, lalu disimpan brankas.
 * Pesan kegagalan selalu generik — alasan rinci tidak ditampilkan.
 */
class ProvisioningKunciUi(
    private val activity: Activity,
    private val brankas: BrankasKredensial,
) {

    companion object {
        const val KODE_MINTA_BERKAS = 4711
        const val TEKS_BELUM = "Kunci belum terpasang"
        const val TEKS_TERPASANG = "Kunci terpasang"
        const val TEKS_RUSAK = "Kunci tidak terbaca — hubungi developer"
        const val TEKS_TIDAK_SAH = "Berkas kunci tidak sah."
    }

    val teksStatus: TextView = TextView(activity)

    private val tombolPasang: Button = Button(activity).apply {
        text = "Pasang kunci akun layanan"
        setOnClickListener { mulaiPilih() }
    }

    fun buatTampilan(): View {
        segarkanStatus()
        return LinearLayout(activity).apply {
            orientation = LinearLayout.VERTICAL
            addView(teksStatus)
            addView(tombolPasang)
        }
    }

    fun segarkanStatus() {
        val status = brankas.status()
        teksStatus.text = when (status) {
            BrankasKredensial.Status.BELUM_DIPASANG -> TEKS_BELUM
            BrankasKredensial.Status.TERPASANG -> TEKS_TERPASANG
            BrankasKredensial.Status.RUSAK_ATAU_TIDAK_TERBACA -> TEKS_RUSAK
        }
        tombolPasang.isEnabled = status == BrankasKredensial.Status.BELUM_DIPASANG
    }

    fun buatIntentPilih(): Intent = Intent(Intent.ACTION_OPEN_DOCUMENT).apply {
        addCategory(Intent.CATEGORY_OPENABLE)
        type = "application/json"
    }

    fun mulaiPilih() {
        activity.startActivityForResult(buatIntentPilih(), KODE_MINTA_BERKAS)
    }

    /** Tangani hasil pemilih; true bila kode minta milik provisioning. */
    fun tanganiHasil(kodeMinta: Int, kodeHasil: Int, data: Intent?): Boolean {
        if (kodeMinta != KODE_MINTA_BERKAS) return false
        val uri = if (kodeHasil == Activity.RESULT_OK) data?.data else null
        if (uri == null) {
            // Batal atau tanpa data: status tidak berubah.
            segarkanStatus()
            return true
        }
        prosesUri(uri)
        return true
    }

    fun prosesUri(uri: Uri) {
        val bytes = bacaTerbatas(uri)
        if (bytes == null) {
            teksStatus.text = TEKS_TIDAK_SAH
            return
        }
        when (val hasil = ValidasiAkunLayanan.validasi(bytes)) {
            is ValidasiAkunLayanan.Hasil.Sah -> {
                brankas.impor(hasil.jsonAsli)
                segarkanStatus()
            }
            is ValidasiAkunLayanan.Hasil.Tolak -> teksStatus.text = TEKS_TIDAK_SAH
        }
    }

    /**
     * Baca isi URI lewat ContentResolver. Provider wajib melaporkan ukuran
     * (OpenableColumns.SIZE); aliran dibaca maksimal batas validator + 1 byte
     * agar kelebihan ukuran tetap ditolak validator, bukan terpotong diam-diam.
     */
    private fun bacaTerbatas(uri: Uri): ByteArray? {
        val resolver = activity.contentResolver
        val dilaporkan = try {
            resolver.query(uri, arrayOf(OpenableColumns.SIZE), null, null, null)?.use { kursor ->
                if (!kursor.moveToFirst()) {
                    null
                } else {
                    val idx = kursor.getColumnIndex(OpenableColumns.SIZE)
                    if (idx < 0 || kursor.isNull(idx)) null else kursor.getLong(idx)
                }
            }
        } catch (e: Exception) {
            null
        } ?: return null
        if (dilaporkan < 0) return null
        return try {
            resolver.openInputStream(uri)?.use { masukan ->
                val hasil = ByteArrayOutputStream()
                val penyangga = ByteArray(8192)
                var total = 0
                while (true) {
                    val dibaca = masukan.read(penyangga)
                    if (dibaca < 0) break
                    total += dibaca
                    if (total > ValidasiAkunLayanan.BATAS_UKURAN_BYTES) {
                        return ByteArray(ValidasiAkunLayanan.BATAS_UKURAN_BYTES + 1)
                    }
                    hasil.write(penyangga, 0, dibaca)
                }
                hasil.toByteArray()
            }
        } catch (e: Exception) {
            null
        }
    }
}
