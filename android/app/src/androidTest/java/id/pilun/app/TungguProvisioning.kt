package id.pilun.app

import android.os.Looper
import android.os.SystemClock
import androidx.test.core.app.ActivityScenario
import org.junit.Assert.fail

internal fun ActivityScenario<MainActivity>.tungguStatusProvisioning(
    diharapkan: String, timeoutMs: Long = 10_000
) {
    check(Looper.myLooper() != Looper.getMainLooper())
    val akhir = SystemClock.elapsedRealtime() + timeoutMs
    do {
        var cocok = false
        onActivity { activity ->
            cocok = activity.provisioningUi?.teksStatus?.text?.toString() == diharapkan
        }
        if (cocok) return
        // Hanya utas instrumentasi yang menunggu. Kelulusan berdasarkan kondisi,
        // bukan asumsi bahwa impor selesai setelah durasi tertentu.
        SystemClock.sleep(25)
    } while (SystemClock.elapsedRealtime() < akhir)
    fail("Status provisioning tidak mencapai keadaan akhir yang diharapkan")
}
