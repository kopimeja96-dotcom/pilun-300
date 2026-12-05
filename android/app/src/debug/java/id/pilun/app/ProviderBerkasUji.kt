package id.pilun.app

import android.content.ContentProvider
import android.content.ContentValues
import android.database.Cursor
import android.database.MatrixCursor
import android.net.Uri
import android.os.ParcelFileDescriptor
import android.provider.OpenableColumns
import java.io.File
import java.security.KeyPairGenerator
import java.security.interfaces.RSAPrivateKey
import java.util.Base64

/**
 * Provider berkas fixture untuk uji provisioning (HANYA rakitan debug —
 * tidak pernah masuk rilis). Deklarasinya ada di src/debug/AndroidManifest.xml:
 * deklarasi lewat manifes androidTest terbukti TIDAK terdaftar di perangkat
 * (Run 39: "No content provider: id.pilun.app.uji"), jadi provider dipindah
 * ke sumber debug tempat manifesnya pasti tergabung ke APK aplikasi debug.
 * Menyajikan satu JSON akun layanan sintetis yang sah dan satu berkas rusak,
 * lengkap dengan ukuran yang dilaporkan lewat OpenableColumns.SIZE.
 */
class ProviderBerkasUji : ContentProvider() {

    companion object {
        const val OTORITAS = "id.pilun.app.uji"
        val URI_SAH: Uri = Uri.parse("content://$OTORITAS/kunci-sah.json")
        val URI_RUSAK: Uri = Uri.parse("content://$OTORITAS/kunci-rusak.json")
        val URI_GALAT: Uri = Uri.parse("content://$OTORITAS/galat.txt")

        @Volatile
        var galatTerakhir: String? = null

        private val isiSah: ByteArray by lazy { buatJsonSah() }
        private val isiRusak: ByteArray = "{\"type\":\"service_account\",\"private_key\":\"rusak\"}"
            .toByteArray(Charsets.UTF_8)

        fun isiUntuk(uri: Uri): ByteArray? = try {
            when (uri) {
                URI_SAH -> isiSah
                URI_RUSAK -> isiRusak
                URI_GALAT -> (galatTerakhir ?: "tidak ada galat tercatat")
                    .toByteArray(Charsets.UTF_8)
                else -> null
            }
        } catch (t: Throwable) {
            // Kegagalan di proses provider tidak terlihat dari proses aplikasi;
            // simpan jejaknya agar tes bisa membacanya lewat URI_GALAT.
            galatTerakhir = t.stackTraceToString()
            null
        }

        private fun buatJsonSah(): ByteArray {
            val pasangan = KeyPairGenerator.getInstance("RSA").apply { initialize(2048) }
                .generateKeyPair()
            val pkcs8 = (pasangan.private as RSAPrivateKey).encoded
            val tubuh = Base64.getMimeEncoder(64, "\n".toByteArray(Charsets.US_ASCII))
                .encodeToString(pkcs8)
            val pem = "-----BEGIN PRIVATE KEY-----\n$tubuh\n-----END PRIVATE KEY-----\n"
            val pemJson = pem.replace("\n", "\\n")
            return ("{\"type\":\"service_account\",\"project_id\":\"pilun-uji\"," +
                "\"private_key_id\":\"fixture\",\"private_key\":\"$pemJson\"," +
                "\"client_email\":\"fixture@pilun.invalid\"," +
                "\"token_uri\":\"https://oauth2.googleapis.com/token\"}")
                .toByteArray(Charsets.UTF_8)
        }
    }

    override fun onCreate(): Boolean = true

    override fun query(
        uri: Uri, projection: Array<out String>?, selection: String?,
        selectionArgs: Array<out String>?, sortOrder: String?,
    ): Cursor? {
        val isi = isiUntuk(uri) ?: return null
        val kolom = projection ?: arrayOf(OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE)
        val kursor = MatrixCursor(kolom)
        val baris = kolom.map { nama ->
            when (nama) {
                OpenableColumns.DISPLAY_NAME -> uri.lastPathSegment
                OpenableColumns.SIZE -> isi.size.toLong()
                else -> null
            }
        }
        kursor.addRow(baris)
        return kursor
    }

    override fun openFile(uri: Uri, mode: String): ParcelFileDescriptor? {
        val isi = isiUntuk(uri) ?: return null
        val berkas = File(context!!.cacheDir, "fixture-${uri.lastPathSegment}")
        berkas.writeBytes(isi)
        return ParcelFileDescriptor.open(berkas, ParcelFileDescriptor.MODE_READ_ONLY)
    }

    override fun getType(uri: Uri): String = "application/json"

    override fun insert(uri: Uri, values: ContentValues?): Uri? =
        throw UnsupportedOperationException()

    override fun delete(uri: Uri, selection: String?, selectionArgs: Array<out String>?): Int =
        throw UnsupportedOperationException()

    override fun update(
        uri: Uri, values: ContentValues?, selection: String?,
        selectionArgs: Array<out String>?,
    ): Int = throw UnsupportedOperationException()
}
