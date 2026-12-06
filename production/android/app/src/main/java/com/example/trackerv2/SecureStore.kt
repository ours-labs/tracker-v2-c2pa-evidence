package com.example.trackerv2.unified
import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import java.nio.ByteBuffer
import java.security.KeyStore
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec
data class ViewerSettings(
    val trackingUrl: String = TrackingAddress.DEFAULT,
    val baseUrl: String = "",
    val viewerToken: String = "",
    val cloudflareClientId: String = "",
    val cloudflareClientSecret: String = "",
) {
    fun ready() = baseUrl.isNotBlank() && viewerToken.isNotBlank() &&
        cloudflareClientId.isNotBlank() && cloudflareClientSecret.isNotBlank()
}

/** Keystore-backed storage; tokens never enter backups, logs, intents, or the APK. */
class SecureStore(context: Context) {
    private val preferences = context.getSharedPreferences("evidence_viewer_secure", Context.MODE_PRIVATE)
    private val alias = "tracker_v2_evidence_viewer_key"
    fun load(): ViewerSettings = ViewerSettings(
        trackingUrl = decrypt(preferences.getString("tracking_url", null)).ifBlank { TrackingAddress.DEFAULT },
        baseUrl = decrypt(preferences.getString("base_url", null)),
        viewerToken = decrypt(preferences.getString("viewer_token", null)),
        cloudflareClientId = decrypt(preferences.getString("cf_client_id", null)),
        cloudflareClientSecret = decrypt(preferences.getString("cf_client_secret", null)),
    )
    fun save(value: ViewerSettings) {
        val normalUrl = ServerAddress.normalize(value.baseUrl)
        preferences.edit()
            .putString("tracking_url", encrypt(TrackingAddress.normalize(value.trackingUrl)))
            .putString("base_url", encrypt(normalUrl))
            .putString("viewer_token", encrypt(value.viewerToken.trim()))
            .putString("cf_client_id", encrypt(value.cloudflareClientId.trim()))
            .putString("cf_client_secret", encrypt(value.cloudflareClientSecret.trim()))
            .apply()
    }
    fun clear() = preferences.edit().clear().apply()
    private fun key(): SecretKey {
        val store = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        (store.getKey(alias, null) as? SecretKey)?.let { return it }
        val generator = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore")
        generator.init(KeyGenParameterSpec.Builder(alias,
            KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
            .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
            .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
            .setUserAuthenticationRequired(false)
            .build())
        return generator.generateKey()
    }
    private fun encrypt(value: String): String {
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.ENCRYPT_MODE, key())
        val encrypted = cipher.doFinal(value.toByteArray(Charsets.UTF_8))
        val packed = ByteBuffer.allocate(1 + cipher.iv.size + encrypted.size)
            .put(cipher.iv.size.toByte()).put(cipher.iv).put(encrypted).array()
        return Base64.encodeToString(packed, Base64.NO_WRAP)
    }
    private fun decrypt(value: String?): String {
        if (value.isNullOrBlank()) return ""
        return try {
            val packed = ByteBuffer.wrap(Base64.decode(value, Base64.NO_WRAP))
            val ivLength = packed.get().toInt() and 0xff
            if (ivLength !in 12..16 || packed.remaining() < ivLength + 1) return ""
            val iv = ByteArray(ivLength).also { packed.get(it) }
            val encrypted = ByteArray(packed.remaining()).also { packed.get(it) }
            val cipher = Cipher.getInstance("AES/GCM/NoPadding")
            cipher.init(Cipher.DECRYPT_MODE, key(), GCMParameterSpec(128, iv))
            String(cipher.doFinal(encrypted), Charsets.UTF_8)
        } catch (_: Exception) {
            "" // A key invalidated by a device security change is fail-closed.
        }
    }
}
