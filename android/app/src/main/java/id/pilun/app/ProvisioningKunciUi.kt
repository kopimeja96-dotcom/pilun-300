package id.pilun.app

import android.app.Activity
import android.content.ContentResolver
import android.content.Intent
import android.net.Uri
import android.os.Handler
import android.os.Looper
import android.provider.OpenableColumns
import android.view.View
import android.widget.Button
import android.widget.LinearLayout
import android.widget.TextView
import java.io.ByteArrayOutputStream
import java.lang.ref.WeakReference
import java.util.concurrent.Executors

/**
 * UI provisioning kunci akun layanan (Fitur 4, irisan 3).
 * Pemilih berkas sistem (ACTION_OPEN_DOCUMENT, baca saja, tanpa izin
 * penyimpanan luas); isi dibaca terbatas, divalidasi, lalu disimpan brankas.
 * Pesan kegagalan selalu generik — alasan rinci tidak ditampilkan.
 * Fitur 5: pembacaan, validasi, dan impor berjalan di thread pekerja;
 * mutasi brankas dibungkus PilunDriveBridge.ubahKredensial agar token
 * Drive dibatalkan sesudah kredensial berubah.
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

        private const val TEKS_MEMPROSES = "Memeriksa dan memasang kunci…"
        private const val TEKS_GAGAL = "Kunci gagal dipasang."
        private val pekerjaImpor = Executors.newSingleThreadExecutor()
        private val utama = Handler(Looper.getMainLooper())

        // Dua field ini hanya dibaca/ditulis di main thread.
        private var sedangImpor = false
        private var panelAktif = WeakReference<ProvisioningKunciUi>(null)
    }

    val teksStatus: TextView = TextView(activity)

    private val tombolPasang: Button = Button(activity).apply {
        text = "Pasang kunci akun layanan"
        setOnClickListener { mulaiPilih() }
    }

    fun buatTampilan(): View {
        panelAktif = WeakReference(this)
        segarkanStatus()
        return LinearLayout(activity).apply {
            orientation = LinearLayout.VERTICAL
            addView(teksStatus)
            addView(tombolPasang)
        }
    }

    fun segarkanStatus() {
        if (sedangImpor) {
            teksStatus.text = TEKS_MEMPROSES
            tombolPasang.isEnabled = false
            return
        }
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
        check(Looper.myLooper() == Looper.getMainLooper()) {
            "prosesUri harus dipanggil dari main thread"
        }
        if (sedangImpor) return

        sedangImpor = true
        panelAktif = WeakReference(this)
        segarkanStatus()

        val resolver = activity.applicationContext.contentResolver
        val tujuan = brankas
        pekerjaImpor.execute {
            var pesanGalat: String? = null
            try {
                val bytes = bacaTerbatas(resolver, uri)
                if (bytes == null) {
                    pesanGalat = TEKS_TIDAK_SAH
                } else {
                    try {
                        when (val hasil = ValidasiAkunLayanan.validasi(bytes)) {
                            is ValidasiAkunLayanan.Hasil.Tolak ->
                                pesanGalat = TEKS_TIDAK_SAH

                            is ValidasiAkunLayanan.Hasil.Sah -> {
                                PilunDriveBridge.ubahKredensial {
                                    // Jangan menimpa kunci jika status telah berubah
                                    // sejak pemilih berkas dibuka.
                                    if (tujuan.status() ==
                                        BrankasKredensial.Status.BELUM_DIPASANG
                                    ) {
                                        tujuan.impor(hasil.jsonAsli)
                                    }
                                }
                            }
                        }
                    } finally {
                        bytes.fill(0)
                    }
                }
            } catch (_: Exception) {
                // Tidak menampilkan URI, isi JSON, atau exception mentah.
                pesanGalat = TEKS_GAGAL
            } finally {
                val pesanAkhir = pesanGalat
                utama.post {
                    sedangImpor = false
                    val panel = panelAktif.get()
                    if (panel != null && !panel.activity.isFinishing &&
                        !panel.activity.isDestroyed
                    ) {
                        panel.segarkanStatus()
                        // Bila brankas TERPASANG atau RUSAK, pertahankan status
                        // aktualnya; jangan menutupinya dengan galat pemilih.
                        if (pesanAkhir != null && panel.tombolPasang.isEnabled) {
                            panel.teksStatus.text = pesanAkhir
                        }
                    }
                }
            }
        }
    }
}

/**
 * Baca isi URI lewat ContentResolver. Ukuran yang dilaporkan provider
 * diperiksa, dan aliran tetap dibatasi saat dibaca walaupun laporan
 * ukurannya lebih kecil dari isi sebenarnya.
 */
private fun bacaTerbatas(resolver: ContentResolver, uri: Uri): ByteArray? {
    val batas = ValidasiAkunLayanan.BATAS_UKURAN_BYTES
    val dilaporkan = try {
        resolver.query(uri, arrayOf(OpenableColumns.SIZE), null, null, null)?.use { kursor ->
            if (!kursor.moveToFirst()) null else {
                val idx = kursor.getColumnIndex(OpenableColumns.SIZE)
                if (idx < 0 || kursor.isNull(idx)) null else kursor.getLong(idx)
            }
        }
    } catch (_: Exception) {
        null
    } ?: return null

    if (dilaporkan < 0 || dilaporkan > batas.toLong()) return null
    return try {
        resolver.openInputStream(uri)?.use { masukan ->
            val hasil = ByteArrayOutputStream()
            val penyangga = ByteArray(8192)
            try {
                while (true) {
                    val dibaca = masukan.read(penyangga)
                    if (dibaca < 0) break
                    if (dibaca > batas - hasil.size()) return null
                    hasil.write(penyangga, 0, dibaca)
                }
                hasil.toByteArray()
            } finally {
                penyangga.fill(0)
            }
        }
    } catch (_: Exception) {
        null
    }
}
