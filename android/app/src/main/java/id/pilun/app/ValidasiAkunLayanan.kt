package id.pilun.app

import java.nio.ByteBuffer
import java.nio.charset.CodingErrorAction
import java.security.KeyFactory
import java.security.interfaces.RSAPrivateKey
import java.security.spec.PKCS8EncodedKeySpec
import java.util.Base64

/**
 * Validasi dokumen JSON akun layanan Google (Fitur 4, irisan 1).
 * JVM murni: tanpa android.jar dan tanpa pustaka JSON luar.
 * Mengembalikan JSON asli apa adanya bila sah; tidak menulis apa pun.
 */
object ValidasiAkunLayanan {

    const val BATAS_UKURAN_BYTES = 64 * 1024
    const val TOKEN_URI_WAJIB = "https://oauth2.googleapis.com/token"

    enum class AlasanTolak {
        TERLALU_BESAR, BUKAN_JSON, BUKAN_OBJEK, ANGGOTA_DUPLIKAT,
        TIPE_SALAH, FIELD_KURANG, TOKEN_URI_SALAH, KUNCI_PRIVAT_TIDAK_SAH,
    }

    sealed class Hasil {
        class Sah(val jsonAsli: ByteArray, val clientEmail: String) : Hasil()
        class Tolak(val alasan: AlasanTolak) : Hasil()
    }

    private val FIELD_WAJIB = listOf(
        "type", "project_id", "private_key_id", "private_key", "client_email", "token_uri",
    )

    fun validasi(bytes: ByteArray): Hasil {
        if (bytes.size > BATAS_UKURAN_BYTES) return Hasil.Tolak(AlasanTolak.TERLALU_BESAR)
        val teks = dekodeUtf8(bytes) ?: return Hasil.Tolak(AlasanTolak.BUKAN_JSON)
        val nilai = try {
            ParserJson(teks).parseDokumen()
        } catch (e: DuplikatException) {
            return Hasil.Tolak(AlasanTolak.ANGGOTA_DUPLIKAT)
        } catch (e: ParseException) {
            return Hasil.Tolak(AlasanTolak.BUKAN_JSON)
        }
        if (nilai !is Nilai.Obj) return Hasil.Tolak(AlasanTolak.BUKAN_OBJEK)

        val bidang = nilai.anggota.toMap()
        for (nama in FIELD_WAJIB) {
            val isi = (bidang[nama] as? Nilai.Str)?.isi
            if (isi.isNullOrBlank()) return Hasil.Tolak(AlasanTolak.FIELD_KURANG)
        }
        if ((bidang.getValue("type") as Nilai.Str).isi != "service_account") {
            return Hasil.Tolak(AlasanTolak.TIPE_SALAH)
        }
        if ((bidang.getValue("token_uri") as Nilai.Str).isi != TOKEN_URI_WAJIB) {
            return Hasil.Tolak(AlasanTolak.TOKEN_URI_SALAH)
        }
        val pem = (bidang.getValue("private_key") as Nilai.Str).isi
        if (!kunciRsaPkcs8Sah(pem)) return Hasil.Tolak(AlasanTolak.KUNCI_PRIVAT_TIDAK_SAH)
        val email = (bidang.getValue("client_email") as Nilai.Str).isi
        return Hasil.Sah(bytes, email)
    }

    private fun dekodeUtf8(bytes: ByteArray): String? = try {
        Charsets.UTF_8.newDecoder()
            .onMalformedInput(CodingErrorAction.REPORT)
            .onUnmappableCharacter(CodingErrorAction.REPORT)
            .decode(ByteBuffer.wrap(bytes)).toString()
    } catch (e: Exception) {
        null
    }

    /** Parse PEM "BEGIN PRIVATE KEY" sebagai PKCS#8 RSA sungguhan, bukan cek header. */
    private fun kunciRsaPkcs8Sah(pem: String): Boolean {
        val awal = pem.indexOf("-----BEGIN PRIVATE KEY-----")
        val akhir = pem.indexOf("-----END PRIVATE KEY-----")
        if (awal < 0 || akhir <= awal) return false
        val tubuh = pem.substring(awal + "-----BEGIN PRIVATE KEY-----".length, akhir)
            .filterNot { it.isWhitespace() }
        val der = try {
            Base64.getDecoder().decode(tubuh)
        } catch (e: IllegalArgumentException) {
            return false
        }
        return try {
            val kunci = KeyFactory.getInstance("RSA")
                .generatePrivate(PKCS8EncodedKeySpec(der))
            kunci is RSAPrivateKey
        } catch (e: Exception) {
            false
        }
    }

    private class ParseException : Exception()
    private class DuplikatException : Exception()

    private sealed class Nilai {
        class Obj(val anggota: List<Pair<String, Nilai>>) : Nilai()
        class Arr(val isi: List<Nilai>) : Nilai()
        class Str(val isi: String) : Nilai()
        object Lain : Nilai()
    }

    /** Parser JSON ketat: menolak duplikat anggota objek dan sisa teks di akhir. */
    private class ParserJson(private val teks: String) {
        private var i = 0

        fun parseDokumen(): Nilai {
            val nilai = parseNilai()
            lewatiSpasi()
            if (i != teks.length) throw ParseException()
            return nilai
        }

        private fun lewatiSpasi() {
            while (i < teks.length && teks[i] in " \t\n\r") i++
        }

        private fun parseNilai(): Nilai {
            lewatiSpasi()
            if (i >= teks.length) throw ParseException()
            return when (teks[i]) {
                '{' -> parseObjek()
                '[' -> parseArray()
                '"' -> Nilai.Str(parseString())
                't' -> { parseLiteral("true"); Nilai.Lain }
                'f' -> { parseLiteral("false"); Nilai.Lain }
                'n' -> { parseLiteral("null"); Nilai.Lain }
                else -> { parseAngka(); Nilai.Lain }
            }
        }

        private fun parseObjek(): Nilai.Obj {
            i++ // '{'
            val anggota = mutableListOf<Pair<String, Nilai>>()
            val sudahAda = HashSet<String>()
            lewatiSpasi()
            if (i < teks.length && teks[i] == '}') { i++; return Nilai.Obj(anggota) }
            while (true) {
                lewatiSpasi()
                if (i >= teks.length || teks[i] != '"') throw ParseException()
                val nama = parseString()
                if (!sudahAda.add(nama)) throw DuplikatException()
                lewatiSpasi()
                if (i >= teks.length || teks[i] != ':') throw ParseException()
                i++
                anggota.add(nama to parseNilai())
                lewatiSpasi()
                if (i >= teks.length) throw ParseException()
                when (teks[i]) {
                    ',' -> i++
                    '}' -> { i++; return Nilai.Obj(anggota) }
                    else -> throw ParseException()
                }
            }
        }

        private fun parseArray(): Nilai.Arr {
            i++ // '['
            val isi = mutableListOf<Nilai>()
            lewatiSpasi()
            if (i < teks.length && teks[i] == ']') { i++; return Nilai.Arr(isi) }
            while (true) {
                isi.add(parseNilai())
                lewatiSpasi()
                if (i >= teks.length) throw ParseException()
                when (teks[i]) {
                    ',' -> i++
                    ']' -> { i++; return Nilai.Arr(isi) }
                    else -> throw ParseException()
                }
            }
        }

        private fun parseString(): String {
            i++ // '"' pembuka
            val hasil = StringBuilder()
            while (true) {
                if (i >= teks.length) throw ParseException()
                val c = teks[i]
                when {
                    c == '"' -> { i++; return hasil.toString() }
                    c == '\\' -> {
                        i++
                        if (i >= teks.length) throw ParseException()
                        when (teks[i]) {
                            '"' -> hasil.append('"')
                            '\\' -> hasil.append('\\')
                            '/' -> hasil.append('/')
                            'b' -> hasil.append('\b')
                            'f' -> hasil.append('\u000C')
                            'n' -> hasil.append('\n')
                            'r' -> hasil.append('\r')
                            't' -> hasil.append('\t')
                            'u' -> {
                                if (i + 4 >= teks.length) throw ParseException()
                                val hex = teks.substring(i + 1, i + 5)
                                val kode = hex.toIntOrNull(16) ?: throw ParseException()
                                hasil.append(kode.toChar())
                                i += 4
                            }
                            else -> throw ParseException()
                        }
                        i++
                    }
                    c < ' ' -> throw ParseException()
                    else -> { hasil.append(c); i++ }
                }
            }
        }

        private fun parseLiteral(kata: String) {
            if (!teks.regionMatches(i, kata, 0, kata.length)) throw ParseException()
            i += kata.length
        }

        private fun parseAngka() {
            val pola = Regex("-?(0|[1-9]\\d*)(\\.\\d+)?([eE][+-]?\\d+)?")
            val cocok = pola.find(teks, i)?.takeIf { it.range.first == i }
                ?: throw ParseException()
            i = cocok.range.last + 1
        }
    }
}
