package id.pilun.app

enum class NetworkGateStatus {
    CHECKING, BLOCKED, OPEN
}

/** Model murni Kotlin; dapat diuji di JVM tanpa kelas Android. */
data class NetworkGateState(
    val status: NetworkGateStatus = NetworkGateStatus.CHECKING,
    val generation: Long = 0L
) {
    fun transitionTo(next: NetworkGateStatus): NetworkGateState {
        if (next == status) return this
        val invalidatesSession = status == NetworkGateStatus.OPEN
        return NetworkGateState(
            status = next,
            generation = if (invalidatesSession) generation + 1L else generation
        )
    }

    /** Token hanya dapat diambil dan digunakan selama sesi terbuka. */
    fun openToken(): Long? =
        if (status == NetworkGateStatus.OPEN) generation else null

    fun accepts(token: Long): Boolean =
        status == NetworkGateStatus.OPEN && generation == token

    companion object {
        /** Pemanggil sudah memastikan kapabilitas milik jaringan default. */
        fun fromCapabilities(
            internet: Boolean,
            validated: Boolean,
            captivePortal: Boolean
        ): NetworkGateStatus =
            if (internet && validated && !captivePortal) {
                NetworkGateStatus.OPEN
            } else {
                NetworkGateStatus.BLOCKED
            }
    }
}

/** Semua akses dilakukan di main thread. Satu sumber untuk satu controller. */
interface NetworkGateSource {
    val state: NetworkGateState

    fun start()

    fun reconcile()

    fun stop()
}
