package com.example.trackerv2.unified
import java.net.URI

/** HTTPS evidence endpoint validation. Private Pi HTTP URLs are intentionally not accepted here. */
object ServerAddress {
    // `.invalid` is reserved for documentation and cannot accidentally target a real server.
    const val DEFAULT = "https://evidence.example.invalid"
    fun normalize(value: String): String {
        val trimmed = value.trim().trimEnd('/')
        if (trimmed.isBlank()) return DEFAULT
        require(!trimmed.startsWith("http://", ignoreCase = true)) {
            "HTTPは許可されません。HTTPSを指定してください"
        }
        val candidate = if (trimmed.startsWith("https://")) trimmed else "https://$trimmed"
        val uri = URI(candidate)
        require(uri.scheme == "https" && !uri.host.isNullOrBlank() && uri.userInfo == null) {
            "HTTPSの有効な証拠サーバURLを指定してください"
        }
        return uri.toString()
    }
}
