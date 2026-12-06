package id.pilun.app

import android.app.Activity
import android.content.ActivityNotFoundException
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
import java.util.concurrent.atomic.AtomicBoolean

class ProvisioningKunciUi(
    private val activity: Activity,
    private val brankas: BrankasKredensial,
    private val openToken: () -> Long?,
    private val accepts: (Long) -> Boolean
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

        // Hanya main thread; mencegah dua impor bersamaan lintas rotasi.
        private var sedangImpor = false
        private var panelAktif = WeakReference<ProvisioningKunciUi>(null)
    }

    // Jangan timpa token sampai hasil picker lama dikonsumsi.
    private var tokenPicker: Long? = null
    private var izinPekerja: AtomicBoolean? = null
    private var dilepas = false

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
        if (dilepas) return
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
        tombolPasang.isEnabled = openToken() != null && tokenPicker == null &&
            status == BrankasKredensial.Status.BELUM_DIPASANG
    }

    fun buatIntentPilih(): Intent = Intent(Intent.ACTION_OPEN_DOCUMENT).apply {
        addCategory(Intent.CATEGORY_OPENABLE)
        type = "application/json"
    }

    fun mulaiPilih() {
        if (dilepas || sedangImpor || tokenPicker != null) return
        val token = openToken() ?: return
        if (brankas.status() != BrankasKredensial.Status.BELUM_DIPASANG) return
        tokenPicker = token
        tombolPasang.isEnabled = false
        try {
            activity.startActivityForResult(buatIntentPilih(), KODE_MINTA_BERKAS)
        } catch (_: ActivityNotFoundException) {
            tokenPicker = null
            segarkanStatus()
            teksStatus.text = TEKS_GAGAL
        }
    }

    /** Tangani hasil pemilih; true bila kode minta milik provisioning. */
    fun tanganiHasil(kodeMinta: Int, kodeHasil: Int, data: Intent?): Boolean {
        if (kodeMinta != KODE_MINTA_BERKAS) return false
        val asal = tokenPicker
        tokenPicker = null
        if (!dilepas && asal != null && accepts(asal) && kodeHasil ==
            Activity.RESULT_OK) {
            data?.data?.let { mulaiImpor(it, asal) }
        }
        if (!dilepas && openToken() != null) segarkanStatus()
        return true
    }

    /** Pintu aksi langsung (termasuk instrumentasi), bukan jalur hasil picker. */
    fun prosesUri(uri: Uri) {
        check(Looper.myLooper() == Looper.getMainLooper()) {
            "prosesUri harus dipanggil dari main thread"
        }
        if (dilepas || tokenPicker != null) return
        val token = openToken() ?: return
        mulaiImpor(uri, token)
    }

    fun batalkanSesi() {
        izinPekerja?.set(false)
        // Pertahankan slot picker sampai hasil/batal tiba. Token asal kini
        // ditolak gate dan tidak dapat tertukar dengan peluncuran baru.
    }

    fun lepaskan() {
        dilepas = true
        batalkanSesi()
        tokenPicker = null
        if (panelAktif.get() === this) panelAktif.clear()
    }

    private fun mulaiImpor(uri: Uri, token: Long) {
        if (dilepas || sedangImpor || !accepts(token)) return
        if (brankas.status() != BrankasKredensial.Status.BELUM_DIPASANG) return
        val izin = AtomicBoolean(true)
        izinPekerja = izin
        sedangImpor = true
        segarkanStatus()

        val resolver = activity.applicationContext.contentResolver
        val tujuan = brankas
        pekerjaImpor.execute {
            var galat: String? = null
            try {
                if (izin.get()) {
                    val bytes = bacaTerbatas(resolver, uri)
                    if (bytes == null) {
                        galat = TEKS_TIDAK_SAH
                    } else try {
                        if (izin.get()) {
                            when (val hasil = ValidasiAkunLayanan.validasi(bytes)) {
                                is ValidasiAkunLayanan.Hasil.Tolak ->
                                    galat = TEKS_TIDAK_SAH

                                is ValidasiAkunLayanan.Hasil.Sah -> {
                                    if (izin.get()) PilunDriveBridge.ubahKredensial {
                                        if (tujuan.status() ==
                                            BrankasKredensial.Status.BELUM_DIPASANG &&
                                            izin.compareAndSet(true, false)
                                        ) {
                                            tujuan.impor(hasil.jsonAsli)
                                        }
                                    }
                                }
                            }
                        }
                    } finally {
                        bytes.fill(0)
                    }
                }
            } catch (_: Exception) {
                galat = TEKS_GAGAL
            } finally {
                val pesan = galat
                utama.post {
                    sedangImpor = false
                    if (izinPekerja === izin) izinPekerja = null
                    val panel = panelAktif.get()
                    if (panel != null && !panel.dilepas && !panel.activity.isFinishing &&
                        !panel.activity.isDestroyed && panel.openToken() != null
                    ) {
                        // Refresh dari brankas aktual, bukan hasil sesi lama.
                        panel.segarkanStatus()
                        if (panel === this && accepts(token) &&
                            pesan != null && tombolPasang.isEnabled
                        ) teksStatus.text = pesan
                    }
                }
            }
        }
    }
}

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
