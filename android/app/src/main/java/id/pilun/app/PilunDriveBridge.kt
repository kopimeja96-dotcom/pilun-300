package id.pilun.app

import java.util.concurrent.locks.ReentrantReadWriteLock

object PilunDriveBridge {
    private val gerbang = ReentrantReadWriteLock(true)

    private class Binding(
        val brankas: BrankasKredensial,
        val rootId: String,
        val tokens: DriveTokenProvider,
        val reader: PilunDriveReader
    )

    private var binding: Binding? = null

    // Dipanggil dari wiring aplikasi sebelum mesin Python memakai drive_baca.
    // Tidak ada argumen URL, CA, hostname verifier, atau transport di API produksi.
    @JvmStatic
    fun pasang(brankas: BrankasKredensial, rootFolderId: String) {
        pasangInternal(brankas, rootFolderId, { DriveTokenProvider(it) }, { DriveReadHttp(it) })
    }

    // Seam internal untuk wiring fixture instrumentasi. Implementasi transport
    // lokal beserta CA/cert-nya hanya berada di source set tes/debug.
    internal fun pasangInternal(
        brankas: BrankasKredensial,
        rootFolderId: String,
        pembuatToken: (ServiceAccountJwt) -> DriveTokenProvider,
        pembuatHttp: (DriveTokenProvider) -> DriveReadHttp
    ) {
        val lock = gerbang.writeLock()
        lock.lock()
        try {
            val old = binding
            if (old != null) {
                check(old.brankas === brankas && old.rootId == rootFolderId) {
                    "Binding Drive sudah terpasang dengan konfigurasi berbeda"
                }
                return
            }
            val tokens = pembuatToken(ServiceAccountJwt(brankas))
            val reader = PilunDriveReader(rootFolderId, pembuatHttp(tokens))
            binding = Binding(brankas, rootFolderId, tokens, reader)
        } finally {
            lock.unlock()
        }
    }

    // Panggil dari thread pekerja. Blok hanya melakukan perubahan brankas;
    // jangan memanggil Python/reader atau menunggu thread UI dari dalam blok.
    internal fun <T> ubahKredensial(perubahan: () -> T): T {
        val lock = gerbang.writeLock()
        lock.lock()
        try {
            return perubahan()
        } finally {
            try {
                binding?.tokens?.batalkanSemua()
            } finally {
                lock.unlock()
            }
        }
    }

    @JvmStatic
    fun daftar(rel: String): DriveBridgeResult =
        baca { DriveBridgeResult.daftar(it.daftar(rel)) }

    @JvmStatic
    fun bacaBytes(rel: String): DriveBridgeResult =
        baca { DriveBridgeResult.berkas(it.bacaBytes(rel)) }

    private fun baca(block: (PilunDriveReader) -> DriveBridgeResult): DriveBridgeResult {
        val lock = gerbang.readLock()
        // Jangan menahan request Python tanpa batas saat provisioning berlangsung.
        if (!lock.tryLock())
            return DriveBridgeResult.gagal(DriveErrorCode.LAYANAN_SEMENTARA)
        return try {
            val b = binding ?: return DriveBridgeResult.gagal(DriveErrorCode.ROOT_TIDAK_TERSEDIA)
            block(b.reader)
        } catch (e: DriveFailure) {
            DriveBridgeResult.gagal(e.kode)
        } finally {
            lock.unlock()
        }
    }
}
