package id.pilun.app

import android.os.SystemClock
import org.json.JSONObject
import java.io.ByteArrayOutputStream
import java.io.IOException
import java.net.ProtocolException
import java.net.URL
import java.net.URLEncoder
import java.security.cert.CertificateException
import javax.net.ssl.HttpsURLConnection
import javax.net.ssl.SSLException

// Sengaja bukan data class: toString() tidak boleh mencetak bearer.
internal class DriveTokenLease(
    internal val bearer: String,
    internal val refreshAtMs: Long
)

internal class DriveTokenProvider(
    private val jwt: ServiceAccountJwt,
    private val http: DriveTokenHttp = DriveTokenHttp(),
    private val elapsedMs: () -> Long = { SystemClock.elapsedRealtime() }
) {
    private var aktif: DriveTokenLease? = null

    // Jalankan di thread pekerja, bukan main thread. Satu instance per brankas.
    @Synchronized
    fun ambil(): DriveTokenLease {
        try {
            jwt.pastikanTerpasang()
        } catch (e: DriveFailure) {
            aktif = null
            throw e
        }
        val now = elapsedMs()
        aktif?.let { if (now < it.refreshAtMs) return it }
        aktif = null

        val assertion = jwt.buat() // callback brankas selesai sebelum I/O
        val start = elapsedMs()
        val reply = http.tukar(assertion)
        val ttlMs = reply.ttlSeconds * 1000L
        val margin = minOf(60_000L, ttlMs / 5L)
        val refreshAt = start + ttlMs - margin
        if (elapsedMs() >= refreshAt) driveFail(DriveErrorCode.LAYANAN_SEMENTARA)
        return DriveTokenLease(reply.bearer, refreshAt).also { aktif = it }
    }

    // Panggil setelah perubahan material kredensial (termasuk TERPASANG -> TERPASANG).
    @Synchronized
    fun batalkanSemua() {
        aktif = null
    }

    // Reader membatasi pengulangan GET karena 401 menjadi satu kali per operasi.
    @Synchronized
    fun tolak401(dipakai: DriveTokenLease) {
        if (aktif === dipakai) aktif = null
    }
}

internal class DriveTokenReply(val bearer: String, val ttlSeconds: Long)

internal class DriveTokenHttp(
    private val buka: () -> HttpsURLConnection = {
        URL(DriveOAuth.TOKEN_URL).openConnection() as HttpsURLConnection
    }
) {
    fun tukar(assertion: String): DriveTokenReply {
        var koneksi: HttpsURLConnection? = null
        try {
            val c = buka()
            koneksi = c
            c.instanceFollowRedirects = false
            c.useCaches = false
            c.connectTimeout = DriveReadLimits.CONNECT_TIMEOUT_MS
            c.readTimeout = DriveReadLimits.READ_TIMEOUT_MS
            c.requestMethod = "POST"
            c.doOutput = true
            c.setRequestProperty("Accept", "application/json")
            c.setRequestProperty("Cache-Control", "no-store")
            c.setRequestProperty("Content-Type", "application/x-www-form-urlencoded")
            val form =
                "grant_type=${encode(DriveOAuth.GRANT)}&assertion=${encode(assertion)}"
            val bytes = form.toByteArray(Charsets.US_ASCII)
            try {
                c.setFixedLengthStreamingMode(bytes.size)
                c.outputStream.use { it.write(bytes) }
            } finally {
                bytes.fill(0)
            }

            when (c.responseCode) {
                200 -> return parse(bacaTerbatas(c))
                408, 429, in 500..599 -> driveFail(DriveErrorCode.LAYANAN_SEMENTARA)
                400, 401, 403 -> driveFail(DriveErrorCode.AUTENTIKASI_GAGAL)
                else -> driveFail(DriveErrorCode.RESPONS_TIDAK_SAH)
            }
        } catch (e: DriveFailure) {
            throw e
        } catch (_: SSLException) {
            driveFail(DriveErrorCode.TLS_TIDAK_SAH)
        } catch (_: ProtocolException) {
            driveFail(DriveErrorCode.RESPONS_TIDAK_SAH)
        } catch (e: IOException) {
            if (generateSequence<Throwable>(e) { it.cause }
                .take(12).any { it is SSLException || it is CertificateException }) {
                driveFail(DriveErrorCode.TLS_TIDAK_SAH)
            }
            driveFail(DriveErrorCode.JARINGAN_TIDAK_TERSEDIA)
        } finally {
            koneksi?.disconnect()
        }
    }

    private fun bacaTerbatas(c: HttpsURLConnection): ByteArray {
        val limit = DriveReadLimits.MAX_TOKEN_RESPONSE_BYTES
        if (c.contentLengthLong > limit) driveFail(DriveErrorCode.RESPONS_TIDAK_SAH)
        val out = ByteArrayOutputStream()
        val buf = ByteArray(2048)
        try {
            c.inputStream.use { input ->
                while (true) {
                    val n = input.read(buf)
                    if (n == -1) break
                    if (n > limit - out.size()) driveFail(DriveErrorCode.RESPONS_TIDAK_SAH)
                    out.write(buf, 0, n)
                }
            }
            return out.toByteArray()
        } finally {
            buf.fill(0)
        }
    }

    private fun parse(raw: ByteArray): DriveTokenReply {
        try {
            val obj = JSONObject(String(raw, Charsets.UTF_8))
            val type = obj.opt("token_type") as? String
            require(type.equals("Bearer", ignoreCase = true))
            val token = obj.opt("access_token") as? String ?: error("token")
            require(token.length in 1..8192 && token.all { it.code in 33..126 })
            val ttl = obj.opt("expires_in").toString().toLongOrNull() ?: error("ttl")
            require(ttl > 0)
            // Boleh menyegarkan lebih awal; jangan menyimpan token > 1 jam.
            return DriveTokenReply(token, minOf(ttl, 3600L))
        } catch (_: Exception) {
            driveFail(DriveErrorCode.RESPONS_TIDAK_SAH)
        } finally {
            raw.fill(0)
        }
    }

    private fun encode(value: String): String = URLEncoder.encode(value, "UTF-8")
}
