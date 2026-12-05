package id.pilun.app

import android.net.Uri
import android.os.SystemClock
import org.json.JSONObject
import java.io.ByteArrayOutputStream
import java.io.IOException
import java.io.InterruptedIOException
import java.net.ProtocolException
import java.net.SocketTimeoutException
import java.net.URL
import java.security.cert.CertificateException
import java.util.concurrent.ArrayBlockingQueue
import java.util.concurrent.Callable
import java.util.concurrent.ExecutionException
import java.util.concurrent.FutureTask
import java.util.concurrent.RejectedExecutionException
import java.util.concurrent.ThreadPoolExecutor
import java.util.concurrent.TimeUnit
import java.util.concurrent.TimeoutException
import javax.net.ssl.HttpsURLConnection
import javax.net.ssl.SSLException

internal class DriveReadHttp(
    private val tokens: DriveTokenProvider,
    // Seam konstruktor untuk androidTest; produksi tidak membaca endpoint dari input.
    private val buka: (String) -> HttpsURLConnection = {
        URL(it).openConnection() as HttpsURLConnection
    }
) {
    companion object {
        private const val TOTAL_MS = 45_000L
        private val workers = ThreadPoolExecutor(
            2, 2, 30L, TimeUnit.SECONDS, ArrayBlockingQueue<Runnable>(4)
        ).apply { allowCoreThreadTimeOut(true) }
    }

    internal class Operasi {
        private val akhir = SystemClock.elapsedRealtime() + TOTAL_MS
        @Volatile var batal = false
        var retrySisa = 2
        var pernah401 = false

        fun sisa(): Int {
            val ms = akhir - SystemClock.elapsedRealtime()
            if (batal || Thread.currentThread().isInterrupted || ms <= 0)
                driveFail(DriveErrorCode.LAYANAN_SEMENTARA)
            return ms.toInt()
        }
    }

    fun <T> operasi(block: (Operasi) -> T): T {
        val op = Operasi()
        val task = FutureTask(Callable { op.sisa(); block(op).also { op.sisa() } })
        try {
            workers.execute(task)
            return task.get(op.sisa().toLong(), TimeUnit.MILLISECONDS)
        } catch (_: RejectedExecutionException) {
            driveFail(DriveErrorCode.LAYANAN_SEMENTARA)
        } catch (_: TimeoutException) {
            driveFail(DriveErrorCode.LAYANAN_SEMENTARA)
        } catch (_: InterruptedException) {
            Thread.currentThread().interrupt()
            driveFail(DriveErrorCode.LAYANAN_SEMENTARA)
        } catch (e: ExecutionException) {
            val cause = e.cause
            if (cause is DriveFailure) throw cause
            if (cause is Error) throw cause
            driveFail(DriveErrorCode.RESPONS_TIDAK_SAH)
        } finally {
            op.batal = true
            task.cancel(true)
            workers.remove(task)
        }
    }

    fun get(
        op: Operasi, id: String?, query: Map<String, String>, limit: Int
    ): ByteArray {
        val uri = Uri.parse("https://www.googleapis.com/drive/v3/files").buildUpon()
        if (id != null) uri.appendPath(id)
        query.forEach { (k, v) -> uri.appendQueryParameter(k, v) }
        val url = uri.build().toString()
        while (true) {
            op.sisa()
            try {
                val lease = tokens.ambil()
                op.sisa() // token mungkin menunggu monitor atau pertukaran HTTPS
                val data = sekali(op, url, limit, lease)
                if (data != null) return data
                tokens.tolak401(lease)
                if (op.pernah401) driveFail(DriveErrorCode.AUTENTIKASI_GAGAL)
                op.pernah401 = true
            } catch (e: DriveFailure) {
                if (!e.kode.dapatDicobaUlang || op.retrySisa == 0) throw e
                val jeda = if (op.retrySisa == 2) 150L else 450L
                if (op.sisa() <= jeda) throw e
                op.retrySisa--
                try {
                    Thread.sleep(jeda)
                } catch (_: InterruptedException) {
                    Thread.currentThread().interrupt()
                    driveFail(DriveErrorCode.LAYANAN_SEMENTARA)
                }
            }
        }
    }

    // null hanya untuk 401. Body sukses sepanjang nol tetap ByteArray(0).
    private fun sekali(
        op: Operasi, url: String, limit: Int, lease: DriveTokenLease
    ): ByteArray? {
        var conn: HttpsURLConnection? = null
        try {
            val c = buka(url)
            conn = c
            c.instanceFollowRedirects = false
            c.useCaches = false
            c.requestMethod = "GET"
            c.connectTimeout = minOf(op.sisa(), DriveReadLimits.CONNECT_TIMEOUT_MS)
            c.readTimeout = minOf(op.sisa(), DriveReadLimits.READ_TIMEOUT_MS)
            c.setRequestProperty("Authorization", "Bearer ${lease.bearer}")
            c.setRequestProperty("Cache-Control", "no-store")
            c.setRequestProperty("Accept-Encoding", "identity")
            when (c.responseCode) {
                200 -> return body(op, c, limit)
                401 -> return null
                403 -> driveFail(galat403(op, c))
                404 -> driveFail(DriveErrorCode.TIDAK_DITEMUKAN)
                408, 429, in 500..599 -> driveFail(DriveErrorCode.LAYANAN_SEMENTARA)
                else -> driveFail(DriveErrorCode.RESPONS_TIDAK_SAH)
            }
        } catch (e: IOException) {
            val tls = generateSequence<Throwable>(e) { it.cause }.take(12)
                .any { it is SSLException || it is CertificateException }
            driveFail(when {
                tls -> DriveErrorCode.TLS_TIDAK_SAH
                e is ProtocolException -> DriveErrorCode.RESPONS_TIDAK_SAH
                e is SocketTimeoutException -> DriveErrorCode.JARINGAN_TIDAK_TERSEDIA
                e is InterruptedIOException && op.batal -> DriveErrorCode.LAYANAN_SEMENTARA
                else -> DriveErrorCode.JARINGAN_TIDAK_TERSEDIA
            })
        } finally {
            conn?.disconnect()
        }
    }

    private fun body(op: Operasi, c: HttpsURLConnection, limit: Int): ByteArray {
        val expected = c.contentLengthLong
        if (expected > limit) driveFail(DriveErrorCode.MELEBIHI_BATAS)
        val out = ByteArrayOutputStream()
        val buf = ByteArray(8192)
        c.inputStream.use { stream ->
            while (true) {
                op.sisa()
                val n = try {
                    stream.read(buf)
                } catch (_: java.io.EOFException) {
                    driveFail(DriveErrorCode.JARINGAN_TIDAK_TERSEDIA)
                } catch (_: ProtocolException) {
                    // Di sini header respons sudah diterima; kegagalan terjadi
                    // ketika membaca body. Jangan terbitkan byte parsial.
                    driveFail(DriveErrorCode.JARINGAN_TIDAK_TERSEDIA)
                }
                if (n < 0) break
                if (n > limit - out.size()) driveFail(DriveErrorCode.MELEBIHI_BATAS)
                out.write(buf, 0, n)
            }
        }
        if (expected >= 0 && expected != out.size().toLong())
            driveFail(DriveErrorCode.JARINGAN_TIDAK_TERSEDIA)
        op.sisa()
        return out.toByteArray()
    }

    private fun galat403(op: Operasi, c: HttpsURLConnection): DriveErrorCode {
        val denied = DriveErrorCode.AKSES_DITOLAK
        val stream = c.errorStream ?: return denied
        val out = ByteArrayOutputStream()
        val buf = ByteArray(1024)
        stream.use {
            while (true) {
                op.sisa()
                val n = it.read(buf)
                if (n < 0) break
                if (n > 16_384 - out.size()) return denied
                out.write(buf, 0, n)
            }
        }
        val errors = try {
            JSONObject(out.toString("UTF-8")).optJSONObject("error")?.optJSONArray("errors")
        } catch (_: org.json.JSONException) { null }
        if (errors != null) for (i in 0 until errors.length()) {
            when (errors.optJSONObject(i)?.optString("reason")) {
                "rateLimitExceeded", "userRateLimitExceeded" ->
                    return DriveErrorCode.LAYANAN_SEMENTARA
            }
        }
        return denied
    }
}
