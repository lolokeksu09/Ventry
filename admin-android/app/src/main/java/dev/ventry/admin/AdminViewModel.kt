package dev.ventry.admin

import android.app.Application
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Job
import kotlinx.coroutines.NonCancellable
import java.net.ConnectException
import java.net.SocketTimeoutException
import javax.net.ssl.SSLException
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch
import kotlinx.coroutines.delay
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.security.cert.X509Certificate
import java.time.Instant
import org.json.JSONObject

data class PendingPayment(val origin:String,val subscription:String,val event:String,val plan:String,val amount:Long,
    val prepareAccess:Boolean=false)
data class AdminState(
    val connected:Boolean=false,val busy:Boolean=false,val message:String="",val error:Boolean=false,
    val projects:List<Project> = emptyList(),val project:Project?=null,val plans:List<Plan> = emptyList(),
    val subscriptions:List<Subscription> = emptyList(),val next:String?=null,val release:ApprovedRelease?=null,
    val selected:Subscription?=null,val history:History=History(),val link:DeliveryLink?=null,val pending:PendingPayment?=null,
    val saleNeedsRefreshFor:String?=null,
    val activations:List<ActivationRecord> = emptyList(),val activation:ActivationCode?=null,
    val labels:Map<String,String> = emptyMap(),val savedConnection:Boolean=false,
    val serverDesk:Boolean=false,val deskQuery:String="",val deskFilter:String="all",
    val revenue:Revenue?=null,val revenueDays:Int?=null,val customerCard:CustomerCard?=null,val paymentNext:String?=null,val tunneled:Boolean=false
)

class AdminViewModel(application:Application):AndroidViewModel(application) {
    private val prefs=application.getSharedPreferences("pending_payment_v1",0)
    private val labels=CustomerLabels(application)
    private val connectionStore=SavedConnectionStore(application)
    private var labelScope=""
    private var api:DeliveryApi?=null
    private var tunnel:SshTunnel?=null
    private var closingTunnel:SshTunnel?=null
    private var origin=""
    private var generation=0L
    private var job:Job?=null
    private var expiry:Job?=null
    private val mutable=MutableStateFlow(AdminState(savedConnection=connectionStore.exists()))
    val state=mutable.asStateFlow()
    private fun pending():PendingPayment? {
        val raw=prefs.getString("payment",null) ?: return null
        val j=JSONObject(raw)
        return PendingPayment(j.getString("origin"),Contract.uuid(j.getString("subscription")),
            Contract.uuid(j.getString("event")),j.getString("plan"),j.getLong("amount"),j.optBoolean("prepare_access"))
    }
    private fun save(p:PendingPayment) {
        check(prefs.edit().putString("payment",JSONObject().apply {
            put("origin",p.origin);put("subscription",p.subscription);put("event",p.event);put("plan",p.plan);put("amount",p.amount)
            put("prepare_access",p.prepareAccess)
        }.toString()).commit())
    }
    private fun clear() { check(prefs.edit().remove("payment").commit()) }
    private fun publish(owner:Long,f:(AdminState)->AdminState) { if(owner==generation) mutable.value=f(mutable.value) }
    private fun task(block:suspend(Long)->Unit) {
        if(mutable.value.busy)return
        val owner=generation
        publish(owner){it.copy(busy=true,message="",error=false)}
        job=viewModelScope.launch {
            try {block(owner)}
            catch(e:CancellationException){throw e}
            catch(e:DeliveryApi.Failure){
                if(e.status==401 && owner==generation)lock("Ключ отклонён. Войдите снова.")
                else publish(owner){it.copy(error=true,message=e.message.orEmpty())}
            }
            catch(e:com.jcraft.jsch.JSchException){publish(owner){it.copy(error=true,message="SSH не подключён. Проверьте сеть, ключ сервера и разрешённый ключ телефона; закройте старый туннель Termux.")}}
            catch(e:SSLException){publish(owner){it.copy(error=true,message="HTTPS-сертификат не прошёл проверку. Проверьте доверенный CA и адрес.")}}
            catch(e:ConnectException){publish(owner){it.copy(error=true,message="Сервер недоступен. Проверьте сеть и туннель.")}}
            catch(e:SocketTimeoutException){publish(owner){it.copy(error=true,message="Сервер не ответил вовремя. Для оплаты используйте только повтор с прежним ID.")}}
            catch(e:IllegalArgumentException){publish(owner){it.copy(error=true,message="Проверьте адрес, данные и UUID.")}}
            catch(e:Exception){publish(owner){it.copy(error=true,message="Ответ не подтверждён. Проверьте соединение и историю, не повторяйте платёж с новым ID.")}}
            finally {publish(owner){it.copy(busy=false)}}
        }
    }
    fun canSaveConnection():Boolean=connectionStore.secureDevice()
    internal fun connect(server:String,key:String,ca:X509Certificate?=null,rememberConnection:Boolean=false,profile:SshProfile?=null)=task { owner->
        connectInternal(owner,server,key,ca,rememberConnection,profile)
    }
    internal fun connectSaved(profile:SshProfile?=null)=task { owner->
        val saved=try{withContext(Dispatchers.IO){connectionStore.load()}}
        catch(e:CancellationException){throw e}
        catch(_:Exception){
            publish(owner){it.copy(error=true,message="Не удалось открыть сохранённое подключение. Повторите разблокировку или настройте вход заново.")}
            return@task
        }
        if(profile!=null && (saved.origin!=SshProfile.ORIGIN || saved.ca==null)){
            publish(owner){it.copy(error=true,message="Для встроенного SSH нужен сохранённый локальный адрес с сертификатом. Откройте настройку подключения.")}
            return@task
        }
        connectInternal(owner,saved.origin,saved.key,saved.ca,profile!=null,profile?:saved.tunnel)
    }
    fun forgetConnection()=task { owner->
        try{withContext(Dispatchers.IO){connectionStore.forget()}}
        finally{publish(owner){it.copy(savedConnection=connectionStore.exists())}}
    }
    private suspend fun connectInternal(owner:Long,server:String,key:String,ca:X509Certificate?,rememberConnection:Boolean,profile:SshProfile?){
        val url=Contract.origin(server,BuildConfig.DEBUG)
        require(profile==null || (url==SshProfile.ORIGIN && ca!=null))
        var candidate:SshTunnel?=null
        var session:DeliveryApi?=null
        var adopted=false
        try {
            if(profile!=null)withContext(Dispatchers.IO){candidate=SshTunnel.open(profile)}
            val c=DeliveryApi(url,key.trim(),trustedCa=ca).openSession()
            session=c
            val p=pending()
            val rows=c.projects()
            if(owner!=generation)return
            var warning=""
            if(rememberConnection){
                try{withContext(Dispatchers.IO){connectionStore.save(SavedConnection(url,key.trim(),ca,profile))}}
                catch(e:CancellationException){throw e}
                catch(_:Exception){warning="Вход выполнен, но сохранить подключение не удалось. Проверьте блокировку устройства."}
            }
            if(owner!=generation)return
            api=c;tunnel=candidate;adopted=true;origin=url;labelScope=CustomerLabels.scope(url,ca)
            publish(owner){AdminState(connected=true,busy=true,projects=rows,pending=p,savedConnection=connectionStore.exists(),message=warning,error=warning.isNotEmpty(),tunneled=profile!=null)}
            expiry?.cancel()
            expiry=viewModelScope.launch{delay(14*60*1000L);if(owner==generation)lock("Сеанс завершён. Подтвердите вход снова.")}
        }finally{
            if(!adopted)withContext(NonCancellable+Dispatchers.IO){
                runCatching{session?.closeSession()}
                runCatching{candidate?.close()}
            }
        }
    }
    fun lock(message:String=""){
        val old=api
        val oldTunnel=tunnel
        closingTunnel=oldTunnel
        val previous=job
        generation++;val owner=generation
        previous?.cancel();expiry?.cancel();expiry=null;api=null;tunnel=null;origin="";labelScope=""
        mutable.value=AdminState(busy=true,message=message,error=message.isNotEmpty(),savedConnection=connectionStore.exists())
        // Do not allow a new login to race a previous attempt for the fixed loopback ports.
        job=viewModelScope.launch{
            try {
                previous?.join()
                withContext(NonCancellable+Dispatchers.IO){
                    try{runCatching{old?.closeSession()}}finally{oldTunnel?.close()}
                }
            }finally{
                if(closingTunnel===oldTunnel)closingTunnel=null
                publish(owner){it.copy(busy=false)}
            }
        }
    }
    override fun onCleared(){
        tunnel?.close();tunnel=null
        closingTunnel?.close();closingTunnel=null
        super.onCleared()
    }
    private fun client()=checkNotNull(api)
    private suspend fun projectData(owner:Long,code:String,keep:String?=null) {
        val c=client()
        val all=c.projects()
        val p=all.first{it.code==code}
        val plans=c.plans(code)
        val previous=mutable.value
        val same=previous.project?.code==code
        val q=if(same)previous.deskQuery else ""
        val filter=if(same)previous.deskFilter else "all"
        val days=if(same)previous.revenueDays else null
        // Explicit legacy compatibility: only a missing desk route on a known project falls back.
        val desk=try{c.desk(code,q,filter)}catch(e:DeliveryApi.Failure){if(e.status==404)null else throw e}
        val online=desk!=null
        val rows=desk?:c.subscriptions(code)
        val revenue=if(online)c.revenue(code,days) else null
        val release=if(p.releaseAvailable)c.release(code) else null
        val selected=keep?.let{c.subscription(it)}
        require(selected==null || selected.product==code)
        val card=if(online&&selected!=null)c.customer(selected.customerId) else null
        val full=if(online&&selected!=null)c.paymentPage(selected.id) else null
        val h=if(selected==null)History() else c.history(selected.id).let{if(full!=null)it.copy(payments=full) else it}
        val activations=if(selected==null)emptyList() else c.activations(selected.id)
        publish(owner){it.copy(projects=all,project=p,plans=plans,subscriptions=rows,
            next=if(rows.size==100)rows.last().id else null,release=release,selected=selected,history=h,
            pending=pending(),link=if(keep==it.selected?.id && it.link?.releaseSha==release?.sha)it.link else null,activations=activations,
            saleNeedsRefreshFor=it.saleNeedsRefreshFor?.takeUnless{entry->entry==selected?.id},
            labels=labels.read(labelScope,code),serverDesk=online,deskQuery=if(online)q else "",deskFilter=if(online)filter else "all",
            revenue=revenue,revenueDays=days,customerCard=card,paymentNext=if(full?.size==100)full.last().id else null,
            activation=if(keep==it.selected?.id)it.activation else null)}
    }
    fun openProject(code:String)=task{owner->
        publish(owner){it.copy(project=null,plans=emptyList(),subscriptions=emptyList(),selected=null,release=null,history=History(),link=null,next=null,activation=null,activations=emptyList(),labels=emptyMap())}
        projectData(owner,code)
    }
    fun back(){
        if(mutable.value.busy)return
        val s=mutable.value
        if(s.selected!=null)mutable.value=s.copy(selected=null,history=History(),link=null,activation=null,activations=emptyList(),message="",error=false)
        else if(s.project!=null)mutable.value=s.copy(project=null,plans=emptyList(),subscriptions=emptyList(),release=null,next=null,link=null,message="",error=false,labels=emptyMap(),serverDesk=false,deskQuery="",deskFilter="all",revenue=null,revenueDays=null,customerCard=null,paymentNext=null)
        else lock()
    }
    fun refresh()=task{owner->
        val s=mutable.value
        if(s.project==null){val rows=client().projects();publish(owner){it.copy(projects=rows,pending=pending())}}
        else projectData(owner,s.project.code,s.selected?.id)
        publish(owner){it.copy(message="Данные обновлены")}
    }
    fun addProject(code:String,name:String,pkg:String)=task{owner->
        client().createProject(code.trim(),name.trim(),pkg.trim())
        projectData(owner,code.trim())
        publish(owner){it.copy(message="Проект зарегистрирован")}
    }
    fun addPlan(code:String,price:String)=task{owner->
        val p=checkNotNull(mutable.value.project)
        client().createPlan(p.code,code,Contract.kopecks(price));projectData(owner,p.code)
        publish(owner){it.copy(message="Тариф зарегистрирован")}
    }
    fun searchDesk(query:String,filter:String)=task{owner->
        val s=mutable.value;val p=checkNotNull(s.project);require(s.serverDesk)
        val q=query.trim();val rows=client().desk(p.code,q,filter)
        publish(owner){it.copy(deskQuery=q,deskFilter=filter,subscriptions=rows,next=if(rows.size==100)rows.last().id else null)}
    }
    fun revenuePeriod(days:Int?)=task{owner->
        val s=mutable.value;require(s.serverDesk);val r=client().revenue(checkNotNull(s.project).code,days)
        publish(owner){it.copy(revenue=r,revenueDays=days)}
    }
    fun morePayments()=task{owner->
        val s=mutable.value;val id=checkNotNull(s.selected).id;val cursor=s.paymentNext?:return@task
        val rows=client().paymentPage(id,cursor)
        require(rows.none{row->s.history.payments.any{it.id==row.id}}){"Пересечение страниц"}
        publish(owner){it.copy(history=it.history.copy(payments=it.history.payments+rows),paymentNext=if(rows.size==100)rows.last().id else null)}
    }
    fun more()=loadPages(1)
    fun loadBatch()=loadPages(20)
    private fun loadPages(maxPages:Int)=task{owner->
        val p=checkNotNull(mutable.value.project)
        val c=client()
        var pages=0
        while(pages<maxPages && owner==generation){
            val cursor=mutable.value.next?:break
            val state=mutable.value
            val rows=if(state.serverDesk)c.desk(p.code,state.deskQuery,state.deskFilter,cursor) else c.subscriptions(p.code,cursor)
            require(rows.none{row->state.subscriptions.any{it.id==row.id}}){"Пересечение страниц; обновите список"}
            publish(owner){it.copy(subscriptions=if(state.serverDesk)it.subscriptions+rows else SubscriptionDesk.merge(it.subscriptions,rows),
                next=if(rows.size==100)rows.last().id else null)}
            pages++
        }
        publish(owner){it.copy(message=if(it.next==null)"Все страницы загружены" else "Загружено "+it.subscriptions.size+" подписок. Есть ещё страницы.")}
    }
    fun saveLabel(customer:String,value:String)=task{owner->
        val s=mutable.value;val p=checkNotNull(s.project)
        require(s.selected?.customerId==customer || s.subscriptions.any{it.customerId==customer})
        updateCustomerName(owner,p.code,customer,CustomerLabels.clean(value))
        if(s.serverDesk)projectData(owner,p.code,s.selected?.id)
        publish(owner){it.copy(message=if(s.serverDesk)"Имя сохранено на сервере" else "Локальное имя сохранено")}
    }
    private suspend fun updateCustomerName(owner:Long,project:String,customer:String,name:String) {
        val s=mutable.value
        if(s.serverDesk){
            val card=checkNotNull(s.customerCard);require(card.id==customer)
            val updated=client().renameCustomer(customer,name.ifEmpty{null},card.revision)
            publish(owner){it.copy(customerCard=updated,subscriptions=it.subscriptions.map{row->
                if(row.customerId==customer)row.copy(customerName=updated.name,customerRevision=updated.revision) else row
            })}
        }else{
            labels.save(labelScope,project,customer,name)
            publish(owner){it.copy(labels=labels.read(labelScope,project))}
        }
    }
    fun select(id:String)=task{owner->
        val p=checkNotNull(mutable.value.project)
        val s=client().subscription(Contract.uuid(id));require(s.product==p.code)
        val online=mutable.value.serverDesk
        val card=if(online)client().customer(s.customerId) else null
        val full=if(online)client().paymentPage(s.id) else null
        val h=client().history(s.id).let{if(full!=null)it.copy(payments=full) else it};val a=client().activations(s.id)
        publish(owner){it.copy(selected=s,history=h,link=null,pending=pending(),activation=null,activations=a,
            saleNeedsRefreshFor=it.saleNeedsRefreshFor?.takeUnless{entry->entry==s.id},
            customerCard=card,paymentNext=if(full?.size==100)full.last().id else null)}
    }
    fun createSubscription(id:String,customer:String,name:String)=task{owner->
        val p=checkNotNull(mutable.value.project)
        val customerId=Contract.uuid(customer)
        val cleanName=CustomerLabels.clean(name)
        client().createSubscription(p.code,id,customerId)
        projectData(owner,p.code,id)
        if(owner!=generation)return@task
        val s=mutable.value
        val existingName=if(s.serverDesk)s.customerCard?.name else s.labels[customerId]
        if(cleanName.isNotEmpty() && existingName==null){
            updateCustomerName(owner,p.code,customerId,cleanName)
        }
        publish(owner){it.copy(message="Подписка создана")}
    }
    fun bind(event:String,device:String)=task{owner->
        val s=checkNotNull(mutable.value.selected)
        client().bind(s.id,event,s.installation,device);projectData(owner,s.product,s.id)
        publish(owner){it.copy(message="Привязка сохранена")}
    }
    fun confirmPayment(plan:Plan,prepareAccess:Boolean=false)=task{owner->
        val state=mutable.value
        val s=checkNotNull(state.selected)
        require(plan.enabled && plan in state.plans)
        require(!prepareAccess || (plan.kopecks>0 && plan.code!="trial"))
        check(state.saleNeedsRefreshFor!=s.id)
        check(pending()==null)
        val p=PendingPayment(origin,s.id,Contract.newId(),plan.code,plan.kopecks,prepareAccess)
        save(p);publish(owner){it.copy(pending=p)}
        applyPayment(owner,s,p)
    }
    fun retryPayment()=task{owner->
        val p=checkNotNull(pending());require(p.origin==origin)
        applyPayment(owner,client().subscription(p.subscription),p)
    }
    private suspend fun applyPayment(owner:Long,s:Subscription,p:PendingPayment) {
        check(s.id==p.subscription)
        client().grant(s.id,p.event,Plan(p.plan,p.amount,true),p.amount)
        if(owner!=generation)return
        clear()
        publish(owner){it.copy(pending=null,message="Начисление подтверждено")}
        if(p.prepareAccess) preparePaidAccess(owner,s,paymentConfirmed=true)
        else projectData(owner,s.product,s.id)
    }
    fun preparePaidAccess()=task{owner->
        val s=checkNotNull(mutable.value.selected)
        check(pending()?.subscription!=s.id)
        preparePaidAccess(owner,s,paymentConfirmed=false)
    }
    private suspend fun preparePaidAccess(owner:Long,s:Subscription,paymentConfirmed:Boolean) {
        val prefix=if(paymentConfirmed)"Оплата подтверждена. " else ""
        try{
            projectData(owner,s.product,s.id)
            if(owner!=generation)return
            val current=mutable.value
            val refreshed=checkNotNull(current.selected)
            val message=when{
                refreshed.installation!=null -> "Оплаченный срок доступен на привязанном устройстве."
                refreshed.status!="awaiting_activation" -> "Проверьте срок подписки."
                current.activations.any{it.isPending(Instant.now())} -> "У клиента уже есть действующий код. Откройте вкладку «Лицензия»."
                else -> {
                    createActivation(owner,refreshed,trial=false,message=prefix+"Код готов к отправке.")
                    return
                }
            }
            publish(owner){it.copy(message=prefix+message)}
        }catch(e:Exception){
            if(e is CancellationException || (e is DeliveryApi.Failure && e.status==401))throw e
            publish(owner){it.copy(saleNeedsRefreshFor=s.id,error=true,
                message=prefix+"Статус выдачи не подтверждён. Обновите данные перед повтором.")}
        }
    }
    fun discardPending()=task{owner->clear();publish(owner){it.copy(pending=null,message="Локальный журнал очищен. Серверные операции не изменены.")}}
    fun issue(expectedSha:String)=task{owner->
        val state=mutable.value;val s=checkNotNull(state.selected)
        require(state.project?.releaseAvailable==true && state.release?.sha==expectedSha)
        val link=try{client().issue(s.id,Contract.newId(),expectedSha)}
        catch(e:DeliveryApi.Failure){
            if(e.status==409){
                projectData(owner,s.product,s.id)
                publish(owner){it.copy(link=null,error=true,message="Выдача не подтверждена: сборка могла измениться или уже есть действующая ссылка. Проверьте версию и историю.")}
                return@task
            }
            throw e
        }
        publish(owner){it.copy(link=link,message="Ссылка создана")}
        projectData(owner,s.product,s.id)
    }
    fun issueActivation(trial:Boolean)=task{owner->
        val s=checkNotNull(mutable.value.selected)
        check(mutable.value.saleNeedsRefreshFor!=s.id)
        try{createActivation(owner,s,trial,"Код активации создан")}
        catch(e:DeliveryApi.Failure){
            if(e.status!=409)throw e
            projectData(owner,s.product,s.id)
            publish(owner){it.copy(error=true,message="Код не выдан. Проверьте срок подписки и действующий код.")}
        }
        catch(_:SocketTimeoutException){
            publish(owner){it.copy(error=true,message="Сервер не ответил. Нажмите «Обновить статус» перед повторной выдачей.")}
        }
    }
    private suspend fun createActivation(owner:Long,s:Subscription,trial:Boolean,message:String) {
        val a=client().issueActivation(s.id,Contract.newId(),trial)
        val created=ActivationRecord(a.id,a.expires,a.trial,consumed=false,revoked=false)
        publish(owner){it.copy(activation=a,activations=listOf(created)+it.activations,message=message)}
    }
    fun revokeActivation(event:String)=task{owner->
        val s=checkNotNull(mutable.value.selected)
        client().revokeActivation(s.id,event)
        publish(owner){state->state.copy(
            activation=state.activation?.takeUnless{it.id==event},
            activations=state.activations.map{if(it.id==event)it.copy(revoked=true) else it},
            message="Код отозван")}
    }
    fun revoke(event:String)=task{owner->
        val s=checkNotNull(mutable.value.selected);client().revoke(s.id,event)
        publish(owner){it.copy(link=null,message="Ссылка отозвана")};projectData(owner,s.product,s.id)
    }
}
