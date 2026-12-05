package id.pilun.app

import java.security.KeyPairGenerator
import java.util.Base64
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * Irisan 1 Fitur 4: kontrak ValidasiAkunLayanan (JVM murni, tanpa android.jar).
 * Fixture RSA dibuat saat runtime tes; tidak ada materi kunci di repo.
 */
class ValidasiAkunLayananTest {

    private fun pemPkcs8(algoritma: String): String {
        val generator = KeyPairGenerator.getInstance(algoritma)
        if (algoritma == "RSA") generator.initialize(2048) else generator.initialize(256)
        val der = generator.generateKeyPair().private.encoded
        val b64 = Base64.getMimeEncoder(64, "\n".toByteArray()).encodeToString(der)
        return "-----BEGIN PRIVATE KEY-----\n$b64\n-----END PRIVATE KEY-----\n"
    }

    private fun lolosJson(teks: String): String = buildString {
        for (c in teks) when (c) {
            '"' -> append("\\\"")
            '\\' -> append("\\\\")
            '\n' -> append("\\n")
            '\r' -> append("\\r")
            '\t' -> append("\\t")
            else -> append(c)
        }
    }

    private fun jsonEkspor(
        pem: String = pemPkcs8("RSA"),
        tipe: String = "service_account",
        tokenUri: String = "https://oauth2.googleapis.com/token",
        sertakanEmail: Boolean = true,
    ): String {
        val email = if (sertakanEmail) {
            "\"client_email\": \"fixture@pilun-300.iam.gserviceaccount.com\","
        } else ""
        return """
        {
          "type": "$tipe",
          "project_id": "pilun-300-fixture",
          "private_key_id": "0123456789abcdef0123456789abcdef01234567",
          "private_key": "${lolosJson(pem)}",
          $email
          "client_id": "123456789012345678901",
          "auth_uri": "https://accounts.google.com/o/oauth2/auth",
          "token_uri": "$tokenUri",
          "auth_provider_x509_cert_url": "https://www.googleapis.com/oauth2/v1/certs",
          "client_x509_cert_url": "https://www.googleapis.com/robot/v1/metadata/x509/fixture",
          "universe_domain": "googleapis.com"
        }
        """.trimIndent()
    }

    private fun alasan(bytes: ByteArray): ValidasiAkunLayanan.AlasanTolak {
        val hasil = ValidasiAkunLayanan.validasi(bytes)
        assertTrue("diharapkan Tolak, dapat: $hasil", hasil is ValidasiAkunLayanan.Hasil.Tolak)
        return (hasil as ValidasiAkunLayanan.Hasil.Tolak).alasan
    }

    @Test
    fun fixtureEksporSahDiterimaTermasukKolomTambahan() {
        val json = jsonEkspor()
        val hasil = ValidasiAkunLayanan.validasi(json.toByteArray(Charsets.UTF_8))
        assertTrue("diharapkan Sah, dapat: $hasil", hasil is ValidasiAkunLayanan.Hasil.Sah)
        val sah = hasil as ValidasiAkunLayanan.Hasil.Sah
        assertEquals(json, String(sah.jsonAsli, Charsets.UTF_8))
        assertEquals("fixture@pilun-300.iam.gserviceaccount.com", sah.clientEmail)
    }

    @Test
    fun tipeBukanServiceAccountDitolak() {
        val bytes = jsonEkspor(tipe = "authorized_user").toByteArray(Charsets.UTF_8)
        assertEquals(ValidasiAkunLayanan.AlasanTolak.TIPE_SALAH, alasan(bytes))
    }

    @Test
    fun fieldWajibHilangDitolak() {
        val bytes = jsonEkspor(sertakanEmail = false).toByteArray(Charsets.UTF_8)
        assertEquals(ValidasiAkunLayanan.AlasanTolak.FIELD_KURANG, alasan(bytes))
    }

    @Test
    fun anggotaDuplikatDitolak() {
        val mentah = """{"type": "service_account", "type": "service_account"}"""
        assertEquals(
            ValidasiAkunLayanan.AlasanTolak.ANGGOTA_DUPLIKAT,
            alasan(mentah.toByteArray(Charsets.UTF_8)),
        )
    }

    @Test
    fun tokenUriLainDitolak() {
        val bytes = jsonEkspor(tokenUri = "https://example.com/token").toByteArray(Charsets.UTF_8)
        assertEquals(ValidasiAkunLayanan.AlasanTolak.TOKEN_URI_SALAH, alasan(bytes))
    }

    @Test
    fun pemRusakDitolak() {
        val pem = "-----BEGIN PRIVATE KEY-----\n!!!bukan-base64!!!\n-----END PRIVATE KEY-----\n"
        val bytes = jsonEkspor(pem = pem).toByteArray(Charsets.UTF_8)
        assertEquals(ValidasiAkunLayanan.AlasanTolak.KUNCI_PRIVAT_TIDAK_SAH, alasan(bytes))
    }

    @Test
    fun kunciBukanRsaDitolak() {
        val bytes = jsonEkspor(pem = pemPkcs8("EC")).toByteArray(Charsets.UTF_8)
        assertEquals(ValidasiAkunLayanan.AlasanTolak.KUNCI_PRIVAT_TIDAK_SAH, alasan(bytes))
    }

    @Test
    fun bukanObjekJsonDitolak() {
        assertEquals(
            ValidasiAkunLayanan.AlasanTolak.BUKAN_OBJEK,
            alasan("[1, 2, 3]".toByteArray(Charsets.UTF_8)),
        )
    }

    @Test
    fun jsonRusakDitolak() {
        assertEquals(
            ValidasiAkunLayanan.AlasanTolak.BUKAN_JSON,
            alasan("{tidak sah".toByteArray(Charsets.UTF_8)),
        )
    }

    @Test
    fun melebihiBatasUkuranDitolak() {
        val jsonBesar = jsonEkspor().replace(
            "\"universe_domain\": \"googleapis.com\"",
            "\"universe_domain\": \"googleapis.com\", \"pad\": \"" + "x".repeat(70 * 1024) + "\"",
        )
        assertEquals(
            ValidasiAkunLayanan.AlasanTolak.TERLALU_BESAR,
            alasan(jsonBesar.toByteArray(Charsets.UTF_8)),
        )
    }
}
