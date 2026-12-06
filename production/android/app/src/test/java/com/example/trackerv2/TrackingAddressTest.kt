package com.example.trackerv2.unified
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
class TrackingAddressTest {
    @Test fun acceptsTailscalePi() =
        assertEquals("http://100.64.0.1:8088", TrackingAddress.normalize("100.64.0.1:8088"))
    @Test fun acceptsMdnsPi() =
        assertEquals("http://tracker.local:8088", TrackingAddress.normalize("tracker.local:8088"))
    @Test(expected = IllegalArgumentException::class)
    fun rejectsPublicCleartextHost() { TrackingAddress.normalize("http://example.com:8088") }
    @Test fun checksSameOrigin() =
        assertTrue(TrackingAddress.sameOrigin("http://100.64.0.1:8088", "http://100.64.0.1:8088/api/status"))
}
