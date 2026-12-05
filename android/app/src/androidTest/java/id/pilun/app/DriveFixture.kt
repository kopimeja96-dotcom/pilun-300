package id.pilun.app

import android.content.Context
import androidx.test.platform.app.InstrumentationRegistry
import java.io.File
import java.net.URL
import java.security.KeyStore
import java.security.cert.CertificateFactory
import javax.net.ssl.HttpsURLConnection
import javax.net.ssl.SSLContext
import javax.net.ssl.TrustManagerFactory
import org.junit.Assert.assertEquals
import org.junit.Assert.fail

internal class DriveFixture {
    val ctx: Context = InstrumentationRegistry.getInstrumentation()
        .targetContext.applicationContext
    private val dir = File(ctx.filesDir, "drive5-ci")
    val brankas = BrankasProses.ambil(ctx)
    val root = BuildConfig.PILUN_DRIVE_ROOT_ID

    init {
        check(root == "root-pilun-test")
    }

    private val ssl = run {
        val cert = File(dir, "ca.pem").inputStream().use {
            CertificateFactory.getInstance("X.509").generateCertificate(it)
        }
        val store = KeyStore.getInstance(KeyStore.getDefaultType())
        store.load(null)
        store.setCertificateEntry("pilun-test-only", cert)
        val tm = TrustManagerFactory.getInstance(TrustManagerFactory.getDefaultAlgorithm())
        tm.init(store)
        SSLContext.getInstance("TLS").apply { init(null, tm.trustManagers, null) }
    }

    private fun lokal(path: String): HttpsURLConnection {
        require(path.startsWith("/") && !path.startsWith("//"))
        return (URL("https://localhost:18443$path").openConnection() as HttpsURLConnection)
            .apply {
                sslSocketFactory = ssl.socketFactory
                // Hostname verifier tetap default; SAN sertifikat harus localhost.
                instanceFollowRedirects = false
                useCaches = false
                connectTimeout = 3000
                readTimeout = 3000
            }
    }

    fun tokenHttp() = DriveTokenHttp { lokal("/token") }

    fun http(tokens: DriveTokenProvider) = DriveReadHttp(tokens) { raw ->
        val u = java.net.URI(raw)
        check(u.scheme == "https" && u.rawAuthority == "www.googleapis.com")
        check(u.rawPath.startsWith("/drive/v3/files"))
        lokal(u.rawPath + (u.rawQuery?.let { "?$it" } ?: ""))
    }

    fun impor(name: String = "sa.json") {
        val src = File(dir, name)
        val bytes = src.readBytes()
        try {
            val sah = ValidasiAkunLayanan.validasi(bytes) as ValidasiAkunLayanan.Hasil.Sah
            PilunDriveBridge.ubahKredensial { brankas.impor(sah.jsonAsli) }
        } finally {
            bytes.fill(0)
            check(src.delete())
        }
        assertEquals(BrankasKredensial.Status.TERPASANG, brankas.status())
    }

    fun pasang() {
        PilunDriveBridge.pasangInternal(
            brankas, root, { DriveTokenProvider(it, tokenHttp()) }, { http(it) }
        )
    }

    fun reader(): PilunDriveReader {
        val tokens = DriveTokenProvider(ServiceAccountJwt(brankas), tokenHttp())
        return PilunDriveReader(root, http(tokens))
    }

    fun putusServer() {
        val c = lokal("/__fixture/stop")
        try {
            c.requestMethod = "POST"
            assertEquals(204, c.responseCode)
        } finally {
            c.disconnect()
        }
    }

    fun expectedDocHash(): String = File(dir, "doc.sha256").readText().trim()

    fun rusakkanCiphertext() {
        // Direktori ini milik instalasi sintetis yang baru di-pm clear.
        val base = File(ctx.noBackupFilesDir, "kredensial")
        val files = base.walkTopDown().filter { it.isFile && it.length() > 0 }.toList()
        check(files.isNotEmpty())
        for (f in files) {
            java.io.RandomAccessFile(f, "rw").use {
                val pos = it.length() - 1
                it.seek(pos)
                val old = it.readUnsignedByte()
                it.seek(pos)
                it.writeByte(old xor 1)
            }
        }
        assertEquals(BrankasKredensial.Status.RUSAK_ATAU_TIDAK_TERBACA, brankas.status())
    }
}

internal fun expectDrive(code: DriveErrorCode, block: () -> Unit) {
    try {
        block()
        fail("Operasi seharusnya gagal: ${code.name}")
    } catch (e: DriveFailure) {
        assertEquals(code, e.kode)
    }
}
