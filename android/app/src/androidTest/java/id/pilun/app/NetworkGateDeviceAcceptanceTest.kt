package id.pilun.app

import android.app.Activity
import android.content.Context
import android.graphics.Bitmap
import android.net.ConnectivityManager
import android.net.NetworkCapabilities as NC
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.view.PixelCopy
import android.view.View
import android.view.ViewGroup
import android.widget.TextView
import androidx.test.core.app.ActivityScenario
import androidx.test.platform.app.InstrumentationRegistry
import org.json.JSONArray
import org.json.JSONObject
import org.junit.Test
import java.io.File
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit

class NetworkGateDeviceAcceptanceTest {
    private val ins = InstrumentationRegistry.getInstrumentation()
    private val ctx get() = ins.targetContext
    private lateinit var dir: File
    private lateinit var scenario: String
    private val events = JSONArray()
    private var current: ActivityScenario<MainActivity>? = null
    private var original: MainActivity? = null
    private var firstToken: Long? = null
    private var phase = "setup"
    private var failureRecorded = false
    private val blockedText = "Aplikasi memerlukan koneksi internet. " +
        "Layar ini akan terbuka otomatis setelah koneksi pulih."

    private data class Sample(
        val ms: Long, val present: Boolean, val internet: Boolean,
        val validated: Boolean, val captive: Boolean, val gate: String?,
        val token: Long?, val focused: Boolean,
    ) {
        val online get() = present && internet && validated && !captive
        // Konservatif: default belum hilang bukan bukti cold start offline.
        val offline get() = !present
    }

    private fun visibleText(v: View, text: String): Boolean {
        if (v is TextView && v.text.toString() == text && v.terlihatDiJendelaUji()) return true
        if (v is ViewGroup) for (i in 0 until v.childCount) {
            if (visibleText(v.getChildAt(i), text)) return true
        }
        return false
    }

    private fun sample(): Sample {
        val cm = ctx.getSystemService(Context.CONNECTIVITY_SERVICE) as ConnectivityManager
        val net = cm.activeNetwork
        val caps = cm.getNetworkCapabilities(net)
        var gate: String? = null
        var token: Long? = null
        var focused = false
        current?.onActivity { a ->
            check(a === original) { "Instance Activity berubah" }
            token = a.tokenGerbangUji()
            focused = a.hasWindowFocus()
            val root = a.window.decorView
            val content = a.provisioningUi?.teksStatus?.terlihatDiJendelaUji() == true
            gate = when {
                token != null && content && !visibleText(root, blockedText) -> "OPEN"
                token == null && !content && visibleText(root, blockedText) -> "BLOCKED"
                token == null && !content && visibleText(root, "Memeriksa koneksi internet…") ->
                    "CHECKING"
                else -> "INCONSISTENT"
            }
        }
        return Sample(SystemClock.elapsedRealtime(), net != null,
            caps?.hasCapability(NC.NET_CAPABILITY_INTERNET) == true,
            caps?.hasCapability(NC.NET_CAPABILITY_VALIDATED) == true,
            caps?.hasCapability(NC.NET_CAPABILITY_CAPTIVE_PORTAL) == true,
            gate, token, focused)
    }

    private fun record(s: Sample, result: String) {
        events.put(JSONObject().put("scenario", scenario).put("phase", phase)
            .put("elapsedMs", s.ms).put("defaultPresent", s.present)
            .put("internet", s.internet).put("validated", s.validated)
            .put("captivePortal", s.captive).put("gate", s.gate ?: JSONObject.NULL)
            .put("result", result))
        val tmp = File(dir, "events.tmp")
        tmp.writeText(events.toString())
        check(tmp.renameTo(File(dir, "events.json")))
    }

    private fun reject(s: Sample, kind: String): Nothing {
        record(s, kind)
        failureRecorded = true
        throw AssertionError("$scenario/$phase: $kind")
    }

    private fun await(name: String, kind: String, predicate: (Sample) -> Boolean): Sample {
        phase = name
        val end = SystemClock.elapsedRealtime() + 45_000
        while (true) {
            val s = sample()
            if (predicate(s)) {
                record(s, "PASS")
                return s
            }
            if (s.ms >= end) reject(s, kind)
            SystemClock.sleep(100)
        }
    }

    private fun launch() {
        phase = "launch"
        current = ActivityScenario.launch(MainActivity::class.java)
        current!!.onActivity { original = it }
    }

    private fun signal(name: String) {
        check(File(dir, name).createNewFile())
    }

    private fun capture(name: String, valid: (Sample) -> Boolean) {
        phase = "capture_$name"
        val before = sample()
        if (!valid(before)) reject(before, "TEST_FAILED")
        val done = CountDownLatch(1)
        var result = -1
        lateinit var image: Bitmap
        current!!.onActivity { a ->
            check(a === original && a.hasWindowFocus())
            // La cible a été vidée par le runner; aucune clé dans le panneau.
            check(a.provisioningUi!!.teksStatus.text.toString() == ProvisioningKunciUi.TEKS_BELUM)
            val decor = a.window.decorView
            image = Bitmap.createBitmap(decor.width, decor.height, Bitmap.Config.ARGB_8888)
            PixelCopy.request(a.window, image, {
                result = it
                done.countDown()
            }, Handler(Looper.getMainLooper()))
        }
        check(done.await(8, TimeUnit.SECONDS) && result == PixelCopy.SUCCESS)
        try {
            File(dir, "$name.png").outputStream().use {
                check(image.compress(Bitmap.CompressFormat.PNG, 100, it))
            }
        } finally {
            image.recycle()
        }
        val after = sample()
        if (!valid(after)) reject(after, "TEST_FAILED")
        signal("ready-$name")
        val end = SystemClock.elapsedRealtime() + 30_000
        while (!File(dir, "ack-$name").isFile) {
            if (SystemClock.elapsedRealtime() >= end) reject(sample(), "TEST_FAILED")
            SystemClock.sleep(50)
        }
        val held = sample()
        if (!valid(held)) reject(held, "TEST_FAILED")
        record(held, "PASS")
    }

    @Test fun siklusNyata() {
        val args = InstrumentationRegistry.getArguments()
        val nonce = requireNotNull(args.getString("f6nonce"))
        require(nonce.matches(Regex("[0-9a-f]{32}")))
        scenario = requireNotNull(args.getString("f6scenario"))
        dir = File(ctx.filesDir, "f6-$nonce/$scenario").apply { check(mkdirs()) }
        val pre = "PREREQUISITE_FAILED"
        val test = "TEST_FAILED"
        val blocked: (Sample) -> Boolean = { it.offline && it.focused && it.gate == "BLOCKED" }
        val open: (Sample) -> Boolean = { it.online && it.focused && it.gate == "OPEN" }
        try {
            when (scenario) {
                "preflight_online" -> await("validated_before_regression", pre) { it.online }
                "cold_start_offline" -> {
                    await("offline_before_launch", pre) { it.offline }
                    launch()
                    await("cold_blocked", test, blocked)
                    capture("cold-offline", blocked)
                }
                "session_disconnect_recover" -> {
                    await("online_before_launch", pre) { it.online }
                    launch()
                    firstToken = await("session_open", test, open).token
                    signal("disconnect-now")
                    await("os_offline", pre) { it.offline }
                    await("session_blocked", test, blocked)
                    capture("session-blocked", blocked)
                    // Host tidak boleh memulihkan radio sebelum ACK diperiksa.
                    signal("restore-now")
                    await("os_recovered", pre) { it.online }
                    val recovered: (Sample) -> Boolean = { open(it) && it.token != firstToken }
                    await("session_recovered", test, recovered)
                    capture("recovered-fixture", recovered)
                }
                else -> error("Skenario tidak dikenal")
            }
        } catch (e: Throwable) {
            if (!failureRecorded) runCatching { record(sample(), test) }
            throw e
        } finally {
            current?.close()
        }
    }
}
