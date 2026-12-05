package id.pilun.app

import android.util.Base64
import org.json.JSONObject
import java.security.KeyFactory
import java.security.Signature
import java.security.interfaces.RSAPrivateKey
import java.security.spec.PKCS8EncodedKeySpec

internal object DriveOAuth {
    const val TOKEN_URL = "https://oauth2.googleapis.com/token"
    const val SCOPE = "https://www.googleapis.com/auth/drive.readonly"
    const val GRANT = "urn:ietf:params:oauth:grant-type:jwt-bearer"
}

internal class ServiceAccountJwt(
    private val brankas: BrankasKredensial,
    private val epochSeconds: () -> Long = { System.currentTimeMillis() / 1000L }
) {
    fun pastikanTerpasang() {
        val status = try {
            brankas.status().name
        } catch (_: Exception) {
            driveFail(DriveErrorCode.KUNCI_RUSAK)
        }
        when (status) {
            "TERPASANG" -> Unit
            "BELUM_DIPASANG" -> driveFail(DriveErrorCode.KUNCI_BELUM_DIPASANG)
            else -> driveFail(DriveErrorCode.KUNCI_RUSAK)
        }
    }

    fun buat(): String {
        pastikanTerpasang()
        var assertion: String? = null
        try {
            brankas.pakaiJson { json: ByteArray ->
                assertion = tandaTangani(json)
            }
        } catch (e: DriveFailure) {
            throw e
        } catch (_: Exception) {
            // Jika kunci dihapus di antara status() dan pakaiJson(), bedakan.
            pastikanTerpasang()
            driveFail(DriveErrorCode.KUNCI_RUSAK)
        }
        return assertion ?: driveFail(DriveErrorCode.KUNCI_RUSAK)
    }

    private fun tandaTangani(raw: ByteArray): String {
        require(raw.size in 1..65_536)
        val obj = JSONObject(String(raw, Charsets.UTF_8))
        require(obj.opt("type") == "service_account")
        val email = obj.opt("client_email") as? String ?: error("email")
        require(email.length in 3..254 && '@' in email && email.none { it <= ' ' })
        val pem = obj.opt("private_key") as? String ?: error("key")
        val der = decodePem(pem)
        try {
            val key = KeyFactory.getInstance("RSA")
                .generatePrivate(PKCS8EncodedKeySpec(der)) as RSAPrivateKey
            require(key.modulus.bitLength() >= 2048)

            val header = JSONObject().put("alg", "RS256").put("typ", "JWT")
            val kid = obj.opt("private_key_id") as? String
            if (!kid.isNullOrBlank()) header.put("kid", kid)

            val now = epochSeconds()
            val claims = JSONObject()
                .put("iss", email)
                .put("scope", DriveOAuth.SCOPE)
                .put("aud", DriveOAuth.TOKEN_URL)
                .put("iat", now)
                .put("exp", now + 300L)
            val input = "${segment(header)}.${segment(claims)}"
            val signer = Signature.getInstance("SHA256withRSA")
            signer.initSign(key)
            signer.update(input.toByteArray(Charsets.US_ASCII))
            return "$input.${base64Url(signer.sign())}"
        } finally {
            der.fill(0)
        }
    }

    private fun decodePem(pem: String): ByteArray {
        val begin = "-----BEGIN PRIVATE KEY-----"
        val end = "-----END PRIVATE KEY-----"
        val text = pem.trim()
        require(text.startsWith(begin) && text.endsWith(end))
        val body = text.substring(begin.length, text.length - end.length)
            .filterNot { it == '\r' || it == '\n' }
        require(body.length in 1..32_768)
        // Decoder standar (API 26+) menolak karakter non-Base64.
        return java.util.Base64.getDecoder().decode(body)
    }

    private fun segment(obj: JSONObject): String =
        base64Url(obj.toString().toByteArray(Charsets.UTF_8))

    private fun base64Url(bytes: ByteArray): String =
        Base64.encodeToString(bytes, Base64.URL_SAFE or Base64.NO_WRAP or
            Base64.NO_PADDING)
}
