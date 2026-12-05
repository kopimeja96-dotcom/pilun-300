package id.pilun.app

import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import java.security.KeyStore
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey

/**
 * Kunci pembungkus AES-256 di Android Keystore (Fitur 4, irisan 2).
 * Dua jalur terpisah sesuai rencana: buat-saat-impor dan ambil-saat-baca.
 * Jalur baca TIDAK PERNAH membuat alias pengganti.
 */
object KunciPembungkusAndroid {

    const val ALIAS = "pilun.provisioning.aes.v1"

    private fun keyStore(): KeyStore =
        KeyStore.getInstance("AndroidKeyStore").apply { load(null) }

    /** Jalur impor: pakai kunci yang ada, atau buat baru di Keystore. */
    fun ambilAtauBuatKunci(): SecretKey {
        val ks = keyStore()
        (ks.getEntry(ALIAS, null) as? KeyStore.SecretKeyEntry)?.let { return it.secretKey }
        val generator = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore")
        val spec = KeyGenParameterSpec.Builder(
            ALIAS,
            KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT,
        )
            .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
            .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
            .setKeySize(256)
            .build()
        generator.init(spec)
        return generator.generateKey()
    }

    /** Jalur baca: null bila alias tidak ada; tidak membuat apa pun. */
    fun ambilKunciBaca(): SecretKey? {
        val ks = keyStore()
        if (!ks.containsAlias(ALIAS)) return null
        return (ks.getEntry(ALIAS, null) as? KeyStore.SecretKeyEntry)?.secretKey
    }
}
