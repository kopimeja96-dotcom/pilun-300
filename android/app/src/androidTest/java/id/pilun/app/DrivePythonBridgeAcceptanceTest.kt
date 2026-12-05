package id.pilun.app

import androidx.test.ext.junit.runners.AndroidJUnit4
import com.chaquo.python.Python
import com.chaquo.python.android.AndroidPlatform
import org.junit.Assert.assertEquals
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class DrivePythonBridgeAcceptanceTest {
    @Test fun pythonSampaiHttpsLaluOffline() {
        val f = DriveFixture()
        f.impor()
        f.pasang()
        if (!Python.isStarted()) Python.start(AndroidPlatform(f.ctx))
        val py = Python.getInstance()
        val builtins = py.getBuiltins()
        val ns = builtins.callAttr("dict")
        fun run(code: String) { builtins.callAttr("exec", code.trimIndent(), ns) }

        ns.asMap()[com.chaquo.python.PyObject.fromJava("expected")] =
            com.chaquo.python.PyObject.fromJava(f.expectedDocHash())
        run("""
            import sys, hashlib
            import drive_baca as d
            assert sys.version_info[:2] == (3, 11)
            assert sorted(x["nama"] for x in d.daftar("perkara")) == ["CI-001", "CI-002"]
            assert d.daftar("perkara/CI-001") == []
            assert hashlib.sha256(d.baca_bytes("template/contoh.docx")).hexdigest() == expected
            assert d.baca_json("config.json") == {"versi": 1, "uji": True}
            assert d.baca_bytes("data lama/Arsip 'A.bin") == bytes([0,128,255,67,73])
        """)
        f.putusServer()
        run("""
            try:
                d.baca_json("config.json")
            except d.GalatSementara as exc:
                assert exc.dapat_dicoba_ulang
                outcome = exc.kode
            else:
                outcome = "HASIL_LAMA"
        """)
        assertEquals("JARINGAN_TIDAK_TERSEDIA",
            ns.asMap()[com.chaquo.python.PyObject.fromJava("outcome")].toString())
    }
}
