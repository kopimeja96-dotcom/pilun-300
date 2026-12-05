package id.pilun.app

import android.content.Context
import androidx.test.core.app.ActivityScenario
import androidx.test.core.app.ApplicationProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import androidx.test.uiautomator.By
import androidx.test.uiautomator.UiDevice
import androidx.test.uiautomator.Until
import java.net.HttpURLConnection
import java.net.Proxy
import java.net.URL
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class MesinWebViewTest {
    private val context: Context
        get() = ApplicationProvider.getApplicationContext()

    @Test
    fun penandaDariFlaskTerlihatDanTetapSetelahRekreasi() {
        val device = UiDevice.getInstance(
            InstrumentationRegistry.getInstrumentation()
        )
        ActivityScenario.launch(MainActivity::class.java).use { scenario ->
            val awal = MesinLokal.mulai(context)
            fun terlihat(): Boolean = device.wait(
                Until.hasObject(By.textContains(awal.penanda)),
                15_000L
            )

            assertTrue("Penanda Flask tidak terlihat di WebView", terlihat())
            scenario.recreate()
            val sesudah = MesinLokal.mulai(context)
            assertEquals(awal.asal, sesudah.asal)
            assertEquals(awal.penanda, sesudah.penanda)
            assertTrue("Penanda hilang setelah rekreasi", terlihat())
        }
    }

    @Test
    fun endpointTanpaOtorisasiDitolakOlehFlask() {
        val info = MesinLokal.mulai(context)
        val conn = URL(info.urlBukti).openConnection(Proxy.NO_PROXY)
            as HttpURLConnection
        try {
            conn.connectTimeout = 5_000
            conn.readTimeout = 5_000
            conn.useCaches = false
            conn.instanceFollowRedirects = false
            assertEquals(403, conn.responseCode)
        } finally {
            conn.disconnect()
        }
    }
}
