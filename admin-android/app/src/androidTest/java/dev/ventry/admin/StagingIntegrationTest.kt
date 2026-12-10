package dev.ventry.admin

import android.view.WindowManager
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import kotlinx.coroutines.runBlocking
import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class StagingIntegrationTest {
    @get:Rule val compose=createAndroidComposeRule<MainActivity>()
    private val args get()=InstrumentationRegistry.getArguments()
    private fun origin()=requireNotNull(args.getString("origin"))
    private fun key()=requireNotNull(args.getString("operator"))
    private fun waitText(text:String) {
        compose.waitUntil(30_000){compose.onAllNodesWithText(text).fetchSemanticsNodes().isNotEmpty()}
    }
    private fun detailClick(tag:String) {
        compose.onNodeWithTag("subscription_detail").performScrollToNode(hasTestTag(tag))
        compose.onNodeWithTag(tag).performClick()
    }

    @Test fun nativeUiLoadsRealProjectsAndPlans() {
        assertTrue(compose.activity.window.attributes.flags and WindowManager.LayoutParams.FLAG_SECURE != 0)
        compose.onNodeWithTag("import_connection_profile").assertExists()
        compose.onNodeWithTag("server").assertDoesNotExist()
        compose.onNodeWithTag("token").assertDoesNotExist()
        compose.onNodeWithTag("login_content").performScrollToNode(hasTestTag("manual_login"))
        compose.onNodeWithTag("manual_login").performClick()
        compose.onNodeWithText("Выбрать сертификат сервера").assertDoesNotExist()
        compose.onNodeWithTag("server").performTextInput(origin())
        compose.onNodeWithTag("token").performTextInput(key())
        compose.onNodeWithTag("connect").performScrollTo().performClick()
        compose.waitUntil(30_000){compose.onAllNodesWithTag("project_raschet").fetchSemanticsNodes().isNotEmpty()}
        compose.onNodeWithTag("project_raschet").performClick()
        compose.waitUntil(30_000){compose.onAllNodesWithText("Тарифы").fetchSemanticsNodes().isNotEmpty()}
        compose.onNodeWithText("Тарифы").performClick()
        compose.onNodeWithText("299,00 ₽").assertExists()
        compose.onNodeWithText("Подписки").performClick()
        val name="QA магазин "+Contract.newId().take(8)
        compose.onNodeWithTag("project_content").performScrollToNode(hasText("Создать подписку"))
        compose.onNodeWithText("Создать подписку").performClick()
        compose.onNodeWithTag("project_content").performScrollToNode(hasTestTag("new_customer_name"))
        compose.onNodeWithTag("new_customer_name").performTextInput(name)
        compose.onNodeWithTag("customer_id").assertDoesNotExist()
        compose.onNodeWithTag("project_content").performScrollToNode(hasTestTag("create_subscription"))
        compose.onNodeWithTag("create_subscription").performClick()
        waitText("Подписка создана")
        compose.onNodeWithTag("subscription_detail").performScrollToNode(hasTestTag("customer_label"))
        compose.onNodeWithTag("customer_label").assertTextContains(name)
        compose.onNodeWithTag("subscription_detail").performScrollToNode(hasTestTag("subscription_action_activation"))
        compose.onNodeWithTag("subscription_action_activation").assertExists()
        compose.onNodeWithTag("subscription_action_download").assertExists()
        detailClick("issue_trial")
        compose.onNodeWithText("Выдать пробный доступ?").assertExists()
        compose.onNodeWithText("Отмена").performClick()
        detailClick("issue_trial")
        compose.onNodeWithText("Подтвердить").performClick()
        waitText("Код активации создан")
        compose.onNodeWithTag("subscription_detail").performScrollToNode(hasTestTag("share_activation"))
        compose.onNodeWithTag("share_activation").assertIsEnabled()
        compose.onNodeWithTag("issue_trial").assertDoesNotExist()
        detailClick("revoke_activation")
        compose.onNodeWithText("Подтвердить").performClick()
        waitText("Код отозван")
        compose.onNodeWithTag("share_activation").assertDoesNotExist()

        detailClick("subscription_action_grant")
        repeat(2){
            detailClick("payment_plan")
            compose.onNodeWithText("1 месяц · 299,00 ₽").performClick()
            detailClick("confirm_payment")
            compose.onNodeWithText("Подтвердить").performClick()
            waitText("Начисление подтверждено")
            compose.waitUntil(30_000){compose.onAllNodes(hasTestTag("payment_plan") and isEnabled()).fetchSemanticsNodes().isNotEmpty()}
            compose.onNodeWithTag("payment_plan").assertTextContains("Выбрать")
        }
        detailClick("subscription_action_activation")
        detailClick("issue_paid")
        compose.onNodeWithText("Подтвердить").performClick()
        waitText("Код активации создан")
        runBlocking{
            val api=DeliveryApi(origin(),key(),true).openSession()
            try{
                val subscription=api.desk("raschet",name).single()
                val payments=api.paymentPage(subscription.id)
                assertEquals(2,payments.size)
                assertEquals(2,payments.map{it.id}.distinct().size)
                assertTrue(payments.all{it.plan=="month" && it.amount==29900L})
                val ordered=payments.sortedBy{it.startsAt}
                assertEquals(ordered.first().endsAt,ordered.last().startsAt)
                val codes=api.activations(subscription.id)
                assertTrue(codes.single{it.trial}.revoked)
                assertFalse(codes.single{!it.trial}.revoked)
            }finally{api.closeSession()}
        }
        detailClick("subscription_action_history")
        compose.onNodeWithTag("subscription_detail").performScrollToNode(hasText("Данные подписки"))
        compose.onNodeWithText("Данные подписки").assertExists()
        compose.onNodeWithTag("logout").performClick()
        compose.onNodeWithTag("manual_login").assertExists()
        compose.onNodeWithTag("token").assertDoesNotExist()
        compose.onNodeWithTag("saved_connect").assertDoesNotExist()
    }

    @Test fun nativeTransportAgainstRealDatabase() = runBlocking {
        val api=DeliveryApi(origin(),key(),true).openSession()
        val project="native_"+Contract.newId().replace("-","").take(12)
        val customer=Contract.newId()
        val subscription=Contract.newId()
        assertTrue(api.projects().any{it.code=="raschet"})
        api.createProject(project,"Native integration","dev.ventry."+project)
        api.createPlan(project,"month",12300)
        val plan=api.plans(project).single()
        assertEquals(12300L,plan.kopecks)
        api.createSubscription(project,subscription,customer)
        api.bind(subscription,Contract.newId(),null,Contract.newId())
        val event=Contract.newId()
        api.grant(subscription,event,plan,12300)
        val first=api.subscription(subscription)
        api.grant(subscription,event,plan,12300)
        val replay=api.subscription(subscription)
        assertEquals("active",first.status)
        assertEquals(first.validUntil,replay.validUntil)
        val history=api.history(subscription)
        assertEquals(1,history.lines.count{it.detail.endsWith(event)})
        assertEquals(12300L,history.payments.single().amount)
        assertEquals(event,history.payments.single().id)
        assertEquals(12300L,SubscriptionDesk.payments(history.payments,7,java.time.Instant.now(),java.time.ZoneId.of("UTC")).confirmed)
        assertTrue(api.subscriptions(project).all{it.product==project})
        val card=api.customer(customer)
        assertNull(card.name)
        assertEquals("Native shop",api.renameCustomer(customer,"Native shop",card.revision).name)
        assertEquals(subscription,api.desk(project,"Native shop").single().id)
        assertEquals(12300L,api.revenue(project,7).confirmed)
        assertEquals(event,api.paymentPage(subscription).single().id)
        assertFalse(api.projects().single{it.code==project}.releaseAvailable)
        val code=api.issueActivation(subscription,Contract.newId(),false)
        assertTrue(Contract.token(code.code))
        val activation=api.activations(subscription).single()
        assertFalse(activation.consumed)
        api.revokeActivation(subscription,activation.id)
        assertTrue(api.activations(subscription).single().revoked)
        val release=api.release("raschet")
        assertTrue(Contract.token(release.sha))
        try { api.issue(subscription,Contract.newId(),release.sha); fail("Unapproved product issued APK") }
        catch(e:DeliveryApi.Failure){assertEquals(409,e.status)}
        try { DeliveryApi(origin(),"0".repeat(64),true).projects(); fail("Invalid token accepted") }
        catch(e:DeliveryApi.Failure){assertEquals(401,e.status)}
        api.closeSession()
        try{api.projects();fail("Revoked session accepted")}catch(e:DeliveryApi.Failure){assertEquals(401,e.status)}
    }
}
