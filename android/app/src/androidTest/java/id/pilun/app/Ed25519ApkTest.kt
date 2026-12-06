package id.pilun.app

import android.os.Process
import android.util.Log
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import com.chaquo.python.Python
import com.chaquo.python.android.AndroidPlatform
import java.io.File
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class Ed25519ApkTest {
    @Test
    fun verifikasiEd25519DalamApk() {
        val instrumentation = InstrumentationRegistry.getInstrumentation()
        val target = instrumentation.targetContext
        val destination = File(target.filesDir, "bukti-ed25519-apk.json")

        try {
            if (destination.exists() && !destination.delete()) {
                error("Tidak dapat menghapus laporan bukti sebelumnya")
            }
            if (!Python.isStarted()) {
                Python.start(AndroidPlatform(target))
            }
            val python = Python.getInstance()

            // Aset berada di APK instrumentasi, bukan APK aplikasi target.
            val source = instrumentation.context.assets
                .open("bukti_ed25519_apk.py")
                .bufferedReader(Charsets.UTF_8)
                .use { it.readText() }

            // Namespace terpisah; tidak mengubah modul autentikasi aplikasi.
            val builtins = python.getModule("builtins")
            val scope = builtins.callAttr("dict")
            scope.put("__name__", "bukti_ed25519_apk")
            builtins.callAttr("exec", source, scope)
            val function = scope.get("buktikan")
                ?: error("Fungsi buktikan tidak ditemukan")
            val report = JSONObject(function.call().toString())
            report.put("target_package", target.packageName)

            assertEquals("PASS", report.getString("status"))
            assertEquals("Chaquopy di Android", report.getString("runtime"))
            assertEquals("42.0.8", report.getString("cryptography"))
            assertEquals(Process.myPid(), report.getInt("pid"))
            assertEquals("PASS", report.getString("native_verify"))
            assertEquals("PASS", report.getString("native_reject"))
            assertTrue(report.getInt("api") >= 29)
            assertTrue(report.getJSONArray("abis").length() > 0)
            assertTrue(report.getString("python").startsWith("3.11."))
            assertTrue(report.getString("openssl").isNotBlank())
            assertTrue(report.getString("auth_langganan").isNotBlank())

            val expected = setOf(
                "catatan_sah",
                "tanda_tangan_salah",
                "payload_diubah_id",
                "payload_diubah_email",
                "payload_diubah_sampai",
                "payload_diubah_dibuat",
                "hari_terakhir",
                "kedaluwarsa",
                "id_tidak_cocok",
                "email_tidak_cocok"
            )
            val checks = report.getJSONObject("checks")
            assertEquals(expected.size, checks.length())
            for (label in expected) {
                assertEquals(label, "PASS", checks.getString(label))
            }

            destination.writeText(report.toString(2), Charsets.UTF_8)
            Log.i("PILUN_ED25519", report.toString())
            println("PILUN_ED25519 " + report.toString())
        } catch (failure: Throwable) {
            val report = JSONObject()
                .put("status", "FAIL")
                .put("target_package", target.packageName)
                .put("exception", failure.javaClass.name)
                .put("message", failure.message ?: "")
            try {
                destination.writeText(report.toString(2), Charsets.UTF_8)
            } catch (writeFailure: Throwable) {
                failure.addSuppressed(writeFailure)
            }
            Log.e("PILUN_ED25519", report.toString(), failure)
            println("PILUN_ED25519 " + report.toString())
            throw failure
        }
    }
}
