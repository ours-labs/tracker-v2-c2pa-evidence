package com.example.trackerv2.unified
import org.junit.Assert.assertEquals
import org.junit.Test
class ServerAddressTest {
    @Test
    fun addsHttpsScheme() {
        assertEquals("https://evidence.example.test", ServerAddress.normalize("evidence.example.test"))
    }
    @Test
    fun removesTrailingSlash() {
        assertEquals("https://example.test", ServerAddress.normalize("https://example.test/"))
    }
    @Test(expected = IllegalArgumentException::class)
    fun rejectsCleartextEndpoint() {
        ServerAddress.normalize("http://example.test")
    }
}
