package dev.ventry.admin

import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import android.util.Base64
import org.junit.Test
import org.junit.Assert.*
import org.junit.runner.RunWith
import java.net.Socket
import java.net.InetSocketAddress
import java.net.ServerSocket

@RunWith(AndroidJUnit4::class)
class SshTransportIntegrationTest {
    private val args=InstrumentationRegistry.getArguments()
    private fun value(name:String)=String(Base64.decode(requireNotNull(args.getString(name)),Base64.DEFAULT),Charsets.UTF_8)
    private fun profile(pin:String)=SshProfile("127.0.0.1",value(pin).trim(),value("ssh_key"))
    private fun expectFailure(block:()->Unit){
        var rejected=false
        try{block()}catch(_:Exception){rejected=true}
        assertTrue("Expected rejection",rejected)
    }
    private fun read(port:Int):String=Socket().use{
        it.connect(InetSocketAddress("127.0.0.1",port),3000)
        it.soTimeout=5000
        it.getInputStream().bufferedReader().readLine()
    }
    @Test fun verifiesPinnedServerAndOwnsBothPorts(){
        SshTunnel.open(profile("ssh_pin"),2222).let{t->
            try{
                assertEquals("18443",read(18443))
                assertEquals("18444",read(18444))
            }finally{t.close()}
        }
        expectFailure{read(18443)}
        expectFailure{read(18444)}
        expectFailure{SshTunnel.open(profile("ssh_wrong_pin"),2222).close()}
        ServerSocket().use{occupied->
            occupied.bind(InetSocketAddress("127.0.0.1",18444))
            expectFailure{SshTunnel.open(profile("ssh_pin"),2222).close()}
            expectFailure{read(18443)}
        }
        SshTunnel.open(profile("ssh_pin"),2222).let{t->try{assertEquals("18443",read(18443))}finally{t.close()}}
    }
}
