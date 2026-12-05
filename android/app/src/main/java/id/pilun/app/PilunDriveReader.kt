package id.pilun.app

import org.json.JSONException
import org.json.JSONObject

internal class PilunDriveReader(
    private val rootFolderId: String,
    private val http: DriveReadHttp
) {
    private class Node(
        val id: String, val entry: DriveEntry, val driveId: String?
    )

    companion object {
        private val ID = Regex("[A-Za-z0-9_-]{1,256}")
        private const val FOLDER = "application/vnd.google-apps.folder"
        private const val SHORTCUT = "application/vnd.google-apps.shortcut"
        private const val FIELDS = "id,name,mimeType,size,driveId,trashed"
        private const val PAGE = "nextPageToken,incompleteSearch,files($FIELDS)"
    }

    init {
        // "root" adalah alias My Drive, bukan ID folder PILUN terkonfigurasi.
        require(ID.matches(rootFolderId) && rootFolderId != "root") {
            "rootFolderId PILUN tidak sah"
        }
    }

    fun daftar(rel: String): List<DriveEntry> {
        val parts = komponen(rel)
        return http.operasi { op ->
            val root = root(op)
            val parent = resolve(op, root, parts)
            pastikanFolder(parent)
            val result = ArrayList<DriveEntry>()
            anak(op, parent, root.driveId, null) { result.add(it.entry) }
            result
        }
    }

    fun bacaBytes(rel: String): ByteArray {
        val parts = komponen(rel)
        if (parts.isEmpty()) driveFail(DriveErrorCode.JALUR_TIDAK_SAH)
        return http.operasi { op ->
            val root = root(op)
            val file = resolve(op, root, parts)
            if (file.entry.jenis != DriveEntryKind.BERKAS)
                driveFail(DriveErrorCode.TIPE_TIDAK_DIDUKUNG)
            val limit = DriveReadLimits.MAX_FILE_BYTES
            if ((file.entry.ukuran ?: 0L) > limit)
                driveFail(DriveErrorCode.MELEBIHI_BATAS)
            http.get(op, file.id, mapOf("alt" to "media", "supportsAllDrives" to "true"), limit)
        }
    }

    private fun komponen(rel: String): List<String> {
        if (rel.isEmpty()) return emptyList()
        if (rel.length > 4096 || '\\' in rel || rel.any { it.code < 32 } ||
            Regex("^[A-Za-z]:").containsMatchIn(rel)) driveFail(DriveErrorCode.JALUR_TIDAK_SAH)
        val parts = rel.split('/')
        if (parts.size > DriveReadLimits.MAX_PATH_SEGMENTS ||
            parts.any { it.isEmpty() || it == "." || it == ".." })
            driveFail(DriveErrorCode.JALUR_TIDAK_SAH)
        return parts
    }

    private fun root(op: DriveReadHttp.Operasi): Node {
        val raw = try {
            http.get(op, rootFolderId, mapOf("fields" to FIELDS, "supportsAllDrives" to "true"),
                DriveReadLimits.MAX_LIST_PAGE_BYTES)
        } catch (e: DriveFailure) {
            if (e.kode == DriveErrorCode.TIDAK_DITEMUKAN)
                driveFail(DriveErrorCode.ROOT_TIDAK_TERSEDIA)
            throw e
        }
        val obj = parse(raw)
        if (obj.opt("trashed") == true) driveFail(DriveErrorCode.ROOT_TIDAK_TERSEDIA)
        val node = node(obj)
        if (node.id != rootFolderId || node.entry.jenis != DriveEntryKind.FOLDER)
            driveFail(DriveErrorCode.ROOT_TIDAK_TERSEDIA)
        return node
    }

    private fun resolve(op: DriveReadHttp.Operasi, root: Node, parts: List<String>): Node {
        var current = root
        for (part in parts) {
            pastikanFolder(current)
            var hit: Node? = null
            anak(op, current, root.driveId, part) {
                if (it.entry.nama == part) {
                    if (hit != null) driveFail(DriveErrorCode.NAMA_AMBIGU)
                    hit = it
                }
            }
            current = hit ?: driveFail(DriveErrorCode.TIDAK_DITEMUKAN)
        }
        return current
    }

    private fun pastikanFolder(n: Node) {
        if (n.entry.jenis != DriveEntryKind.FOLDER)
            driveFail(DriveErrorCode.TIPE_TIDAK_DIDUKUNG)
    }

    // Escaping literal Drive q berbeda dari encoding parameter URL di DriveReadHttp.
    private fun literal(s: String) = "'" + s.replace("\\", "\\\\").replace("'", "\\'") + "'"

    private fun anak(
        op: DriveReadHttp.Operasi, parent: Node, driveId: String?,
        nama: String?, visit: (Node) -> Unit
    ) {
        var q = "${literal(parent.id)} in parents and trashed = false"
        if (nama != null) q += " and name = ${literal(nama)}"
        val args = mutableMapOf(
            "q" to q, "fields" to PAGE, "pageSize" to "100",
            "spaces" to "drive", "supportsAllDrives" to "true",
            "includeItemsFromAllDrives" to "true",
            "corpora" to if (driveId == null) "user" else "drive"
        )
        if (driveId != null) args["driveId"] = driveId
        val tokens = HashSet<String>()
        val ids = HashSet<String>()
        while (true) {
            val obj = parse(http.get(op, null, args, DriveReadLimits.MAX_LIST_PAGE_BYTES))
            when (obj.opt("incompleteSearch")) {
                true -> driveFail(DriveErrorCode.LAYANAN_SEMENTARA)
                null, false -> Unit
                else -> invalid()
            }
            val files = obj.optJSONArray("files") ?: invalid()
            for (i in 0 until files.length()) {
                op.sisa()
                val n = node(files.optJSONObject(i) ?: invalid())
                // ID berulang antarhalaman bukan dua anak berbeda; hasil tidak stabil.
                if (!ids.add(n.id)) driveFail(DriveErrorCode.LAYANAN_SEMENTARA)
                if (ids.size > DriveReadLimits.MAX_LIST_ENTRIES)
                    driveFail(DriveErrorCode.MELEBIHI_BATAS)
                visit(n)
            }
            if (!obj.has("nextPageToken")) return
            val next = obj.opt("nextPageToken") as? String ?: invalid()
            if (next.isEmpty() || next.length > 4096 || !tokens.add(next)) invalid()
            if (tokens.size > 512) driveFail(DriveErrorCode.MELEBIHI_BATAS)
            args["pageToken"] = next
        }
    }

    private fun node(o: JSONObject): Node {
        val id = o.opt("id") as? String ?: invalid()
        val name = o.opt("name") as? String ?: invalid()
        val mime = o.opt("mimeType") as? String ?: invalid()
        if (!ID.matches(id) || name.isEmpty() || mime.isEmpty()) invalid()
        if (o.has("trashed") && o.opt("trashed") != false) invalid()
        val driveId = if (o.has("driveId")) o.opt("driveId") as? String ?: invalid() else null
        if (driveId != null && !ID.matches(driveId)) invalid()
        val size = if (o.has("size")) {
            o.opt("size").toString().toLongOrNull()?.takeIf { it >= 0 } ?: invalid()
        } else null
        val kind = when {
            mime == FOLDER -> DriveEntryKind.FOLDER
            mime == SHORTCUT -> DriveEntryKind.SHORTCUT
            mime.startsWith("application/vnd.google-apps.") -> DriveEntryKind.GOOGLE_NATIVE
            else -> DriveEntryKind.BERKAS
        }
        return Node(id, DriveEntry(name, kind, mime, size), driveId)
    }

    private fun parse(bytes: ByteArray): JSONObject = try {
        JSONObject(String(bytes, Charsets.UTF_8))
    } catch (_: JSONException) { invalid() }

    private fun invalid(): Nothing = driveFail(DriveErrorCode.RESPONS_TIDAK_SAH)
}
