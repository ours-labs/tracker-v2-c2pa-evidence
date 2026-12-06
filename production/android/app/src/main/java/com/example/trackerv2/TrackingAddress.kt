package com.example.trackerv2.unified
import java.net.InetAddress
import java.net.URI

/** Limits cleartext tracking access to mDNS, private LAN, loopback, or Tailscale ranges. */
object TrackingAddress {
    // Replace this example private-LAN address in the app's settings before connecting.
    const val DEFAULT = "http://192.168.1.50:8088"
    fun normalize(value: String): String {
        val trimmed = value.trim().trimEnd('/').ifBlank { DEFAULT }
        val candidate = if (trimmed.contains("://")) trimmed else "http://$trimmed"
        val uri = URI(candidate)
        require(uri.scheme == "http" && uri.userInfo == null && !uri.host.isNullOrBlank()) {
            "追跡先はHTTPのPiアドレスを指定してください"
        }
        require(uri.port == -1 || uri.port == 8088) { "追跡先ポートは8088にしてください" }
        require(isAllowedHost(uri.host)) { "LAN、.local、またはTailscaleのPiだけ指定できます" }
        return uri.toString()
    }
    fun sameOrigin(base: String, destination: String): Boolean = try {
        val a = URI(normalize(base))
        val b = URI(destination)
        a.scheme.equals(b.scheme, true) && a.host.equals(b.host, true) && effectivePort(a) == effectivePort(b)
    } catch (_: Exception) { false }
    private fun effectivePort(uri: URI) = if (uri.port == -1) 80 else uri.port
    private fun isAllowedHost(host: String): Boolean {
        val lower = host.lowercase()
        if (lower == "localhost" || lower.endsWith(".local")) return true
        val bytes = try { InetAddress.getByName(host).address } catch (_: Exception) { return false }
        if (bytes.size != 4) return false
        val first = bytes[0].toInt() and 0xff
        val second = bytes[1].toInt() and 0xff
        return first == 10 || first == 127 ||
            (first == 172 && second in 16..31) ||
            (first == 192 && second == 168) ||
            (first == 100 && second in 64..127) // 100.64.0.0/10 Tailscale CGNAT
    }
}
