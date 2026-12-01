package dev.ventry.admin

import com.jcraft.jsch.JSch
import com.jcraft.jsch.Session
import org.json.JSONObject

/** Only the dedicated forwarding account is accepted; neither shell nor root login is used. */
internal class SshProfile(val host:String, val hostKey:String, val privateKey:String) {
    init {
        require(host.length in 1..253 && host.matches(Regex("[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?")))
        require(hostKey.length in 40..1024 && hostKey.matches(Regex("ecdsa-sha2-nistp256 [A-Za-z0-9+/]+={0,2}")))
        require(privateKey.length in 1000..12000 && privateKey.startsWith(("-----BEGIN RSA " + "PRIVATE KEY-----")) &&
            privateKey.trimEnd().endsWith(("-----END RSA " + "PRIVATE KEY-----")))
    }
    fun json()=JSONObject().put("host",host).put("host_key",hostKey).put("private_key",privateKey)
    companion object {
        const val ORIGIN="https://127.0.0.1:18443"
        const val USER="ventry-tunnel"
        fun parse(text:String):SshProfile {
            require(text.length<=16384)
            val j=JSONObject(text)
            require(j.getInt("version")==1)
            return fromJson(j)
        }
        fun fromJson(j:JSONObject)=SshProfile(j.getString("host"),j.getString("host_key"),j.getString("private_key"))
    }
}

internal class SshTunnel private constructor(private val session:Session) {
    fun close() { session.disconnect() }
    companion object {
        fun open(profile:SshProfile,port:Int=22):SshTunnel {
            val ssh=JSch()
            val knownHost=if(port==22)profile.host else "[${profile.host}]:$port"
            val pin="$knownHost ${profile.hostKey}\n".toByteArray(Charsets.US_ASCII)
            ssh.setKnownHosts(pin.inputStream())
            val secret=profile.privateKey.toByteArray(Charsets.US_ASCII)
            try { ssh.addIdentity("ventry-tunnel",secret,null,null) }
            finally { secret.fill(0) }
            var s:Session?=null
            try {
                val connection=ssh.getSession(SshProfile.USER,profile.host,port)
                s=connection
                connection.setConfig("StrictHostKeyChecking","yes")
                connection.setConfig("PreferredAuthentications","publickey")
                connection.setConfig("server_host_key","ecdsa-sha2-nistp256")
                connection.setConfig("PubkeyAcceptedAlgorithms","rsa-sha2-512,rsa-sha2-256")
                connection.setServerAliveInterval(15000)
                connection.setServerAliveCountMax(3)
                connection.connect(8000)
                connection.setPortForwardingL("127.0.0.1",18443,"127.0.0.1",18443)
                connection.setPortForwardingL("127.0.0.1",18444,"127.0.0.1",18444)
                return SshTunnel(connection)
            } catch(e:Exception) {
                s?.disconnect()
                throw e
            } finally { ssh.removeAllIdentity() }
        }
    }
}
