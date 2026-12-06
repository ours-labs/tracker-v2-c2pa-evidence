package com.example.trackerv2.unified
import org.json.JSONArray
import org.json.JSONObject

/** A display-only summary. Trust is always determined by the verifier flags, never by these strings. */
data class ManifestSummary(
    val title: String?,
    val generator: String?,
    val manifestId: String?,
    val assertionLabels: List<String>,
)
object ManifestSummaryParser {
    private val titleKeys = listOf("title", "name")
    private val generatorKeys = listOf("claim_generator", "generator", "software_agent")
    private val manifestIdKeys = listOf("active_manifest", "instance_id", "manifest_id", "label")
    fun summarize(manifest: JSONObject): ManifestSummary = ManifestSummary(
        title = findString(manifest, titleKeys),
        generator = findString(manifest, generatorKeys),
        manifestId = findString(manifest, manifestIdKeys),
        assertionLabels = assertionLabels(manifest).distinct().take(12),
    )
    private fun findString(value: Any?, keys: List<String>, depth: Int = 0): String? {
        if (depth > 8 || value == null || value == JSONObject.NULL) return null
        return when (value) {
            is JSONObject -> {
                keys.firstNotNullOfOrNull { key ->
                    value.opt(key).let { item ->
                        (item as? String)?.trim()?.takeIf { it.isNotBlank() }
                    }
                } ?: value.keys().asSequence().mapNotNull { key ->
                val item = value.opt(key)
                findString(item, keys, depth + 1)
                }.firstOrNull()
            }
            is JSONArray -> (0 until value.length()).asSequence()
                .mapNotNull { findString(value.opt(it), keys, depth + 1) }.firstOrNull()
            else -> null
        }
    }
    private fun assertionLabels(value: Any?, depth: Int = 0): List<String> {
        if (depth > 8 || value == null || value == JSONObject.NULL) return emptyList()
        return when (value) {
            is JSONObject -> value.keys().asSequence().flatMap { key ->
                val item = value.opt(key)
                val here = if (key == "assertions") labels(item) else emptyList()
                (here + assertionLabels(item, depth + 1)).asSequence()
            }.toList()
            is JSONArray -> (0 until value.length()).flatMap { assertionLabels(value.opt(it), depth + 1) }
            else -> emptyList()
        }
    }
    private fun labels(value: Any?): List<String> = when (value) {
        is JSONArray -> (0 until value.length()).mapNotNull { labelOf(value.opt(it)) }
        is JSONObject -> value.keys().asSequence().mapNotNull { key ->
            labelOf(value.opt(key)) ?: key.takeIf { it.isNotBlank() }
        }.toList()
        else -> labelOf(value)?.let(::listOf) ?: emptyList()
    }
    private fun labelOf(value: Any?): String? = when (value) {
        is String -> value.takeIf { it.isNotBlank() }?.trim()
        is JSONObject -> sequenceOf("label", "url", "name").mapNotNull { key ->
            value.optString(key).takeIf { it.isNotBlank() }
        }.firstOrNull()
        else -> null
    }
}
