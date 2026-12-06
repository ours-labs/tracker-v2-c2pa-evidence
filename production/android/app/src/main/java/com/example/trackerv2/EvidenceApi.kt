package com.example.trackerv2.unified
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import org.json.JSONArray
import org.json.JSONObject
import java.io.BufferedInputStream
import java.net.URL
import java.time.Instant
import javax.net.ssl.HttpsURLConnection
data class EvidenceItem(
    val uploadId: String,
    val receivedAt: Double,
    val deviceId: String,
    val eventType: String,
    val sha256: String,
    val sizeBytes: Long,
    val c2paState: String,
)
data class EvidencePage(val items: List<EvidenceItem>, val nextCursor: String?)
data class EvidenceDetail(val item: EvidenceItem, val metadata: JSONObject, val manifest: JSONObject,
                          val recordHash: String, val provenanceUrl: String)
data class Provenance(val ok: Boolean, val shaOk: Boolean, val trusted: Boolean,
                      val state: String, val verifiedAt: Double, val manifest: JSONObject)
class ApiException(message: String) : Exception(message)
class EvidenceApi(private val settings: ViewerSettings) {
    private val baseUrl = ServerAddress.normalize(settings.baseUrl)
    fun list(cursor: String? = null): EvidencePage {
        val suffix = if (cursor.isNullOrBlank()) "?limit=40" else "?limit=40&before=$cursor"
        val body = getText("/api/v1/viewer/evidence$suffix")
        val objectJson = JSONObject(body)
        val list = objectJson.optJSONArray("items") ?: JSONArray()
        return EvidencePage((0 until list.length()).map { parseItem(list.getJSONObject(it)) },
            objectJson.optString("next_cursor").ifBlank { null })
    }
    fun detail(uploadId: String): EvidenceDetail {
        val source = JSONObject(getText("/api/v1/viewer/evidence/$uploadId"))
        return EvidenceDetail(parseItem(source), source.optJSONObject("metadata") ?: JSONObject(),
            source.optJSONObject("manifest") ?: JSONObject(), source.optString("record_hash"),
            source.optString("provenance_url"))
    }
    fun provenance(uploadId: String): Provenance {
        val source = JSONObject(getText("/api/v1/viewer/evidence/$uploadId/provenance"))
        return Provenance(source.optBoolean("ok"), source.optBoolean("sha256_ok"),
            source.optBoolean("c2pa_trusted"), source.optString("c2pa_state"),
            source.optDouble("verified_at"), source.optJSONObject("manifest") ?: JSONObject())
    }
    fun image(uploadId: String): Bitmap {
        val connection = connection("/api/v1/viewer/evidence/$uploadId/image")
        try {
            if (connection.responseCode != 200) throw ApiException("画像を取得できません (${connection.responseCode})")
            return BufferedInputStream(connection.inputStream).use { stream ->
                BitmapFactory.decodeStream(stream) ?: throw ApiException("画像データを読み取れません")
            }
        } finally {
            connection.disconnect()
        }
    }
    private fun parseItem(json: JSONObject) = EvidenceItem(
        json.getString("upload_id"), json.getDouble("received_at"), json.getString("device_id"),
        json.optString("event_type", "unknown"), json.getString("sha256"), json.getLong("size_bytes"),
        json.getString("c2pa_state"),
    )
    private fun getText(path: String): String {
        val connection = connection(path)
        try {
            val status = connection.responseCode
            val stream = if (status in 200..299) connection.inputStream else connection.errorStream
            val body = stream?.bufferedReader(Charsets.UTF_8)?.use { it.readText() }.orEmpty()
            if (status !in 200..299) throw ApiException("サーバ応答: $status")
            return body
        } finally {
            connection.disconnect()
        }
    }
    private fun connection(path: String): HttpsURLConnection {
        val connection = (URL(baseUrl + path).openConnection() as HttpsURLConnection)
        connection.requestMethod = "GET"
        connection.connectTimeout = 12_000
        connection.readTimeout = 20_000
        connection.instanceFollowRedirects = false
        connection.setRequestProperty("Accept", "application/json")
        connection.setRequestProperty("Authorization", "Bearer ${settings.viewerToken}")
        connection.setRequestProperty("CF-Access-Client-Id", settings.cloudflareClientId)
        connection.setRequestProperty("CF-Access-Client-Secret", settings.cloudflareClientSecret)
        return connection
    }
}
fun formatTimestamp(seconds: Double): String = try {
    java.time.format.DateTimeFormatter.ofPattern("yyyy/MM/dd HH:mm:ss")
        .withZone(java.time.ZoneId.systemDefault()).format(Instant.ofEpochMilli((seconds * 1000).toLong()))
} catch (_: Exception) { "時刻不明" }
fun formatBytes(bytes: Long): String = when {
    bytes < 1024 -> "$bytes B"
    bytes < 1024 * 1024 -> "${bytes / 1024} KB"
    else -> String.format(java.util.Locale.US, "%.1f MB", bytes / (1024.0 * 1024.0))
}
