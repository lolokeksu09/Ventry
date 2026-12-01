package dev.ventry.admin

import org.junit.Test
import org.junit.Assert.assertEquals

class SshProfileTest {
    private val key=("-----BEGIN RSA " + "PRIVATE KEY-----\n")+"A".repeat(1600)+("\n-----END RSA " + "PRIVATE KEY-----")
    private val pin="ecdsa-sha2-nistp256 "+"A".repeat(100)
    @Test fun dedicatedAccountAndOrigin() {
        val p=SshProfile("example.com",pin,key)
        assertEquals("example.com",p.host)
        assertEquals("ventry-tunnel",SshProfile.USER)
        assertEquals("https://127.0.0.1:18443",SshProfile.ORIGIN)
    }
    @Test(expected=IllegalArgumentException::class) fun rejectsHostWithPort(){SshProfile("example.com:22",pin,key)}
    @Test(expected=IllegalArgumentException::class) fun rejectsUnpinnedHost(){SshProfile("example.com","*",key)}
    @Test(expected=IllegalArgumentException::class) fun rejectsWrongKeyFormat(){SshProfile("example.com",pin,"not a key")}
}
