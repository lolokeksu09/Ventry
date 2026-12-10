package dev.ventry.admin

import android.app.Activity
import android.app.KeyguardManager
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Bundle
import android.view.WindowManager
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.selected
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.ViewModelProvider
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.io.ByteArrayOutputStream
import java.security.MessageDigest
import java.time.Instant
import java.time.ZoneId
import java.security.cert.CertificateFactory
import java.security.cert.X509Certificate

private val Night=Color(0xFF080B09)
private val PanelColor=Color(0xFF121915)
private val Leaf=Color(0xFFCFE4B8)
private val Muted=Color(0xFFACB9AD)
private val Line=Color(0xFF354238)

class MainActivity:ComponentActivity(){
    override fun onCreate(savedInstanceState:Bundle?){
        super.onCreate(savedInstanceState)
        window.setFlags(WindowManager.LayoutParams.FLAG_SECURE,WindowManager.LayoutParams.FLAG_SECURE)
        enableEdgeToEdge(statusBarStyle=SystemBarStyle.dark(android.graphics.Color.BLACK),navigationBarStyle=SystemBarStyle.dark(android.graphics.Color.BLACK))
        val vm=ViewModelProvider(this)[AdminViewModel::class.java]
        setContent{
            MaterialTheme(colorScheme=darkColorScheme(primary=Leaf,onPrimary=Color(0xFF172416),background=Night,surface=PanelColor,onSurface=Color(0xFFF1F4ED),onBackground=Color(0xFFF1F4ED),onSurfaceVariant=Muted,outline=Line,error=Color(0xFFFFB8AD))){
                val state by vm.state.collectAsState()
                AdminScreen(state,vm)
            }
        }
    }
}

@Composable
private fun AdminScreen(s:AdminState,vm:AdminViewModel){
    BackHandler(s.connected){vm.back()}
    Column(Modifier.fillMaxSize().background(Night).safeDrawingPadding().imePadding()){
        Row(Modifier.fillMaxWidth().padding(horizontal=20.dp,vertical=12.dp),verticalAlignment=Alignment.CenterVertically){
            Column(Modifier.weight(1f)){
                Text("VENTRY  /  ADMIN",color=Leaf,fontSize=12.sp,letterSpacing=1.5.sp,fontWeight=FontWeight.Bold)
                Text(if(!s.connected)"Вход" else if(s.selected!=null)"Подписка" else s.project?.name ?: "Проекты",style=MaterialTheme.typography.headlineSmall)
                if(s.connected)Text(if(s.tunneled)"Защищённый SSH · HTTPS" else "Защищённый сеанс",color=Muted,fontSize=11.sp)
            }
            if(s.connected){
                if(s.project!=null)TextButton(onClick=vm::back,enabled=!s.busy){Text("Назад")}
                TextButton(onClick={vm.lock()},modifier=Modifier.testTag("logout")){Text("Выйти")}
            }
        }
        HorizontalDivider(color=Line)
        if(s.busy)LinearProgressIndicator(Modifier.fillMaxWidth())
        if(s.message.isNotBlank())Text(s.message,Modifier.fillMaxWidth().padding(12.dp).testTag("admin_message"),
            color=if(s.error)MaterialTheme.colorScheme.error else Leaf)
        Box(Modifier.weight(1f)){
            when{
                !s.connected -> Login(s,vm)
                s.selected!=null -> Detail(s,vm)
                s.project!=null -> ProjectScreen(s,vm)
                else -> Catalog(s,vm)
            }
        }
    }
}
@Composable
private fun Login(s:AdminState,vm:AdminViewModel){
    var server by remember{mutableStateOf("")}
    var token by remember{mutableStateOf("")}
    var ca by remember{mutableStateOf<X509Certificate?>(null)}
    var caStatus by remember{mutableStateOf("")}
    var manual by remember{mutableStateOf(false)}
    var requested by remember{mutableStateOf("")}
    var profile by remember{mutableStateOf<SshProfile?>(null)}
    var profileError by remember{mutableStateOf("")}
    var options by remember{mutableStateOf(false)}
    var upgradeTunnel by remember{mutableStateOf(false)}
    var forget by remember{mutableStateOf(false)}
    var readingFile by remember{mutableStateOf(false)}
    val context=LocalContext.current
    val scope=rememberCoroutineScope()
    val keyguard=context.getSystemService(KeyguardManager::class.java)
    val secureDevice=vm.canSaveConnection()
    val enabled=!s.busy && !readingFile && requested.isEmpty()
    val guided=profile!=null && !upgradeTunnel
    val credential=rememberLauncherForActivityResult(ActivityResultContracts.StartActivityForResult()){ result->
        val action=requested
        requested=""
        if(result.resultCode==Activity.RESULT_OK && vm.canSaveConnection()){
            when(action){
                "saved" -> vm.connectSaved()
                "upgrade" -> profile?.let{vm.connectSaved(it)}
                "save" -> {
                    val key=token
                    token=""
                    vm.connect(if(guided) SshProfile.ORIGIN else server,key,ca,true,profile)
                }
            }
        }
    }
    @Suppress("DEPRECATION")
    fun authenticate(action:String){
        val intent=keyguard?.createConfirmDeviceCredentialIntent("Ventry Admin","Подтвердите вход в админку")
        if(intent!=null && secureDevice && requested.isEmpty()){
            requested=action
            credential.launch(intent)
        }
    }
    fun backToLogin(){
        manual=false
        upgradeTunnel=false
        options=false
        profile=null
        profileError=""
        ca=null
        caStatus=""
        server=""
        token=""
    }
    BackHandler(enabled && (manual || guided || options)){backToLogin()}

    val tunnelPicker=rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()){uri->
        if(uri!=null)scope.launch{
            readingFile=true
            try {
                profile=withContext(Dispatchers.IO){
                    val data=context.readConnectionFile(uri)
                    try{SshProfile.parse(data.toString(Charsets.UTF_8))}finally{data.fill(0)}
                }
                profileError=""
            }catch(e:CancellationException){throw e}
            catch(_:Exception){profileError="Не удалось прочитать профиль. Выберите JSON-файл SSH-профиля."}
            finally{readingFile=false}
        }
    }
    val picker=rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()){uri->
        if(uri!=null)scope.launch{
            readingFile=true
            try{
                val cert=withContext(Dispatchers.IO){
                    val bytes=context.readConnectionFile(uri)
                    (CertificateFactory.getInstance("X.509").generateCertificate(bytes.inputStream()) as X509Certificate)
                        .also{require(it.basicConstraints>=0);it.checkValidity()}
                }
                ca=cert
                caStatus="SHA-256 CA: "+MessageDigest.getInstance("SHA-256").digest(cert.encoded).joinToString(":"){"%02x".format(it.toInt() and 255)}
            }catch(e:CancellationException){throw e}
            catch(_:Exception){ca=null;caStatus="Не удалось прочитать действительный CA-сертификат."}
            finally{readingFile=false}
        }
    }

    LazyColumn(Modifier.fillMaxSize().testTag("login_content"),contentPadding=PaddingValues(20.dp),verticalArrangement=Arrangement.spacedBy(14.dp)){
        when{
            guided || manual -> {
                item{Heading(if(guided)"Настройка подключения" else "Ручной вход")}
                if(guided)item{
                    Text("Профиль загружен. Выберите сертификат сервера и введите ключ администратора.",color=Muted)
                }else item{
                    Field("Адрес HTTPS",server,{server=it},enabled,"server")
                }
                if(guided || options || ca!=null)item{
                    Secondary(if(ca==null)"Выбрать сертификат сервера" else "Заменить сертификат",enabled){picker.launch(arrayOf("*/*"))}
                    if(caStatus.isNotEmpty())Text(caStatus,color=Muted,fontSize=12.sp)
                    if(ca!=null)Text("Сверьте отпечаток с отпечатком доверенного сертификата сервера.",color=Muted,fontSize=12.sp)
                    if(manual && ca!=null)Secondary("Использовать системные сертификаты",enabled){ca=null;caStatus=""}
                }
                item{
                    OutlinedTextField(token,{token=it},Modifier.fillMaxWidth().testTag("token"),label={Text("Ключ администратора")},singleLine=true,enabled=enabled,
                        visualTransformation=PasswordVisualTransformation(),keyboardOptions=KeyboardOptions(keyboardType=KeyboardType.Password))
                }
                item{
                    val address=if(guided) SshProfile.ORIGIN else server
                    val canRemember=secureDevice && address.trim().startsWith("https://")
                    val canConnect=enabled && address.isNotBlank() && token.isNotBlank()
                    fun connectOnce(){
                        val key=token
                        token=""
                        vm.connect(address,key,ca)
                    }
                    Action(if(guided || canRemember)"Сохранить и войти" else "Войти",canConnect && (!guided || (canRemember && ca!=null)),"connect"){
                        if(canRemember)authenticate("save") else connectOnce()
                    }
                    if(manual && canRemember)TextButton(onClick={connectOnce()},enabled=canConnect){Text("Войти один раз")}
                    if(guided && !secureDevice)Text("Для сохранения подключения установите PIN или другую блокировку экрана.",color=Muted)
                    if(manual)TextButton(onClick={options=!options},enabled=enabled){Text(if(options)"Скрыть настройки сертификата" else "Настройки сертификата")}
                    TextButton(onClick={backToLogin()},enabled=enabled){Text("Назад")}
                }
            }
            s.savedConnection -> {
                item{Panel{
                    Heading("Подключение сохранено")
                    Action(if(s.busy)"Подключаемся…" else "Войти",enabled && secureDevice,"saved_connect"){authenticate("saved")}
                    if(!secureDevice)Text("Для входа включите блокировку экрана или выберите ручной вход.",color=Muted)
                }}
                item{TextButton(onClick={if(options)backToLogin() else options=true},enabled=enabled,modifier=Modifier.testTag("connection_options")){
                    Text(if(options)"Скрыть параметры" else "Параметры подключения")
                }}
                if(options)item{Panel{
                    Secondary("Ручной вход",enabled){backToLogin();manual=true}
                    Secondary("Настроить подключение заново",enabled && secureDevice){
                        upgradeTunnel=false
                        profile=null
                        profileError=""
                        tunnelPicker.launch(arrayOf("*/*"))
                    }
                    Secondary("Подключить встроенный SSH",enabled && secureDevice){upgradeTunnel=true;tunnelPicker.launch(arrayOf("*/*"))}
                    if(profileError.isNotEmpty())Text(profileError,color=MaterialTheme.colorScheme.error)
                    if(upgradeTunnel && profile!=null){
                        Text("Профиль загружен. Для встроенного SSH используется сохранённый ключ и сертификат локального адреса.",color=Muted)
                        Action("Сохранить SSH и войти",enabled && secureDevice){authenticate("upgrade")}
                    }
                    TextButton(onClick={forget=true},enabled=enabled){Text("Забыть подключение")}
                }}
            }
            else -> {
                item{Panel{
                    Heading("Первое подключение")
                    Text("Настройте подключение один раз. В следующий раз для входа будет достаточно подтвердить блокировку телефона.",color=Muted)
                    Action("Импортировать профиль подключения",enabled && secureDevice,"import_connection_profile"){
                        backToLogin()
                        tunnelPicker.launch(arrayOf("*/*"))
                    }
                    if(!secureDevice)Text("Для импорта и сохранения подключения установите PIN или другую блокировку экрана.",color=Muted)
                    if(profileError.isNotEmpty())Text(profileError,color=MaterialTheme.colorScheme.error)
                }}
                item{TextButton(onClick={backToLogin();manual=true},enabled=enabled,modifier=Modifier.testTag("manual_login")){Text("Ручной вход")}}
            }
        }
        if(BuildConfig.DEBUG && manual)item{Text("STAGING: HTTP только на 127.0.0.1 через локальный туннель. Не используйте production-ключи.",color=Muted,fontSize=12.sp)}
    }
    if(forget)Confirm("Забыть подключение?","Для следующего входа потребуется настроить подключение заново.",
        {forget=false},{forget=false;backToLogin();vm.forgetConnection()})
}

private fun Context.readConnectionFile(uri:Uri):ByteArray = contentResolver.openInputStream(uri)?.use{input->
    val out=ByteArrayOutputStream()
    val buffer=ByteArray(2048)
    while(true){
        val count=input.read(buffer)
        if(count<0)break
        require(out.size()+count<=16384)
        out.write(buffer,0,count)
    }
    out.toByteArray()
} ?: error("Empty file")
@Composable
private fun Field(label:String,value:String,change:(String)->Unit,enabled:Boolean=true,tag:String="",
    numeric:Boolean=false,imeAction:ImeAction=ImeAction.Default){
    OutlinedTextField(value,change,Modifier.fillMaxWidth().then(if(tag.isNotEmpty())Modifier.testTag(tag) else Modifier),
        label={Text(label)},singleLine=true,enabled=enabled,
        keyboardOptions=KeyboardOptions(keyboardType=if(numeric)KeyboardType.Decimal else KeyboardType.Text,imeAction=imeAction))
}
@Composable
private fun Panel(content:@Composable ColumnScope.()->Unit){
    Surface(Modifier.fillMaxWidth(),color=PanelColor,shape=RoundedCornerShape(12.dp),border=BorderStroke(1.dp,Line)){
        Column(Modifier.padding(16.dp),verticalArrangement=Arrangement.spacedBy(9.dp),content=content)
    }
}
@Composable
private fun Heading(label:String){Text(label,style=MaterialTheme.typography.titleMedium,fontWeight=FontWeight.SemiBold)}
@Composable
private fun Fact(label:String,value:String){
    Row(Modifier.fillMaxWidth(),horizontalArrangement=Arrangement.spacedBy(8.dp)){
        Text(label,Modifier.weight(.42f),color=Muted,fontSize=13.sp);Text(value,Modifier.weight(.58f),fontSize=13.sp)
    }
}
@Composable
private fun Action(label:String,enabled:Boolean=true,tag:String="",onClick:()->Unit){
    Button(onClick=onClick,enabled=enabled,modifier=Modifier.fillMaxWidth().then(if(tag.isNotEmpty())Modifier.testTag(tag) else Modifier)){Text(label)}
}
@Composable
private fun Secondary(label:String,enabled:Boolean=true,onClick:()->Unit){
    OutlinedButton(onClick=onClick,enabled=enabled,modifier=Modifier.fillMaxWidth()){Text(label)}
}
@Composable
private fun Choice(options:List<Pair<String,String>>,selected:String,onSelect:(String)->Unit,enabled:Boolean,tag:String=""){
    var expanded by remember{mutableStateOf(false)}
    Box{
        OutlinedButton(onClick={expanded=true},enabled=enabled && options.isNotEmpty(),
            modifier=Modifier.fillMaxWidth().then(if(tag.isEmpty())Modifier else Modifier.testTag(tag))){
            Text(options.firstOrNull{it.first==selected}?.second ?: "Выбрать")
        }
        DropdownMenu(expanded=expanded,onDismissRequest={expanded=false}){options.forEach{(key,title)->
            DropdownMenuItem(text={Text(title)},onClick={expanded=false;onSelect(key)})
        }}
    }
}
@Composable
private fun Confirm(title:String,message:String,cancel:()->Unit,confirm:()->Unit){
    AlertDialog(onDismissRequest=cancel,title={Text(title)},text={Text(message)},confirmButton={TextButton(onClick=confirm){Text("Подтвердить")}},
        dismissButton={TextButton(onClick=cancel){Text("Отмена")}})
}
@Composable
private fun PendingPanel(s:AdminState,vm:AdminViewModel){
    val p=s.pending ?: return
    var discard by remember{mutableStateOf(false)}
    Panel{
        Heading("Незавершённое начисление");Text("Повтор использует сохранённый ID. Не подтверждайте этот платёж заново.",color=Muted)
        Fact("Сумма",Contract.money(p.amount));Fact("Подписка",p.subscription);Fact("Операция",p.event)
        Action("Повторить подтверждение",!s.busy){vm.retryPayment()}
        Secondary("Очистить локальный журнал",!s.busy){discard=true}
    }
    if(discard)Confirm("Очистить журнал?","Только после проверки истории сервера. Это не отменяет начисление.",{discard=false},{discard=false;vm.discardPending()})
}

@Composable
private fun Catalog(s:AdminState,vm:AdminViewModel){
    var adding by remember{mutableStateOf(false)};var code by remember{mutableStateOf("")};var name by remember{mutableStateOf("")};var pkg by remember{mutableStateOf("")}
    LazyColumn(Modifier.fillMaxSize(),contentPadding=PaddingValues(20.dp),verticalArrangement=Arrangement.spacedBy(12.dp)){
        item{PendingPanel(s,vm);Row(verticalAlignment=Alignment.CenterVertically){Text("Каталог продуктов",Modifier.weight(1f),style=MaterialTheme.typography.titleMedium);TextButton(onClick=vm::refresh,enabled=!s.busy){Text("Обновить")}}}
        if(s.projects.isEmpty())item{Text("Проекты пока отсутствуют",color=Muted)}
        items(s.projects,key={it.code}){p->
            Surface(Modifier.fillMaxWidth().clickable(enabled=!s.busy){vm.openProject(p.code)}.testTag("project_"+p.code),color=PanelColor,shape=RoundedCornerShape(12.dp),border=BorderStroke(1.dp,Line)){
                Column(Modifier.padding(16.dp),verticalArrangement=Arrangement.spacedBy(8.dp)){
                    Row(verticalAlignment=Alignment.CenterVertically){Text(p.name,Modifier.weight(1f),style=MaterialTheme.typography.titleLarge,fontWeight=FontWeight.SemiBold);Text("›",color=Leaf,fontSize=26.sp)}
                    Text(p.packageName ?: p.code,color=Muted,fontSize=12.sp)
                    Row(Modifier.fillMaxWidth(),horizontalArrangement=Arrangement.SpaceBetween){
                        Column{Text(p.active.toString(),fontSize=24.sp,color=Leaf);Text("Активны",color=Muted,fontSize=12.sp)}
                        Column{Text(p.expiring.toString(),fontSize=24.sp);Text("Истекают",color=Muted,fontSize=12.sp)}
                        Column{Text(p.expired.toString(),fontSize=24.sp);Text("Истекли",color=Muted,fontSize=12.sp)}
                    }
                    Text("Начислено: "+Contract.money(p.confirmedKopecks),fontSize=13.sp)
                }
            }
        }
        item{
            Secondary(if(adding)"Свернуть" else "Добавить проект",!s.busy){adding=!adding}
            if(adding)Panel{
                Field("Название",name,{name=it},!s.busy,"new_project_name");Field("Код",code,{code=it},!s.busy,"new_project_code")
                Field("Android package ID",pkg,{pkg=it},!s.busy,"new_project_package")
                Text("Тарифы и проверенный APK подключаются отдельно.",fontSize=12.sp,color=Muted)
                Action("Создать проект",!s.busy && name.isNotBlank() && Contract.code(code.trim()) && Contract.packageName(pkg.trim()),"create_project"){vm.addProject(code,name,pkg)}
            }
        }
    }
}

@Composable
private fun ProjectScreen(s:AdminState,vm:AdminViewModel){
    val p=checkNotNull(s.project)
    var tab by remember(p.code){mutableIntStateOf(0)}
    var search by remember(p.code,s.deskQuery){mutableStateOf(s.deskQuery)};var filter by remember(p.code,s.deskFilter){mutableStateOf(s.deskFilter)}
    var creating by remember(p.code){mutableStateOf(false)}
    var customer by remember(p.code){mutableStateOf(Contract.newId())};var subscription by remember(p.code){mutableStateOf(Contract.newId())}
    var customerName by remember(p.code){mutableStateOf("")}
    var showIds by remember(p.code){mutableStateOf(false)}
    var openId by remember(p.code){mutableStateOf("")}
    var planCode by remember(p.code){mutableStateOf("")};var price by remember(p.code){mutableStateOf("")};var confirmPlan by remember(p.code){mutableStateOf(false)}
    Column{
        TabRow(selectedTabIndex=tab,containerColor=Night,contentColor=Leaf){listOf("Подписки","Тарифы","Релиз").forEachIndexed{index,title->
            Tab(selected=tab==index,onClick={if(!s.busy)tab=index},text={Text(title,fontSize=13.sp)})
        }}
        LazyColumn(Modifier.fillMaxSize().testTag("project_content"),contentPadding=PaddingValues(20.dp),verticalArrangement=Arrangement.spacedBy(12.dp)){
            item{PendingPanel(s,vm);Row(verticalAlignment=Alignment.CenterVertically){Text(p.packageName ?: p.code,Modifier.weight(1f),color=Muted,fontSize=12.sp);TextButton(onClick=vm::refresh,enabled=!s.busy){Text("Обновить")}}}
            when(tab){
                0->{
                    item{Panel{
                        Heading("Подписки проекта")
                        Fact("Активны",p.active.toString())
                        OutlinedButton(onClick={filter="expiring";search="";if(s.serverDesk)vm.searchDesk("","expiring")},enabled=!s.busy,modifier=Modifier.fillMaxWidth().testTag("renewal_queue")){Text("Продлить в ближайшие 7 дней · "+p.expiring)}
                        Fact("Истекли",p.expired.toString());Fact("Ожидают",p.pending.toString())
                        Fact("Подтверждено за всё время",Contract.money(p.confirmedKopecks))
                        if(s.serverDesk){
                            val r=s.revenue
                            Heading("Выручка за период")
                            Choice(listOf("7" to "7 дней","30" to "30 дней","90" to "90 дней","all" to "Всё время"),
                                s.revenueDays?.toString()?:"all",{vm.revenuePeriod(it.toIntOrNull())},!s.busy)
                            if(r!=null){Fact("Подтверждено",Contract.money(r.confirmed));Fact("Оплат",r.count.toString())}
                            Text("Серверный итог, пробные периоды исключены.",color=Muted,fontSize=12.sp)
                        }else Text("Сервер старой версии: поиск и история ограничены загруженными данными.",color=Muted,fontSize=12.sp)
                        Text("Это начисления, не банковская выписка.",color=Muted,fontSize=12.sp)
                    }}
                    item{
                        Field(if(s.serverDesk)"Имя или UUID во всей базе" else "Имя или UUID среди загруженных",search,{search=it.take(80)},!s.busy,"subscription_search")
                        if(s.serverDesk)Action("Найти",!s.busy,"search_server"){vm.searchDesk(search,filter)}
                        Choice(listOf("all" to "Все","expiring" to "Истекают за 7 дней","active" to "Активны","expired" to "Истекли","pending" to "Ожидают"),filter,{filter=it;if(s.serverDesk)vm.searchDesk(search,it)},!s.busy)
                        Text("Загружено: "+s.subscriptions.size+if(s.next!=null)" · есть ещё страницы" else " · последняя страница",color=Muted,fontSize=12.sp,modifier=Modifier.testTag("loaded_count"))
                        if(s.next!=null && !s.serverDesk)Action("Загрузить до 2 000 следующих",!s.busy,"load_subscription_batch"){vm.loadBatch()}
                        if(filter=="expiring")Text(if(s.serverDesk)"Серверная очередь по сроку окончания." else "Очередь по загруженным страницам.",color=Muted,fontSize=12.sp)
                        Secondary(if(creating)"Свернуть" else "Создать подписку",!s.busy){creating=!creating}
                    }
                    if(creating)item{
                        Panel{
                            Field("Имя клиента или магазина",customerName,{customerName=it.take(80)},!s.busy,"new_customer_name",imeAction=ImeAction.Done)
                            TextButton(onClick={showIds=!showIds},enabled=!s.busy){Text(if(showIds)"Скрыть идентификаторы" else "Идентификаторы")}
                            if(showIds){
                                Field("ID клиента",customer,{customer=it},!s.busy,"customer_id")
                                Field("ID подписки",subscription,{subscription=it},!s.busy,"subscription_id")
                                Secondary("Новые идентификаторы",!s.busy){customer=Contract.newId();subscription=Contract.newId()}
                            }
                            Action("Создать подписку",!s.busy,"create_subscription"){
                                vm.createSubscription(subscription,customer,customerName)
                            }
                        }
                    }
                    item{
                        Field("Открыть по UUID",openId,{openId=it},!s.busy,"open_subscription_id");Action("Открыть",!s.busy && openId.isNotBlank(),"open_subscription"){vm.select(openId)}
                    }
                    val now=Instant.now()
                    val rows=if(s.serverDesk)s.subscriptions else SubscriptionDesk.select(s.subscriptions,s.labels,search,filter,now)
                    if(rows.isEmpty())item{Text(if(s.next!=null)"Нет совпадений среди загруженных. Загрузите следующие страницы." else "Нет подписок в выбранном списке",color=Muted)}
                    items(rows,key={it.id}){sub->
                        Surface(Modifier.fillMaxWidth().clickable(enabled=!s.busy){vm.select(sub.id)}.testTag("subscription_"+sub.id),color=PanelColor,shape=RoundedCornerShape(12.dp),border=BorderStroke(1.dp,Line)){
                            Column(Modifier.padding(14.dp),verticalArrangement=Arrangement.spacedBy(5.dp)){
                                Text((if(s.serverDesk)sub.customerName else s.labels[sub.customerId]) ?: "Клиент "+sub.customerId.take(8),fontWeight=FontWeight.SemiBold)
                                Text(if(SubscriptionDesk.expiring(sub,now))"Скоро продление" else Contract.status(sub.status),color=if(sub.status=="active")Leaf else Muted,fontSize=13.sp)
                                Text(Contract.period(sub.effectivePlan)+" · до "+SubscriptionDesk.date(sub.validUntil),fontSize=12.sp,color=Muted)
                                Text("Подписка "+sub.id.take(8),fontSize=12.sp,color=Muted)
                            }
                        }
                    }
                    if(s.next!=null)item{Secondary("Загрузить ещё",!s.busy){vm.more()}}
                }
                1->{
                    items(s.plans,key={it.code}){plan->Panel{Heading(Contract.period(plan.code));Text(Contract.money(plan.kopecks),fontSize=24.sp);Text(if(plan.enabled)"Доступен" else "Отключён",color=Muted)}}
                    item{
                        val available=Contract.periods.filter{code->s.plans.none{it.code==code}}
                        if(available.isEmpty())Text("Все периоды настроены. Изменение цены пока недоступно.",color=Muted)
                        else Panel{
                            Heading("Добавить тариф");Choice(available.map{it to Contract.period(it)},planCode,{planCode=it;price=if(it=="trial")"0" else ""},!s.busy)
                            Field("Цена, ₽",price,{price=it},!s.busy,numeric=true)
                            Action("Создать тариф",!s.busy && planCode in available && price.isNotBlank()){confirmPlan=true}
                        }
                    }
                }
                2->item{Panel{
                    Heading("Одобренная сборка");val r=s.release
                    if(r==null)Text("Для этого проекта APK ещё не зарегистрирован.",color=Muted)
                    else{
                        Fact("Версия",r.version+" · "+r.versionCode);Fact("Тег",r.tag)
                        Fact("Размер",String.format(java.util.Locale("ru"),"%.1f МиБ",r.size/1048576.0))
                        Fact("Ревизия",r.revision);Fact("SHA-256 APK",r.sha);Fact("Сертификат SHA-256",r.certificate)
                        Text(if(r.prerelease)"Предварительная сборка: не подтверждает коммерческую готовность." else "Зарегистрированный релиз.",color=Muted)
                        Text("Выдача не активирует подписку.",color=Muted)
                    }
                }}
            }
        }
    }
    if(confirmPlan)Confirm("Создать тариф?","Цена пока не редактируется.",{confirmPlan=false},{confirmPlan=false;vm.addPlan(planCode,price)})
}

@Composable
private fun SalePanel(
    state:AdminState, subscription:Subscription, projectTitle:String, planCode:String,
    choosePlan:(String)->Unit, confirmPayment:()->Unit, prepareAccess:()->Unit,
    openLicense:()->Unit, refresh:()->Unit, share:(String)->Unit
){
    val paidPlans=state.plans.filter{it.enabled && it.kopecks>0 && it.code!="trial"}
    val selectedPlan=paidPlans.firstOrNull{it.code==planCode}
    val awaitingCode=subscription.installation==null && subscription.status=="awaiting_activation"
    val pendingCode=state.activations.firstOrNull{it.isPending(Instant.now())}
    val code=state.activation?.takeIf{it.id==pendingCode?.id && !it.trial}
    Panel {
        Heading(if(subscription.installation==null)"Оформить продажу" else "Продлить доступ")
        when {
            state.saleNeedsRefreshFor==subscription.id -> {
                Action("Обновить статус",!state.busy,"sale_refresh",refresh)
            }
            state.pending!=null -> Text("Сначала завершите подтверждение предыдущей оплаты.",color=Muted)
            awaitingCode && code!=null -> {
                Fact("Доступ оплачен до",SubscriptionDesk.date(subscription.validUntil))
                Fact("Код действует до",SubscriptionDesk.date(code.expires))
                Action("Поделиться доступом",!state.busy,"sale_share"){
                    share("Доступ к «$projectTitle» оплачен до ${SubscriptionDesk.date(subscription.validUntil)}.\n"+
                        "Установите приложение из APK и введите код активации: ${code.code}\n"+
                        "Код действует до ${SubscriptionDesk.date(code.expires)}.")
                }
            }
            awaitingCode && pendingCode!=null -> {
                Text("У подписки уже есть действующий код.",color=Muted)
                Action("Открыть лицензию",!state.busy,"sale_existing_code",openLicense)
            }
            awaitingCode -> {
                Fact("Доступ оплачен до",SubscriptionDesk.date(subscription.validUntil))
                Action("Подготовить код",!state.busy,"sale_prepare_access",prepareAccess)
            }
            paidPlans.isEmpty() -> Text("В этом проекте пока нет платных тарифов.",color=Muted)
            else -> {
                Choice(paidPlans.map{it.code to (Contract.period(it.code)+" · "+Contract.money(it.kopecks))},
                    planCode,choosePlan,!state.busy,"sale_plan")
                Action("Подтвердить поступление",!state.busy && selectedPlan!=null,"sale_confirm_payment",confirmPayment)
            }
        }
    }
}

@Composable
private fun Detail(s:AdminState,vm:AdminViewModel){
    val sub=checkNotNull(s.selected);val context=LocalContext.current
    var action by remember(sub.id){mutableStateOf("sale")}
    var planCode by remember(sub.id){mutableStateOf("")}
    var bindId by remember(sub.id){mutableStateOf(Contract.newId())}
    var device by remember(sub.id){mutableStateOf("")};var confirm by remember(sub.id){mutableStateOf("")};var revokeId by remember(sub.id){mutableStateOf("")}
    val plan=s.plans.firstOrNull{it.enabled && it.code==planCode}
    val savedName=if(s.serverDesk)s.customerCard?.name else s.labels[sub.customerId]
    val customerTitle=savedName ?: "Клиент "+sub.customerId.take(8)
    val projectTitle=s.project?.name ?: sub.product
    var label by remember(sub.customerId,savedName){mutableStateOf(savedName.orEmpty())}
    var paymentDays by remember(sub.id){mutableStateOf<Int?>(null)}
    var issueRelease by remember(sub.id){mutableStateOf<ApprovedRelease?>(null)}
    LazyColumn(Modifier.fillMaxSize().testTag("subscription_detail"),contentPadding=PaddingValues(20.dp),verticalArrangement=Arrangement.spacedBy(12.dp)){
        item{PendingPanel(s,vm);Panel{
            Heading(customerTitle)
            Fact("Статус",Contract.status(sub.status));Fact("Срок доступа",SubscriptionDesk.date(sub.validUntil))
            Fact("Тариф",Contract.period(sub.effectivePlan))
            Field("Имя или название магазина",label,{label=it.take(80)},!s.busy,"customer_label")
            Action(if(label.isBlank())"Убрать имя" else "Сохранить имя",!s.busy && label.trim()!=savedName.orEmpty(),"save_customer_label"){vm.saveLabel(sub.customerId,label)}
            if(s.serverDesk){
                Text("Имя хранится на сервере и доступно на других устройствах администратора.",color=Muted,fontSize=12.sp)
                val local=s.labels[sub.customerId]
                if(savedName==null && !local.isNullOrBlank())Secondary("Перенести локальное имя: "+local,!s.busy){label=local}
            }else Text("Сервер старой версии: имя хранится только на этом телефоне.",color=Muted,fontSize=12.sp)
        }}
        if(action=="sale")item{
            SalePanel(s,sub,projectTitle,planCode,{planCode=it},{confirm="sale_grant"},
                {confirm="sale_access"},{action="activation"},vm::refresh){message->
                context.startActivity(Intent.createChooser(Intent(Intent.ACTION_SEND).apply{
                    type="text/plain"
                    putExtra(Intent.EXTRA_TEXT,message)
                },"Передать доступ"))
            }
        }
        item{Panel{
            if(action!="sale")Action("Оформить продажу",!s.busy,"subscription_action_sale"){action="sale"}
            Heading("Действия с подпиской")
            val actions=listOf("activation" to "Лицензия", "download" to "Выдача APK",
                "grant" to "Оплата", "bind" to "Устройство", "history" to "История и данные")
            actions.chunked(2).forEach { group ->
                Row(Modifier.fillMaxWidth(),horizontalArrangement=Arrangement.spacedBy(8.dp)){
                    group.forEach { (key,title) ->
                        val modifier=Modifier.weight(1f).heightIn(min=48.dp)
                            .testTag("subscription_action_"+key).semantics{selected=action==key}
                        if(action==key) Button(onClick={action=key},enabled=!s.busy,modifier=modifier){Text(title)}
                        else OutlinedButton(onClick={action=key},enabled=!s.busy,modifier=modifier){Text(title)}
                    }
                    if(group.size==1)Spacer(Modifier.weight(1f))
                }
            }
        }}
        when(action){
            "sale"->Unit
            "grant"->item{Panel{
                Heading("Подтверждение оплаты")
                Choice(s.plans.filter{it.enabled}.map{it.code to (Contract.period(it.code)+" · "+Contract.money(it.kopecks))},
                    planCode,{planCode=it},!s.busy && s.pending==null,"payment_plan")
                plan?.let { Fact("К начислению",Contract.money(it.kopecks)) }
                Action("Подтвердить начисление",!s.busy && s.pending==null && plan!=null && s.saleNeedsRefreshFor!=sub.id,"confirm_payment"){confirm="grant"}
                if(s.saleNeedsRefreshFor==sub.id)Secondary("Обновить статус",!s.busy){vm.refresh()}
            }}
            "bind"->item{Panel{
                Heading(if(sub.installation==null)"Привязка" else "Перенос устройства");Field("Новый ID установки",device,{device=it},!s.busy);Fact("ID операции",bindId)
                Secondary("Новый ID операции",!s.busy){bindId=Contract.newId()};Action("Сохранить привязку",!s.busy && device.isNotBlank()){confirm="bind"}
            }}
            "activation"->{
                val now=Instant.now()
                val pendingCode=s.activations.firstOrNull{it.isPending(now)}
                val issued=s.activation?.takeIf{it.id==pendingCode?.id}
                val paymentPending=s.pending?.subscription==sub.id
                val issueEnabled=!s.busy && s.saleNeedsRefreshFor!=sub.id
                val canIssuePaid=sub.status in listOf("active","awaiting_activation")
                val canIssueTrial=sub.status=="not_started" && sub.installation==null && s.plans.any{it.code=="trial" && it.enabled}
                item{Panel{
                    Heading("Лицензия для клиента")
                    if(pendingCode!=null){
                        Text(if(issued==null)"Есть неиспользованный код" else "Код готов к отправке",color=Leaf,
                            modifier=Modifier.testTag("activation_status"))
                        Fact("Действует до",SubscriptionDesk.date(pendingCode.expires))
                        issued?.let{a->
                            Text(a.code,color=Leaf,fontSize=13.sp)
                            Action("Поделиться кодом",!s.busy,"share_activation"){
                                context.startActivity(Intent.createChooser(Intent(Intent.ACTION_SEND).apply{
                                    type="text/plain"
                                    putExtra(Intent.EXTRA_TEXT,"Код активации $projectTitle: ${a.code}\nДействует до ${SubscriptionDesk.date(a.expires)}.")
                                },"Передать код"))
                            }
                        }
                    }else if(paymentPending){
                        Text("Сначала проверьте незавершённое начисление для этой подписки.",color=Muted)
                    }else{
                        if(canIssuePaid)Action("Выдать код на оплаченный срок",issueEnabled,"issue_paid"){confirm="activation"}
                        if(canIssueTrial)Action("Выдать пробный доступ на 7 дней",issueEnabled,"issue_trial"){confirm="trial_activation"}
                        if(!canIssuePaid && s.plans.any{it.enabled && it.kopecks>0}){
                            Secondary("Подтвердить оплату",!s.busy && s.pending==null){action="grant"}
                        }else if(!canIssuePaid && !canIssueTrial){
                            Text("Для этой подписки пока нет доступного тарифа.",color=Muted)
                        }
                    }
                    Text("Для активации клиенту нужен APK с поддержкой лицензий.",color=Muted,fontSize=12.sp)
                    Secondary("Обновить статус",!s.busy){vm.refresh()}
                }}
                items(s.activations,key={it.id}){a->Panel{
                    Heading(if(a.consumed)"Активирован" else if(a.revoked)"Отозван" else if(!a.isPending(now))"Истёк" else if(a.trial)"Пробный код" else "Код активации")
                    Fact("До",SubscriptionDesk.date(a.expires))
                    if(a.isPending(now))Action("Отозвать код",!s.busy,"revoke_activation"){revokeId=a.id;confirm="revoke_activation"}
                }}
            }
            "download"->{
                item{Panel{
                    Heading("Персональная выдача APK");Text("Один получатель, 30 минут. При сбое — до трёх выдач в одной вкладке за пять минут. Код активации отдельно.",color=Muted)
                    val release=s.release
                    if(release!=null){
                        Fact("Выдаваемая версия",release.version+" · "+release.versionCode)
                        Fact("SHA-256",release.sha)
                        if(release.prerelease)Text("Предварительная сборка. Не выдавайте её за коммерчески принятую.",color=Muted)
                    }
                    Action("Создать ссылку",!s.busy && s.project?.releaseAvailable==true && release!=null){issueRelease=release}
                    if(release==null)Text("Нет зарегистрированной сборки.",color=Muted)
                    s.link?.let{link->Fact("Истекает",link.expires);Text(link.url,fontSize=12.sp,color=Leaf)
                        Action("Поделиться ссылкой",!s.busy){context.startActivity(Intent.createChooser(Intent(Intent.ACTION_SEND).apply{type="text/plain";putExtra(Intent.EXTRA_TEXT,link.url)},"Передать APK"))}
                    }
                }}
                items(s.history.downloads,key={it.id}){d->Panel{
                    val retry=d.retryAvailable()
                    Heading(if(d.revoked)"Отозвана" else if(retry)"Повтор доступен" else if(d.consumed)"Использована" else "Ссылка")
                    Fact("До",d.expires);Fact("ID",d.id)
                    if(d.retryUntil!=null){Fact("Выдач",d.attempts.toString()+"/3");Fact("Повтор до",d.retryUntil)}
                    if(!d.revoked && (!d.consumed || retry))Secondary("Отозвать",!s.busy){revokeId=d.id;confirm="revoke"}
                }}
            }
            else->{
                item{Panel{
                    Heading("Данные подписки")
                    Fact("Клиент",sub.customerId);Fact("Подписка",sub.id)
                    Fact("Установка",sub.installation ?: "Не привязана")
                    Action("Поделиться номером подписки",!s.busy){
                        context.startActivity(Intent.createChooser(Intent(Intent.ACTION_SEND).apply{
                            type="text/plain";putExtra(Intent.EXTRA_TEXT,sub.id)
                        },"Передать номер подписки"))
                    }
                    Secondary("Обновить",!s.busy){vm.refresh()}
                }}
                val payments=SubscriptionDesk.payments(s.history.payments,paymentDays,Instant.now(),ZoneId.systemDefault())
                item{Panel{
                    Heading("Подтверждённые оплаты")
                    Fact("Получено по выбранным записям",Contract.money(payments.confirmed))
                    Fact("Платежей",payments.paid.toString())
                    Choice(listOf("all" to "Все загруженные","7" to "7 дней","30" to "30 дней","90" to "90 дней"),
                        paymentDays?.toString()?:"all",{paymentDays=it.toIntOrNull()},!s.busy)
                    Text(if(s.serverDesk) "По дате подтверждения. Итог по загруженным записям"+if(s.paymentNext!=null)" — есть ещё страницы." else "." else "Сервер отдаёт последние 100 начислений; история может быть неполной.",color=Muted,fontSize=12.sp)
                }}
                if(payments.rows.isEmpty())item{Text("Нет начислений за выбранный период",color=Muted)}
                items(payments.rows,key={it.id}){event->Panel{
                    Heading(Contract.period(event.plan)+" · "+Contract.money(event.amount))
                    Fact("Подтверждено",SubscriptionDesk.date(event.recordedAt))
                    Fact("Доступ с",SubscriptionDesk.date(event.startsAt));Fact("Доступ до",SubscriptionDesk.date(event.endsAt))
                    Fact("ID операции",event.id)
                }}
                if(s.paymentNext!=null)item{Action("Загрузить ещё оплаты",!s.busy,"load_payments"){vm.morePayments()}}
                item{Heading("Привязки устройств")}
                if(s.history.bindings.isEmpty())item{Text("Нет привязок",color=Muted)}
                items(s.history.bindings){line->Panel{Heading(line.title);Text(line.detail,fontSize=12.sp,color=Muted)}}
            }
        }
    }
    issueRelease?.let{r->Confirm("Создать ссылку на "+r.version+"?","Будет выдан именно APK с SHA-256 "+r.sha+". Если сборка изменилась, сервер отклонит запрос.",{issueRelease=null},{issueRelease=null;vm.issue(r.sha)})}
    if(confirm.isNotEmpty()){
        val kind=confirm
        val title=when(kind){"grant","sale_grant"->"Подтвердить оплату?";"bind"->"Сохранить устройство?";"activation","sale_access"->"Выдать код?";"trial_activation"->"Выдать пробный доступ?";"revoke_activation"->"Отозвать код?";else->"Отозвать ссылку?"}
        val message=when(kind){
            "grant"->plan?.let{"$customerTitle · ${Contract.period(it.code)} · ${Contract.money(it.kopecks)}. Подтвердите полученную сумму или пробный доступ."}.orEmpty()
            "sale_grant"->plan?.let{"$customerTitle · ${Contract.period(it.code)} · ${Contract.money(it.kopecks)}. Убедитесь, что деньги поступили."}.orEmpty()
            "sale_access"->"$customerTitle · $projectTitle. Код для оплаченного доступа будет действовать 24 часа."
            "bind"->"Оплаченный срок сохранится. Текущим станет новое устройство."
            "activation"->"$customerTitle · $projectTitle. Код действует 24 часа. Активация на другом устройстве перенесёт подписку с сохранением оплаченного срока."
            "trial_activation"->"$customerTitle · $projectTitle. Код действует 24 часа. Пробные 7 дней начнутся после активации."
            "revoke_activation"->"Неиспользованный код перестанет работать."
            else->"Ссылка и оставшиеся попытки скачивания перестанут работать."
        }
        Confirm(title,message,{confirm=""},{
            confirm=""
            when(kind){
                "grant","sale_grant"->plan?.let{vm.confirmPayment(it,prepareAccess=kind=="sale_grant");planCode=""}
                "sale_access"->vm.preparePaidAccess()
                "bind"->vm.bind(bindId,device)
                "activation"->vm.issueActivation(false)
                "trial_activation"->vm.issueActivation(true)
                "revoke_activation"->vm.revokeActivation(revokeId)
                else->vm.revoke(revokeId)
            }
        })
    }
}
