package id.pilun.app

import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import com.chaquo.python.Python
import com.chaquo.python.android.AndroidPlatform
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import java.io.File
import java.util.zip.ZipFile

@RunWith(AndroidJUnit4::class)
class DocxAndroidTest {
    @Test
    fun pythonMembuatDocxDiPenyimpananAplikasi() {
        val context = InstrumentationRegistry.getInstrumentation().targetContext
        val args = InstrumentationRegistry.getArguments()
        val penanda = args.getString("penanda")
            ?: error("Argumen instrumentasi penanda wajib ada")

        if (!Python.isStarted()) {
            Python.start(AndroidPlatform(context))
        }

        val berkas = File(context.filesDir, "bukti-fitur-3.docx")
        if (berkas.exists()) berkas.delete()

        val modul = Python.getInstance().getModule("pilun_android_docx")
        modul.callAttr("buat_bukti", berkas.absolutePath, penanda)

        assertTrue("Berkas DOCX tidak dibuat", berkas.isFile)
        assertTrue("Berkas DOCX kosong", berkas.length() > 0)

        ZipFile(berkas).use { zip ->
            val nama = zip.entries().asSequence().map { it.name }.toSet()
            assertTrue("word/document.xml tidak ada", "word/document.xml" in nama)
        }
    }
}
