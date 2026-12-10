package dev.ventry.admin

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.io.ByteArrayOutputStream
import java.security.KeyStore
import java.security.cert.X509Certificate
import javax.net.ssl.HttpsURLConnection
import javax.net.ssl.SSLContext
import javax.net.ssl.TrustManagerFactory

/** No credentials in URLs, logs, redirects or build configuration. Optional encrypted storage is owned by SavedConnectionStore. */
class DeliveryApi(origin: String, private val token: String, private val staging: Boolean = BuildConfig.DEBUG,
    private val trustedCa:X509Certificate?=null) {
    private val base = Contract.origin(origin, staging)
    init {
        require(Contract.token(token)) { "Ключ доступа должен содержать 64 шестнадцатеричных символа" }
        require(trustedCa==null || base.startsWith("https://"))
    }
    private val tls=trustedCa?.let{ca->
        require(ca.basicConstraints>=0);ca.checkValidity()
        val trust=KeyStore.getInstance(KeyStore.getDefaultType()).apply{load(null,null);setCertificateEntry("ventry-ca",ca)}
        val manager=TrustManagerFactory.getInstance(TrustManagerFactory.getDefaultAlgorithm()).apply{init(trust)}
        SSLContext.getInstance("TLS").apply{init(null,manager.trustManagers,null)}.socketFactory
    }
    suspend fun openSession():DeliveryApi{
        val reply=JSONObject(request("/api/v1/session",JSONObject()))
        val session=reply.getString("session_token")
        require(Contract.token(session) && reply.getInt("expires_in_seconds")==900)
        return DeliveryApi(base,session,staging,trustedCa)
    }
    suspend fun closeSession(){request("/api/v1/session/logout",JSONObject())}

    class Failure(val status: Int) : Exception(when(status) {
        400, 422 -> "Проверьте введённые данные"
        401 -> "Ключ доступа отклонён"
        404 -> "Запись не найдена"
        409 -> "Конфликт операции. Проверьте сумму, ID или историю"
        429 -> "Лимит запросов. Повторите позже"
        503 -> "Сервис недоступен"
        else -> "Ошибка сервера: $status"
    })

    private suspend fun request(path: String, body: JSONObject? = null): String = withContext(Dispatchers.IO) {
        require(path.startsWith("/api/v1/"))
        val connection = URL(base + path).openConnection() as HttpURLConnection
        try {
            if(connection is HttpsURLConnection && tls!=null)connection.sslSocketFactory=tls
            // Do not change the default hostname verifier; certificate SAN must match the origin.
            connection.instanceFollowRedirects = false
            connection.connectTimeout = 8000
            connection.readTimeout = 15000
            connection.useCaches = false
            connection.setRequestProperty("Authorization", "Bearer $token")
            connection.setRequestProperty("Accept", "application/json")
            if(body != null) {
                val bytes = body.toString().toByteArray(Charsets.UTF_8)
                require(bytes.size <= 4096) { "Слишком большой запрос" }
                connection.requestMethod = "POST"
                connection.doOutput = true
                connection.setRequestProperty("Content-Type","application/json")
                connection.setFixedLengthStreamingMode(bytes.size)
                connection.outputStream.use { it.write(bytes) }
            }
            val status = connection.responseCode
            if(status != 200) throw Failure(status)
            require(connection.contentType?.startsWith("application/json") == true) { "Неожиданный формат ответа" }
            connection.inputStream.use { stream ->
                val out = ByteArrayOutputStream()
                val buffer = ByteArray(8192)
                while(true) {
                    val n = stream.read(buffer)
                    if(n < 0) break
                    require(out.size() + n <= 2 * 1024 * 1024) { "Ответ превышает допустимый размер" }
                    out.write(buffer,0,n)
                }
                out.toString("UTF-8")
            }
        } finally { connection.disconnect() }
    }
    private fun JSONObject.nullable(key: String) = if(isNull(key)) null else getString(key)
    private fun <T> JSONArray.mapItems(block: (JSONObject)->T): List<T> = (0 until length()).map { block(getJSONObject(it)) }
    private fun JSONObject.sub() = Subscription(getString("id"),getString("customer_id"),getString("product_code"),
        getString("status"),nullable("valid_until"),nullable("installation_id"),nullable("effective_plan"),
        nullable("customer_name"),if(isNull("customer_revision"))null else getLong("customer_revision"))
    private fun objectOf(vararg entries: Pair<String,Any?>) = JSONObject().apply {
        entries.forEach { (k,v) -> put(k,v ?: JSONObject.NULL) }
    }
    private fun product(code: String): String { require(Contract.code(code)); return code }
    private fun sub(id: String) = "/api/v1/subscriptions/" + Contract.uuid(id)
    suspend fun projects(): List<Project> = JSONArray(request("/api/v1/projects")).mapItems {
        Project(it.getString("code"),it.getString("display_name"),it.nullable("package_name"),
            it.getLong("active_subscriptions"),it.getLong("expiring_soon"),it.getLong("expired_subscriptions"),
            it.getLong("pending_subscriptions"),it.getLong("confirmed_kopecks"),it.getInt("enabled_plans"),
            it.getBoolean("release_available"))
    }
    suspend fun createProject(code: String, name: String, packageName: String) {
        require(Contract.code(code) && name.isNotBlank() && name == name.trim() && name.length <= 100 &&
            Contract.packageName(packageName)) { "Проверьте код, название и package ID" }
        request("/api/v1/projects",objectOf("code" to code,"display_name" to name,"package_name" to packageName))
    }
    suspend fun plans(code: String): List<Plan> =
        JSONArray(request("/api/v1/projects/" + product(code) + "/plans")).mapItems {
            Plan(it.getString("code"),it.getLong("amount_kopecks"),it.getBoolean("enabled"))
        }
    suspend fun createPlan(project: String, plan: String, amount: Long) {
        require(plan in Contract.periods && amount in 0..1_000_000_000L && ((plan=="trial")==(amount==0L)))
        request("/api/v1/projects/" + product(project) + "/plans",objectOf("code" to plan,"amount_kopecks" to amount))
    }
    suspend fun subscriptions(code: String, after: String? = null): List<Subscription> =
        JSONArray(request("/api/v1/subscriptions?product=" + product(code) +
            (after?.let { "&after=" + Contract.uuid(it) } ?: ""))).mapItems { it.sub() }.also {
            require(it.size<=100 && it.all { row -> row.product == code }) { "Ответ относится к другому проекту" }
            SubscriptionDesk.validatePage(it,after)
        }
    suspend fun desk(code:String,q:String="",filter:String="all",after:String?=null):List<Subscription>{
        require(q.length<=80 && filter in listOf("all","active","expired","pending","expiring"))
        val encoded=java.net.URLEncoder.encode(q,"UTF-8")
        val rows=JSONArray(request("/api/v1/projects/"+product(code)+"/desk?q="+encoded+"&filter="+filter+
            (after?.let{"&after="+Contract.uuid(it)}?:""))).mapItems{it.sub()}
        require(rows.size<=100 && rows.map{it.id}.distinct().size==rows.size &&
            rows.all{it.product==code && it.customerRevision!=null && it.customerRevision>=0})
        if(filter!="expiring")SubscriptionDesk.validatePage(rows,after)
        return rows
    }
    private fun JSONObject.card(expected:String):CustomerCard=CustomerCard(Contract.uuid(getString("id")),nullable("display_name"),getLong("revision")).also{
        require(it.id==Contract.uuid(expected)&&it.revision>=0)
    }
    suspend fun customer(id:String):CustomerCard=JSONObject(request("/api/v1/customers/"+Contract.uuid(id))).card(id)
    suspend fun renameCustomer(id:String,name:String?,revision:Long):CustomerCard {
        require(revision>=0)
        return JSONObject(request("/api/v1/customers/"+Contract.uuid(id),objectOf("display_name" to name,"revision" to revision))).card(id)
    }
    suspend fun revenue(code:String,days:Int?):Revenue{
        require(days==null || days in listOf(7,30,90))
        val r=JSONObject(request("/api/v1/projects/"+product(code)+"/revenue"+(days?.let{"?days="+it}?:"")))
        return Revenue(r.getLong("confirmed_kopecks"),r.getLong("payment_count"),r.nullable("from"),r.getString("to")).also{
            require(it.confirmed>=0&&it.count>=0)
        }
    }
    suspend fun paymentPage(id:String,after:String?=null):List<PaymentEvent>{
        val rows=JSONArray(request(sub(id)+"/payments"+(after?.let{"?after="+Contract.uuid(it)}?:""))).mapItems{
            require(Contract.uuid(it.getString("subscription_id"))==Contract.uuid(id))
            PaymentEvent(Contract.uuid(it.getString("id")),it.getString("plan_code"),it.getLong("amount_kopecks"),
                it.getString("recorded_at"),it.getString("starts_at"),it.getString("ends_at"))
        }
        require(rows.size<=100 && rows.map{it.id}.distinct().size==rows.size && rows.all{it.amount>0 && it.id!=after})
        return rows
    }
    suspend fun subscription(id: String): Subscription = JSONObject(request(sub(id))).sub()
    suspend fun createSubscription(project: String,id: String,customer: String) {
        request("/api/v1/subscriptions",objectOf("id" to Contract.uuid(id),"customer_id" to Contract.uuid(customer),"product" to product(project)))
    }
    suspend fun grant(id: String,event: String,plan: Plan,amount: Long) {
        require(plan.enabled && plan.kopecks == amount && plan.code in Contract.periods) { "Сумма должна соответствовать тарифу" }
        val eventId=Contract.uuid(event)
        val receipt=JSONObject(request(sub(id)+"/grant",objectOf("event_id" to eventId,"plan" to plan.code,
            "confirmed_kopecks" to amount,"confirmed" to true)))
        check(receipt.getString("id")==eventId && receipt.getString("subscription_id")==Contract.uuid(id) &&
            receipt.getString("plan_code")==plan.code && receipt.getLong("amount_kopecks")==amount)
    }
    suspend fun bind(id: String,event: String,old: String?,next: String) {
        request(sub(id)+"/installation",objectOf("event_id" to Contract.uuid(event),"old_installation" to old?.let(Contract::uuid),
            "new_installation" to Contract.uuid(next)))
    }
    suspend fun issue(id: String,event: String,expectedSha: String): DeliveryLink {
        require(Contract.token(expectedSha))
        val r=JSONObject(request(sub(id)+"/download",objectOf("event_id" to Contract.uuid(event),"expected_release_sha256" to expectedSha)))
        val grant=r.getJSONObject("grant")
        require(grant.getString("release_sha256")==expectedSha) { "Сборка изменилась" }
        return DeliveryLink(Contract.downloadUrl(r.getString("url"),staging),grant.getString("expires_at"),expectedSha)
    }
    suspend fun revoke(id: String,event: String) {
        request(sub(id)+"/downloads/"+Contract.uuid(event)+"/revoke",JSONObject())
    }
    suspend fun activations(id:String):List<ActivationRecord> =
        JSONArray(request(sub(id)+"/activations")).mapItems {
            ActivationRecord(it.getString("id"),it.getString("expires_at"),it.getBoolean("trial"),!it.isNull("consumed_at"),!it.isNull("revoked_at"))
        }
    suspend fun issueActivation(id:String,event:String,trial:Boolean):ActivationCode {
        val eventId=Contract.uuid(event)
        val r=JSONObject(request(sub(id)+"/activations",objectOf("event_id" to eventId,"trial" to trial)))
        val code=r.getString("code")
        val activation=r.getJSONObject("activation")
        check(Contract.token(code) && activation.getString("id")==eventId &&
            activation.getString("subscription_id")==Contract.uuid(id) && activation.getBoolean("trial")==trial)
        return ActivationCode(eventId,code,activation.getString("expires_at"),trial)
    }
    suspend fun revokeActivation(id:String,event:String){
        request(sub(id)+"/activations/"+Contract.uuid(event)+"/revoke",JSONObject())
    }
    suspend fun release(project: String): ApprovedRelease {
        val r=JSONObject(request("/api/v1/release"))
        require(r.getString("product")==project) { "Сборка другого проекта" }
        val sha=r.getString("sha256");val cert=r.getString("certificate_sha256")
        val revision=r.getString("revision");val size=r.getLong("size");val code=r.getLong("version_code")
        require(Contract.token(sha) && Contract.token(cert) && revision.matches(Regex("[0-9a-f]{40}")) && size in 1L..(64L*1024*1024) && code>0)
        return ApprovedRelease(project,r.getString("tag"),r.getString("version_name"),sha,code,cert,revision,size,r.getBoolean("prerelease"))
    }
    suspend fun history(id: String): History {
        val r=JSONObject(request(sub(id)+"/history"))
        val payments=r.getJSONArray("grants").mapItems {
            PaymentEvent(Contract.uuid(it.getString("id")),it.getString("plan_code"),it.getLong("amount_kopecks"),
                it.getString("recorded_at"),it.getString("starts_at"),it.getString("ends_at"))
        }.also{rows->require(rows.size<=100 && rows.map{it.id}.distinct().size==rows.size && rows.all{it.amount>=0})}
        val grants=payments.map {
            HistoryLine(Contract.period(it.plan)+" · "+Contract.money(it.amount),
                it.startsAt+" → "+it.endsAt+"\n"+it.id)
        }
        val bindings=r.getJSONArray("installations").mapItems {
            HistoryLine(if(it.isNull("old_installation")) "Привязка" else "Перенос",it.getString("recorded_at")+"\n"+it.getString("new_installation"))
        }
        return History(grants+bindings,r.getJSONArray("downloads").mapItems {
            DownloadGrant(it.getString("id"),it.getString("expires_at"),!it.isNull("consumed_at"),!it.isNull("revoked_at"),it.nullable("retry_until"),it.optInt("delivery_attempts",0))
        },payments,bindings)
    }
}
