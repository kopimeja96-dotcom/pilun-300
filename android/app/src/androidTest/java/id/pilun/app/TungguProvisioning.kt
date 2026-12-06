package id.pilun.app

import android.os.Looper
import android.os.SystemClock
import android.graphics.Rect
import android.view.View
import androidx.test.core.app.ActivityScenario
import androidx.test.platform.app.InstrumentationRegistry
import java.util.concurrent.ExecutorService
import java.util.concurrent.TimeUnit

internal fun tungguKondisiProvisioning(
    deskripsi: String,
    timeoutMs: Long = 10_000,
    kondisi: () -> Boolean,
) {
    check(Looper.myLooper() != Looper.getMainLooper()) {
        "Jangan menunggu kondisi dari main thread"
    }
    val akhir = SystemClock.elapsedRealtime() + timeoutMs
    do {
        if (kondisi()) return
        SystemClock.sleep(25)
    } while (SystemClock.elapsedRealtime() < akhir)
    throw AssertionError("Tenggat ${timeoutMs}ms: $deskripsi")
}

private val fieldGate by lazy {
    MainActivity::class.java.getDeclaredField("gate").apply { isAccessible = true }
}

internal fun MainActivity.tokenGerbangUji(): Long? {
    check(Looper.myLooper() == Looper.getMainLooper())
    return (fieldGate.get(this) as NetworkGateController).openToken()
}

internal fun View.terlihatDiJendelaUji(): Boolean =
    isAttachedToWindow && windowVisibility == View.VISIBLE && isShown &&
        getGlobalVisibleRect(Rect())

internal fun ActivityScenario<MainActivity>.tungguPanelProvisioningTerbuka(
    timeoutMs: Long = 15_000,
) {
    tungguKondisiProvisioning("gerbang OPEN dan panel provisioning terlihat", timeoutMs) {
        var cocok = false
        onActivity { a ->
            cocok = a.tokenGerbangUji() != null &&
                a.provisioningUi?.teksStatus?.terlihatDiJendelaUji() == true
        }
        cocok
    }
}

internal fun ActivityScenario<MainActivity>.tungguStatusProvisioning(
    diharapkan: String,
    timeoutMs: Long = 10_000,
) {
    tungguKondisiProvisioning("status provisioning terlihat: $diharapkan", timeoutMs) {
        var cocok = false
        onActivity { a ->
            val v = a.provisioningUi?.teksStatus
            cocok = a.tokenGerbangUji() != null && v != null &&
                v.terlihatDiJendelaUji() && v.text.toString() == diharapkan
        }
        cocok
    }
}

/**
 * Pagar untuk implementasi 31497d5: mulaiImpor mengantrekan pekerjaan
 * sebelum kembali, ke executor tunggal ini. Tunggu antrean di luar main,
 * lalu tunggu juga pengiriman callback selesai ke main.
 */
internal fun tungguAntreanImporProvisioning() {
    check(Looper.myLooper() != Looper.getMainLooper())
    val f = ProvisioningKunciUi::class.java.getDeclaredField("pekerjaImpor")
    f.isAccessible = true
    val executor = f.get(null) as ExecutorService
    executor.submit(Runnable { }).get(15, TimeUnit.SECONDS)
    InstrumentationRegistry.getInstrumentation().waitForIdleSync()
}
