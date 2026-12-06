package com.example.trackerv2.unified
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
class ManifestSummaryTest {
    @Test
    fun `summarizes human readable C2PA fields without deciding trust`() {
        val manifest = JSONObject(
            """{"active_manifest":"urn:c2pa:sample","claim_generator":"Tracker V2","title":"対象画像","assertions":[{"label":"c2pa.actions"},{"label":"c2pa.hash.data"}]}"""
        )
        val summary = ManifestSummaryParser.summarize(manifest)
        assertEquals("urn:c2pa:sample", summary.manifestId)
        assertEquals("Tracker V2", summary.generator)
        assertEquals("対象画像", summary.title)
        assertTrue(summary.assertionLabels.contains("c2pa.actions"))
        assertTrue(summary.assertionLabels.contains("c2pa.hash.data"))
    }
}
