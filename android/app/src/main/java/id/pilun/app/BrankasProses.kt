package id.pilun.app

import android.content.Context
import java.io.File

/** Satu instance untuk UI provisioning dan backend Drive dalam proses ini. */
internal object BrankasProses {
    private var instance: BrankasKredensial? = null

    @Synchronized
    fun ambil(context: Context): BrankasKredensial {
        instance?.let { return it }
        val app = context.applicationContext
        return BrankasKredensial(File(app.noBackupFilesDir, "kredensial"))
            .also { instance = it }
    }
}
