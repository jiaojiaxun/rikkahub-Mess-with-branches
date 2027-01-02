#!/usr/bin/env python3
# -*- coding: utf-8 -*-
'''batch545: 实时通知（Live Update + 生成完成）整批修正。

审查出来的四类问题，全部在这一批落地：

P0  Android 8..12 上通知静默失效
    NotificationUtil.hasNotificationPermission 无条件查 POST_NOTIFICATIONS，
    该权限 API 33 才有；8..12 上 checkSelfPermission 一律返回 DENIED，
    notify() 直接 return false —— 实时通知与完成通知在老机型上等于没做。
    改成 33 以下用 areNotificationsEnabled()。

P1  进度通知和前台服务抢同一个通知位，收尾时把服务通知一起撤了
    两边都用 id 2002，但 ChatNotificationManager 在自己收尾时直接 cancel(2002)；
    此时服务可能还活着（图片生成占用外部 hold），前台通知被撤掉就再也不回来。
    改成：进度与占位都由 ChatGenerationForegroundService 用同一个 id 构建/更新，
    收尾时服务还需要就还原占位文案，只有服务也不要了才 cancel。

P1  并发会话互相顶
    固定 id 意味着 A 结束会撤掉 B 的进度；完成通知固定 id=1，后一个顶掉前一个。
    改成：进度侧维护每会话快照，显示最新的那个；全部结束才收通知位。
    完成通知按 conversationId 分槽（20000 + 1024 槽位）。

P1/P2 文案硬编码中文、通道名张冠李戴、被取消的生成也推「已完成」
    文案全部走 strings.xml（en / zh / zh-rTW 三份）；
    完成通道用自己的名字；ChatService 只在正常结束（completionCause 为空）时才给预览。

P3  回到前台不收进度、PendingIntent 撞号点开错会话、通知点击叠页、预览被单行省略。

每处改动都带 rh545 标记，重复执行只会打印 already applied。
'''

import io
import os
import sys

BATCH_PREFIX = 'rh545'

F_NOTIF = 'app/src/main/java/me/rerere/rikkahub/utils/NotificationUtil.kt'
F_MGR = 'app/src/main/java/me/rerere/rikkahub/service/ChatNotificationManager.kt'
F_FGS = 'app/src/main/java/me/rerere/rikkahub/service/ChatGenerationForegroundService.kt'
F_SVC = 'app/src/main/java/me/rerere/rikkahub/service/ChatService.kt'
F_APP = 'app/src/main/java/me/rerere/rikkahub/RikkaHubApp.kt'
F_ROUTE = 'app/src/main/java/me/rerere/rikkahub/RouteActivity.kt'
F_STR_EN = 'app/src/main/res/values/strings.xml'
F_STR_ZH = 'app/src/main/res/values-zh/strings.xml'
F_STR_TW = 'app/src/main/res/values-zh-rTW/strings.xml'
F_MARKERS = 'scripts/verify_apk_markers.py'

FAILS = []

# ---------------------------------------------------------------- P0 权限判断

NOTIF_OLD = '''    fun hasNotificationPermission(context: Context): Boolean {
        return ActivityCompat.checkSelfPermission(
            context,
            Manifest.permission.POST_NOTIFICATIONS
        ) == PackageManager.PERMISSION_GRANTED
    }'''

NOTIF_NEW = '''    fun hasNotificationPermission(context: Context): Boolean {
        // rh545: POST_NOTIFICATIONS 是 API 33 才引入的权限。在 26..32 上
        // checkSelfPermission 对它一律返回 DENIED，照抄新系统写法会让所有
        // 聊天通知在老机型上被静默丢掉（发送端还以为发出去了）。
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.TIRAMISU) {
            return NotificationManagerCompat.from(context).areNotificationsEnabled()
        }
        return ActivityCompat.checkSelfPermission(
            context,
            Manifest.permission.POST_NOTIFICATIONS
        ) == PackageManager.PERMISSION_GRANTED
    }'''

# ------------------------------------------------- 通知管理器整文件重写

MANAGER_KT = '''package me.rerere.rikkahub.service

import android.app.Application
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.SystemClock
import androidx.core.app.NotificationCompat
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.ProcessLifecycleOwner
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.launch
import me.rerere.ai.ui.UIMessage
import me.rerere.ai.ui.UIMessagePart
import me.rerere.rikkahub.AppScope
import me.rerere.rikkahub.CHAT_COMPLETED_NOTIFICATION_CHANNEL_ID
import me.rerere.rikkahub.R
import me.rerere.rikkahub.RouteActivity
import me.rerere.rikkahub.data.datastore.SettingsStore
import me.rerere.rikkahub.data.event.AppEvent
import me.rerere.rikkahub.data.event.AppEventBus
import me.rerere.rikkahub.utils.NotificationUtil
import me.rerere.rikkahub.utils.cancelNotification
import me.rerere.rikkahub.utils.sendNotification
import java.util.concurrent.ConcurrentHashMap
import kotlin.uuid.Uuid

// Live Update 通知节流间隔
private const val LIVE_UPDATE_NOTIFICATION_THROTTLE_MS = 1000L

// rh545: 完成通知改成按会话分槽。原来固定 notificationId = 1，
// 第二个会话结束时会把第一个的结果顶掉，用户只能看到最后一条。
private const val CHAT_DONE_NOTIFICATION_BASE = 20000
private const val CHAT_DONE_NOTIFICATION_SLOTS = 1024

// rh545: 每个会话最近一次的进度快照。并发时会话之间不互相覆盖，
// 通知位始终显示最近更新的那个会话。
private data class LiveSnapshot(
    val senderName: String,
    val chipText: String,
    val statusText: String,
    val contentText: String,
    val updatedAt: Long,
)

/**
 * 订阅 [AppEventBus] 上的聊天生成事件,负责后台生成相关的系统通知
 * (Live Update 进度通知和生成完成通知)。
 *
 * rh545: 进度通知与 ChatGenerationForegroundService 共用同一个通知位，
 * 由服务侧构建与更新，避免出现两条「正在生成」；收尾时服务还活着就还原占位文案。
 * 文案全部走 strings.xml，不再硬编码中文。
 */
class ChatNotificationManager(
    private val context: Application,
    appScope: AppScope,
    eventBus: AppEventBus,
    private val settingsStore: SettingsStore,
) {
    private val isForeground = MutableStateFlow(false)
    private val liveUpdateLastSentAt = ConcurrentHashMap<Uuid, Long>()
    private val liveSnapshots = ConcurrentHashMap<Uuid, LiveSnapshot>()

    init {
        appScope.launch {
            ProcessLifecycleOwner.get().lifecycle.addObserver(
                LifecycleEventObserver { _, event ->
                    when (event) {
                        Lifecycle.Event.ON_START -> {
                            isForeground.value = true
                            // rh545: 回到前台立刻收掉进度；否则用户已经盯着聊天页，
                            // 通知栏还挂着「正在思考」，要等这次生成结束才消失。
                            hideLiveUpdate()
                        }
                        Lifecycle.Event.ON_STOP -> isForeground.value = false
                        else -> {}
                    }
                }
            )
        }
        appScope.launch(Dispatchers.Default) {
            eventBus.events.collect { event ->
                when (event) {
                    is AppEvent.ChatGenerationUpdate -> handleGenerationUpdate(event)
                    is AppEvent.ChatGenerationEnded -> handleGenerationEnded(event)
                    else -> {}
                }
            }
        }
    }

    private fun handleGenerationUpdate(event: AppEvent.ChatGenerationUpdate) {
        if (isForeground.value) return
        val displaySetting = settingsStore.settingsFlow.value.displaySetting
        if (!displaySetting.enableNotificationOnMessageGeneration) return
        if (!displaySetting.enableLiveUpdateNotification) return
        if (!NotificationUtil.hasNotificationPermission(context)) return

        val now = SystemClock.elapsedRealtime()
        val lastSentAt = liveUpdateLastSentAt[event.conversationId]
        if (lastSentAt != null && now - lastSentAt < LIVE_UPDATE_NOTIFICATION_THROTTLE_MS) return
        liveUpdateLastSentAt[event.conversationId] = now

        liveSnapshots[event.conversationId] = buildSnapshot(event.lastMessage, event.senderName, now)
        renderLiveUpdate()
    }

    private fun handleGenerationEnded(event: AppEvent.ChatGenerationEnded) {
        liveSnapshots.remove(event.conversationId)
        liveUpdateLastSentAt.remove(event.conversationId)

        // rh545: 还有别的会话在生成时，只把通知位换成它的内容，不能直接收掉，
        // 否则并发生成里先结束的那个会话会把另一个会话的进度条一起抹掉。
        // 前台时不重绘：此刻用户就在聊天页，不该再冒出一条进度通知。
        if (liveSnapshots.isEmpty() || isForeground.value) {
            hideLiveUpdate()
        } else {
            renderLiveUpdate()
        }

        val contentPreview = event.contentPreview ?: return
        if (isForeground.value) return
        if (!settingsStore.settingsFlow.value.displaySetting.enableNotificationOnMessageGeneration) return
        sendGenerationDoneNotification(event.conversationId, event.senderName, contentPreview)
    }

    // rh545: 通知位只有一个，并发时显示最近更新的会话，并在副标题里说明还有几个。
    private fun renderLiveUpdate() {
        val current = liveSnapshots.entries.maxByOrNull { it.value.updatedAt } ?: return
        val conversationId = current.key
        val snapshot = current.value
        val statusText = if (liveSnapshots.size > 1) {
            snapshot.statusText + " · " + context.getString(R.string.rh545_live_multi, liveSnapshots.size)
        } else {
            snapshot.statusText
        }
        ChatGenerationForegroundService.postProgress(
            context = context,
            title = snapshot.senderName,
            text = snapshot.contentText,
            subText = statusText,
            chipText = snapshot.chipText,
            contentIntent = getPendingIntent(context, conversationId),
        )
    }

    private fun hideLiveUpdate() {
        // rh545: 服务还活着（图片生成也会占着它）时不能撤它的前台通知，
        // 只能把同一个通知位还原成占位文案。
        if (ChatGenerationForegroundService.isWanted()) {
            ChatGenerationForegroundService.postIdle(context)
        } else {
            context.cancelNotification(ChatGenerationForegroundService.NOTIFICATION_ID)
        }
    }

    private fun buildSnapshot(lastMessage: UIMessage, senderName: String, now: Long): LiveSnapshot {
        val (chipText, statusText, contentText) = determineNotificationContent(lastMessage.parts)
        return LiveSnapshot(
            senderName = senderName,
            chipText = chipText,
            statusText = statusText,
            contentText = contentText,
            updatedAt = now,
        )
    }

    private fun sendGenerationDoneNotification(
        conversationId: Uuid,
        senderName: String,
        contentPreview: String
    ) {
        context.sendNotification(
            channelId = CHAT_COMPLETED_NOTIFICATION_CHANNEL_ID,
            notificationId = chatDoneNotificationId(conversationId)
        ) {
            title = senderName
            content = contentPreview
            autoCancel = true
            category = NotificationCompat.CATEGORY_MESSAGE
            // rh545: 200 字预览用单行会被省略号吃掉，改成 BigText 才看得全。
            useBigTextStyle = true
            contentIntent = getPendingIntent(context, conversationId)
        }
    }

    // rh545: 会话之间不再抢同一个 id；1024 个槽位，两个会话撞号可以忽略。
    private fun chatDoneNotificationId(conversationId: Uuid): Int =
        CHAT_DONE_NOTIFICATION_BASE + (conversationId.hashCode() and (CHAT_DONE_NOTIFICATION_SLOTS - 1))

    private fun determineNotificationContent(parts: List<UIMessagePart>): Triple<String, String, String> {
        val lastReasoning = parts.filterIsInstance<UIMessagePart.Reasoning>().lastOrNull()
        val lastTool = parts.filterIsInstance<UIMessagePart.Tool>().lastOrNull()
        val lastText = parts.filterIsInstance<UIMessagePart.Text>().lastOrNull()

        return when {
            lastTool != null && !lastTool.isExecuted -> {
                val toolName = lastTool.toolName.substringAfterLast("__")
                Triple(
                    context.getString(R.string.rh545_live_chip_tool),
                    context.getString(R.string.rh545_live_status_tool, toolName),
                    lastTool.input.take(100),
                )
            }
            lastReasoning != null && lastReasoning.finishedAt == null -> {
                Triple(
                    context.getString(R.string.rh545_live_chip_thinking),
                    context.getString(R.string.rh545_live_status_thinking),
                    lastReasoning.reasoning.takeLast(200),
                )
            }
            lastText != null -> {
                Triple(
                    context.getString(R.string.rh545_live_chip_writing),
                    context.getString(R.string.rh545_live_status_writing),
                    lastText.text.takeLast(200),
                )
            }
            else -> {
                Triple(
                    context.getString(R.string.rh545_live_chip_writing),
                    context.getString(R.string.rh545_live_status_generating),
                    "",
                )
            }
        }
    }

    private fun getPendingIntent(context: Context, conversationId: Uuid): PendingIntent {
        val intent = Intent(context, RouteActivity::class.java).apply {
            flags = Intent.FLAG_ACTIVITY_CLEAR_TOP or Intent.FLAG_ACTIVITY_SINGLE_TOP
            // rh545: data 参与 PendingIntent 的身份判定。只靠 extras 区分会话时，
            // 两个会话一旦 hashCode 相同，FLAG_UPDATE_CURRENT 会让先发的通知点开错的会话。
            data = Uri.parse("rikkahub://chat/" + conversationId)
            putExtra("conversationId", conversationId.toString())
        }
        return PendingIntent.getActivity(
            context,
            conversationId.hashCode(),
            intent,
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT
        )
    }
}
'''

# ------------------------------------------------- 前台服务：共用通知位

FGS_IMPORT_OLD = '''import androidx.core.app.NotificationCompat
import androidx.core.app.ServiceCompat
import androidx.core.content.ContextCompat
import me.rerere.rikkahub.CHAT_LIVE_UPDATE_NOTIFICATION_CHANNEL_ID
import me.rerere.rikkahub.R'''

FGS_IMPORT_NEW = '''import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import androidx.core.app.ServiceCompat
import androidx.core.content.ContextCompat
import me.rerere.rikkahub.CHAT_LIVE_UPDATE_NOTIFICATION_CHANNEL_ID
import me.rerere.rikkahub.R
import me.rerere.rikkahub.RouteActivity'''

# rh545: 进度通知由调用方先判权限（ChatNotificationManager 里查），
# 这里 notify 只做更新；补上注解，免得 lint 把两处 MissingPermission 记成问题。
FGS_SUPPRESS_OLD = '''import android.app.PendingIntent'''

FGS_SUPPRESS_NEW = '''import android.annotation.SuppressLint
import android.app.PendingIntent'''

FGS_PROGRESS_OLD = '''        fun postProgress('''

FGS_PROGRESS_NEW = '''        @SuppressLint("MissingPermission")
        fun postProgress('''

FGS_IDLE_OLD = '''        fun postIdle(context: Context) {'''

FGS_IDLE_NEW = '''        @SuppressLint("MissingPermission")
        fun postIdle(context: Context) {'''

# 删掉实例版 buildLaunchPendingIntent 之后会留下三行空行，收成一行，别把编辑痕迹留在文件里。
FGS_GAP_OLD = '    }' + chr(10) * 4 + '    private fun acquireWakeLock() {'
FGS_GAP_NEW = '    }' + chr(10) * 2 + '    private fun acquireWakeLock() {'

FGS_START_OLD = '''    private fun startForegroundCompat(): Boolean = try {
        val notificationBuilder = NotificationCompat.Builder(this, CHAT_LIVE_UPDATE_NOTIFICATION_CHANNEL_ID)
            .setSmallIcon(R.drawable.small_icon)
            .setContentTitle(getString(R.string.notification_live_update_title))
            .setContentText(getString(R.string.app_name))
            .setContentIntent(buildLaunchPendingIntent())
            .setOngoing(true)
            .setOnlyAlertOnce(true)
            .setCategory(NotificationCompat.CATEGORY_PROGRESS)
            .setForegroundServiceBehavior(NotificationCompat.FOREGROUND_SERVICE_IMMEDIATE)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.VANILLA_ICE_CREAM) {
            notificationBuilder.setRequestPromotedOngoing(true)
        }
        if (Build.VERSION.SDK_INT >= 36) {
            notificationBuilder.setShortCriticalText(
                getString(R.string.notification_live_update_chip_thinking)
            )
        }
        val notification = notificationBuilder.build()'''

FGS_START_NEW = '''    private fun startForegroundCompat(): Boolean = try {
        // rh545: 占位通知与实时进度共用同一个构建函数（同一个通知位），
        // 否则服务占位和生成进度是两条口径不同的通知，来回互相覆盖。
        val notification = buildIdleNotification(this).build()'''

FGS_PI_OLD = '''    private fun buildLaunchPendingIntent(): PendingIntent = PendingIntent.getActivity(
        this,
        0,
        packageManager.getLaunchIntentForPackage(packageName),
        PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
    )'''

FGS_PI_NEW = ''''''

FGS_ID_OLD = '''        private const val NOTIFICATION_ID = 2002'''

FGS_ID_NEW = '''        // rh545: ChatNotificationManager 要用同一个通知位，别再复制一份数字常量。
        internal const val NOTIFICATION_ID = 2002'''

FGS_WANTED_OLD = '''        private fun wanted(): Boolean = shouldRun.get() || externalHolds.get() > 0'''

FGS_WANTED_NEW = '''        private fun wanted(): Boolean = shouldRun.get() || externalHolds.get() > 0

        // rh545: 服务是否还需要活着（聊天在生成，或图片生成等外部占用还挂着）。
        fun isWanted(): Boolean = wanted()

        /**
         * rh545: 实时进度直接更新服务自己的通知位。
         * 服务活着时这是一次「更新」，不会多出一条正在生成；服务还没起来时也能显示，
         * 之后 startForeground 用同一个 id 接管。
         */
        fun postProgress(
            context: Context,
            title: String,
            text: String,
            subText: String?,
            chipText: String?,
            contentIntent: PendingIntent?,
        ) {
            val builder = NotificationCompat.Builder(context, CHAT_LIVE_UPDATE_NOTIFICATION_CHANNEL_ID)
                .setSmallIcon(R.drawable.small_icon)
                .setContentTitle(title)
                .setContentText(text)
                .setStyle(NotificationCompat.BigTextStyle().bigText(text))
                .setOngoing(true)
                .setOnlyAlertOnce(true)
                .setCategory(NotificationCompat.CATEGORY_PROGRESS)
                .setForegroundServiceBehavior(NotificationCompat.FOREGROUND_SERVICE_IMMEDIATE)
            subText?.let { builder.setSubText(it) }
            contentIntent?.let { builder.setContentIntent(it) }
            builder.applyPromotionHints(chipText)
            NotificationManagerCompat.from(context).notify(NOTIFICATION_ID, builder.build())
        }

        /**
         * rh545: 进度结束后把同一个通知位还原成服务占位文案。
         * 服务还在跑（例如图片生成仍占着外部 hold）时直接 cancel 会把它自己的
         * 前台通知撤掉，用户就再也看不到「还在跑」。
         */
        fun postIdle(context: Context) {
            if (!wanted()) return
            NotificationManagerCompat.from(context).notify(
                NOTIFICATION_ID,
                buildIdleNotification(context).build(),
            )
        }

        private fun buildIdleNotification(context: Context): NotificationCompat.Builder =
            NotificationCompat.Builder(context, CHAT_LIVE_UPDATE_NOTIFICATION_CHANNEL_ID)
                .setSmallIcon(R.drawable.small_icon)
                .setContentTitle(context.getString(R.string.notification_live_update_title))
                .setContentText(context.getString(R.string.app_name))
                .setContentIntent(buildLaunchPendingIntent(context))
                .setOngoing(true)
                .setOnlyAlertOnce(true)
                .setCategory(NotificationCompat.CATEGORY_PROGRESS)
                .setForegroundServiceBehavior(NotificationCompat.FOREGROUND_SERVICE_IMMEDIATE)
                .applyPromotionHints(context.getString(R.string.notification_live_update_chip_thinking))

        private fun NotificationCompat.Builder.applyPromotionHints(
            chipText: String?
        ): NotificationCompat.Builder {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.VANILLA_ICE_CREAM) {
                setRequestPromotedOngoing(true)
            }
            if (Build.VERSION.SDK_INT >= 36 && !chipText.isNullOrEmpty()) {
                setShortCriticalText(chipText)
            }
            return this
        }

        private fun buildLaunchPendingIntent(context: Context): PendingIntent = PendingIntent.getActivity(
            context,
            0,
            // rh545: 取不到启动 Intent 时退回到 RouteActivity，别把空指针留到点击那一刻。
            context.packageManager.getLaunchIntentForPackage(context.packageName)
                ?: Intent(context, RouteActivity::class.java),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
        )'''

# ------------------------------------------------- 只推真正完成的

SVC_OLD = '''                                contentPreview = preview,'''

SVC_NEW = '''                                // rh545: 被取消（用户 Stop / 被新消息顶掉）或异常结束时，
                                // 这条只是一段残句，不能当成「回复已生成」推出去。
                                contentPreview = if (completionCause == null) preview else null,'''

# ------------------------------------------------- 完成通道用自己的名字

APP_OLD = '''            .Builder(CHAT_COMPLETED_NOTIFICATION_CHANNEL_ID, NotificationManagerCompat.IMPORTANCE_DEFAULT)
            .setName(getString(R.string.notification_channel_chat_live_update))'''

APP_NEW = '''            .Builder(CHAT_COMPLETED_NOTIFICATION_CHANNEL_ID, NotificationManagerCompat.IMPORTANCE_DEFAULT)
            // rh545: 这是「生成完成」通道，之前借用了进度通道的名字，
            // 系统通知设置里会出现两个同名条目。
            .setName(getString(R.string.rh545_channel_chat_completed))'''

# ------------------------------------------------- 通知点击不叠页

ROUTE_OLD = '''        intent.getStringExtra("conversationId")?.let { text ->
            navStack?.add(Screen.Chat(text))
            intent.removeExtra("conversationId")
        }'''

ROUTE_NEW = '''        intent.getStringExtra("conversationId")?.let { text ->
            // rh545: 连点通知不该把同一个会话叠成好几层 Chat 页。
            navStack?.let { stack ->
                if (stack.lastOrNull() != Screen.Chat(text)) stack.add(Screen.Chat(text))
            }
            intent.removeExtra("conversationId")
        }'''

# ------------------------------------------------- 文案

STR_EN = '''    <string name="rh545_channel_chat_completed">Chat generation finished</string>
    <string name="rh545_live_chip_tool">Tool</string>
    <string name="rh545_live_chip_thinking">Thinking</string>
    <string name="rh545_live_chip_writing">Writing</string>
    <string name="rh545_live_status_tool" formatted="true">Calling tool: %1$s</string>
    <string name="rh545_live_status_thinking">Thinking</string>
    <string name="rh545_live_status_writing">Writing reply</string>
    <string name="rh545_live_status_generating">Generating</string>
    <string name="rh545_live_multi" formatted="true">%1$d chats generating</string>
'''

STR_ZH = '''    <string name="rh545_channel_chat_completed">聊天生成完成</string>
    <string name="rh545_live_chip_tool">工具</string>
    <string name="rh545_live_chip_thinking">思考中</string>
    <string name="rh545_live_chip_writing">写回复</string>
    <string name="rh545_live_status_tool" formatted="true">调用工具：%1$s</string>
    <string name="rh545_live_status_thinking">正在思考</string>
    <string name="rh545_live_status_writing">正在写回复</string>
    <string name="rh545_live_status_generating">聊天生成中</string>
    <string name="rh545_live_multi" formatted="true">共 %1$d 个会话在生成</string>
'''

STR_TW = '''    <string name="rh545_channel_chat_completed">聊天生成完成</string>
    <string name="rh545_live_chip_tool">工具</string>
    <string name="rh545_live_chip_thinking">思考中</string>
    <string name="rh545_live_chip_writing">寫回覆</string>
    <string name="rh545_live_status_tool" formatted="true">呼叫工具：%1$s</string>
    <string name="rh545_live_status_thinking">正在思考</string>
    <string name="rh545_live_status_writing">正在撰寫回覆</string>
    <string name="rh545_live_status_generating">聊天生成中</string>
    <string name="rh545_live_multi" formatted="true">共 %1$d 個會話在生成</string>
'''

MARKER_ANCHOR = "    ('device model whitelist', '23117RK66C'),"
MARKER_INSERT = MARKER_ANCHOR + '''
    # rh545: 实时通知。一条在完成通道名（resources.arsc），一条在进度副标题（arsc）。
    ('rh545 chat completed channel', 'Chat generation finished'),
    ('rh545 live status tool', 'Calling tool: '),'''


def read(path):
    return io.open(path, encoding='utf-8').read()


def write(path, text):
    folder = os.path.dirname(path)
    if folder and not os.path.isdir(folder):
        os.makedirs(folder)
    io.open(path, 'w', encoding='utf-8').write(text)


def fail(msg):
    FAILS.append(msg)
    print('::error title=' + BATCH_PREFIX + '::' + msg)


def replace_once(root, rel, anchor, replacement, marker, label):
    path = os.path.join(root, rel)
    if not os.path.exists(path):
        fail(label + ': file missing ' + rel)
        return
    text = read(path)
    if marker in text:
        print(label + ': already applied')
        return
    count = text.count(anchor)
    if count != 1:
        fail(label + ': anchor count=' + str(count) + ' in ' + rel)
        return
    write(path, text.replace(anchor, replacement, 1))
    print(label + ': ok')


def rewrite_once(root, rel, content, sanity, label):
    '''整文件重写：先确认目标文件还是认识的那一版，再覆盖。'''
    path = os.path.join(root, rel)
    if not os.path.exists(path):
        fail(label + ': file missing ' + rel)
        return
    text = read(path)
    if BATCH_PREFIX in text:
        print(label + ': already applied')
        return
    if sanity not in text:
        fail(label + ': unexpected file shape (missing ' + sanity + ')')
        return
    write(path, content)
    print(label + ': rewritten ' + rel)


def append_strings(root, rel, block, label):
    path = os.path.join(root, rel)
    if not os.path.exists(path):
        fail(label + ': file missing ' + rel)
        return
    text = read(path)
    if 'rh545_live_status_generating' in text:
        print(label + ': already applied')
        return
    if text.count('</resources>') != 1:
        fail(label + ': </resources> count=' + str(text.count('</resources>')))
        return
    write(path, text.replace('</resources>', block + '</resources>', 1))
    print(label + ': ok')


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else os.getcwd()
    print('rh545 root=' + root)

    replace_once(root, F_NOTIF, NOTIF_OLD, NOTIF_NEW, 'rh545: POST_NOTIFICATIONS', 'permission-gate')

    rewrite_once(root, F_MGR, MANAGER_KT, 'class ChatNotificationManager(', 'notification-manager')

    replace_once(root, F_FGS, FGS_IMPORT_OLD, FGS_IMPORT_NEW, 'rh545: 实时进度直接更新服务', 'fgs-imports')
    replace_once(root, F_FGS, FGS_START_OLD, FGS_START_NEW, 'buildIdleNotification(this).build()', 'fgs-start')
    replace_once(root, F_FGS, FGS_PI_OLD, FGS_PI_NEW, 'buildLaunchPendingIntent(context)', 'fgs-drop-instance-pi')
    replace_once(root, F_FGS, FGS_ID_OLD, FGS_ID_NEW, 'internal const val NOTIFICATION_ID', 'fgs-id')
    replace_once(root, F_FGS, FGS_WANTED_OLD, FGS_WANTED_NEW, 'fun postProgress(', 'fgs-helpers')
    replace_once(root, F_FGS, FGS_SUPPRESS_OLD, FGS_SUPPRESS_NEW, 'import android.annotation.SuppressLint', 'fgs-suppress-import')
    replace_once(root, F_FGS, FGS_PROGRESS_OLD, FGS_PROGRESS_NEW,
                 '@SuppressLint("MissingPermission")' + chr(10) + '        fun postProgress(', 'fgs-suppress-progress')
    replace_once(root, F_FGS, FGS_IDLE_OLD, FGS_IDLE_NEW,
                 '@SuppressLint("MissingPermission")' + chr(10) + '        fun postIdle(context: Context) {', 'fgs-suppress-idle')
    replace_once(root, F_FGS, FGS_GAP_OLD, FGS_GAP_NEW, FGS_GAP_NEW, 'fgs-tidy-gap')

    replace_once(root, F_SVC, SVC_OLD, SVC_NEW, 'contentPreview = if (completionCause == null)', 'svc-ended-preview')

    replace_once(root, F_APP, APP_OLD, APP_NEW, 'rh545_channel_chat_completed', 'completed-channel-name')

    replace_once(root, F_ROUTE, ROUTE_OLD, ROUTE_NEW, 'stack.lastOrNull() != Screen.Chat(text)', 'route-no-duplicate')

    append_strings(root, F_STR_EN, STR_EN, 'strings-en')
    append_strings(root, F_STR_ZH, STR_ZH, 'strings-zh')
    append_strings(root, F_STR_TW, STR_TW, 'strings-tw')

    replace_once(root, F_MARKERS, MARKER_ANCHOR, MARKER_INSERT, 'rh545 chat completed channel', 'apk-markers')

    if FAILS:
        print('RESULT: PARTIAL (' + str(len(FAILS)) + ' failed)')
    else:
        print('RESULT: OK')
    return 0


if __name__ == '__main__':
    sys.exit(main())
