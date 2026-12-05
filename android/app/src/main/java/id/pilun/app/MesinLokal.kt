package id.pilun.app

import android.content.Context
import com.chaquo.python.PyObject
import com.chaquo.python.Python
import com.chaquo.python.android.AndroidPlatform

internal class InfoMesin(
    val asal: String,
    val penanda: String,
    private val rahasia: String
) {
    val urlBukti: String get() = "$asal/bukti"

    fun headerBukti(): Map<String, String> =
        mapOf("Authorization" to "Bearer $rahasia")
}

internal object MesinLokal {
    private var mesin: PyObject? = null
    private var aktif: InfoMesin? = null

    @Synchronized
    fun mulai(context: Context): InfoMesin {
        aktif?.let { return it }

        if (!Python.isStarted()) {
            Python.start(AndroidPlatform(context.applicationContext))
        }
        val python = Python.getInstance()
        val pemilik = mesin ?: python.getModule("pilun_android_mesin")
            .callAttr("MesinLokal").also { mesin = it }

        val nilai = pemilik.callAttr("mulai").asMap()
        fun teks(kunci: String): String =
            requireNotNull(nilai[PyObject.fromJava(kunci)]) {
                "Jawaban mesin tidak memiliki field $kunci"
            }.toJava(String::class.java)

        val info = InfoMesin(teks("asal"), teks("penanda"), teks("rahasia"))
        aktif = info
        return info
    }

    @Synchronized
    fun henti() {
        mesin?.callAttr("henti")
        aktif = null
    }
}
