package id.pilun.app

import android.content.Context
import android.net.ConnectivityManager
import android.net.Network
import android.net.NetworkCapabilities
import android.os.Handler
import android.os.Looper

internal class OrderedNetworkSource<C : Any>(
    private val checkThread: () -> Unit,
    private val makeCallback: (() -> Unit) -> C,
    private val register: (C) -> Unit,
    private val unregister: (C) -> Unit,
    private val post: (() -> Unit) -> Unit,
    private val snapshot: () -> NetworkGateStatus,
    private val changed: (NetworkGateState) -> Unit
) : NetworkGateSource {
    private class Registration<C>(val callback: C)

    private var active: Registration<C>? = null
    private var current = NetworkGateState()

    override val state: NetworkGateState
        get() {
            checkThread()
            return current
        }

    override fun start() {
        checkThread()
        if (active != null) {
            reconcile()
            return
        }

        // makeCallback membuat callback pasif; register baru mengaktifkannya.
        lateinit var fresh: Registration<C>
        fresh = Registration(makeCallback {
            post {
                if (active === fresh) reconcile()
            }
        })

        try {
            register(fresh.callback)
        } catch (_: RuntimeException) {
            publish(NetworkGateStatus.BLOCKED)
            return
        }
        active = fresh
        reconcile()
    }

    override fun reconcile() {
        checkThread()
        if (active == null) return
        val next = try {
            snapshot()
        } catch (_: SecurityException) {
            NetworkGateStatus.BLOCKED
        }
        publish(next)
    }

    override fun stop() {
        checkThread()
        val old = active
        active = null
        try {
            if (old != null) unregister(old.callback)
        } finally {
            publish(NetworkGateStatus.CHECKING)
        }
    }

    private fun publish(status: NetworkGateStatus) {
        val next = current.transitionTo(status)
        if (next == current) return
        current = next
        changed(next)
    }
}

class AndroidNetworkMonitor(
    context: Context,
    onStateChanged: (NetworkGateState) -> Unit
) : NetworkGateSource {
    private val cm = requireNotNull(
        context.applicationContext.getSystemService(ConnectivityManager::class.java)
    )
    private val main = Handler(Looper.getMainLooper())

    private val ordered = OrderedNetworkSource<ConnectivityManager.NetworkCallback>(
        checkThread = {
            check(Looper.myLooper() == main.looper) {
                "NetworkGateSource harus diakses dari main thread"
            }
        },
        makeCallback = { signal ->
            object : ConnectivityManager.NetworkCallback() {
                override fun onAvailable(network: Network) = signal()
                override fun onLost(network: Network) = signal()
                override fun onCapabilitiesChanged(
                    network: Network,
                    caps: NetworkCapabilities
                ) = signal()
            }
        },
        register = { cm.registerDefaultNetworkCallback(it, main) },
        unregister = { cm.unregisterNetworkCallback(it) },
        post = { task -> main.post { task() }; Unit },
        snapshot = ::snapshot,
        changed = onStateChanged
    )

    override val state: NetworkGateState get() = ordered.state
    override fun start() = ordered.start()
    override fun reconcile() = ordered.reconcile()
    override fun stop() = ordered.stop()

    private fun snapshot(): NetworkGateStatus {
        val network = cm.activeNetwork ?: return NetworkGateStatus.BLOCKED
        val caps = cm.getNetworkCapabilities(network)
            ?: return NetworkGateStatus.BLOCKED
        if (cm.activeNetwork != network) return NetworkGateStatus.BLOCKED
        return NetworkGateState.fromCapabilities(
            internet = caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET),
            validated = caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED),
            captivePortal = caps.hasCapability(
                NetworkCapabilities.NET_CAPABILITY_CAPTIVE_PORTAL
            )
        )
    }
}
