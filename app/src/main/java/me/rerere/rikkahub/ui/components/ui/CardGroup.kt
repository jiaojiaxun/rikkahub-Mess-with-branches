package me.rerere.rikkahub.ui.components.ui

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.LocalIndication
import androidx.compose.foundation.clickable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.LargeFlexibleTopAppBar
import androidx.compose.material3.ListItem
import androidx.compose.material3.ListItemColors
import androidx.compose.material3.ListItemDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ProvideTextStyle
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.Surface
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.unit.dp
import androidx.compose.ui.util.fastForEachIndexed
import me.rerere.hugeicons.HugeIcons
import me.rerere.hugeicons.stroke.ArrowRight01
import me.rerere.rikkahub.ui.theme.CustomColors
import me.rerere.rikkahub.ui.theme.IosMetrics
import me.rerere.rikkahub.ui.theme.IosRadius
import me.rerere.rikkahub.ui.theme.liquidGlass
import me.rerere.rikkahub.ui.theme.LocalDarkMode

/**
 * iOS「Inset Grouped List」（内嵌分组列表）。
 *
 * HIG 里的 Settings 样式由三部分组成：
 *  1. 页面底色 systemGroupedBackground
 *  2. 一个 10pt 圆角的白色卡片把所有行包在一起
 *  3. 行与行之间是一条从左侧 16pt 开始、0.5pt 的分隔线（不贯穿整行）
 *
 * 可点击的行右侧自动补一个 systemGray 的 chevron，这是 iOS 导航列表最直观的特征。
 */
private data class CardGroupItem(
    val onClick: (() -> Unit)?,
    val modifier: Modifier,
    val overlineContent: (@Composable () -> Unit)?,
    val headlineContent: @Composable () -> Unit,
    val supportingContent: (@Composable () -> Unit)?,
    val leadingContent: (@Composable () -> Unit)?,
    val trailingContent: (@Composable () -> Unit)?,
    val colors: ListItemColors?,
)

@DslMarker
private annotation class CardGroupDsl

@CardGroupDsl
interface CardGroupScope {
    fun item(
        onClick: (() -> Unit)? = null,
        modifier: Modifier = Modifier,
        overlineContent: (@Composable () -> Unit)? = null,
        supportingContent: (@Composable () -> Unit)? = null,
        leadingContent: (@Composable () -> Unit)? = null,
        trailingContent: (@Composable () -> Unit)? = null,
        colors: ListItemColors? = null,
        headlineContent: @Composable () -> Unit,
    )
}

private class CardGroupScopeImpl : CardGroupScope {
    val items = mutableListOf<CardGroupItem>()

    override fun item(
        onClick: (() -> Unit)?,
        modifier: Modifier,
        overlineContent: (@Composable () -> Unit)?,
        supportingContent: (@Composable () -> Unit)?,
        leadingContent: (@Composable () -> Unit)?,
        trailingContent: (@Composable () -> Unit)?,
        colors: ListItemColors?,
        headlineContent: @Composable () -> Unit,
    ) {
        items.add(
            CardGroupItem(
                onClick = onClick,
                modifier = modifier,
                overlineContent = overlineContent,
                headlineContent = headlineContent,
                supportingContent = supportingContent,
                leadingContent = leadingContent,
                trailingContent = trailingContent,
                colors = colors,
            )
        )
    }
}

@Composable
private fun CardGroupListItem(
    item: CardGroupItem,
    index: Int,
) {
    val interactionSource = remember { MutableInteractionSource() }

    Column(modifier = Modifier.fillMaxWidth()) {
        if (index > 0) {
            // iOS 分隔线：0.5pt，左侧让出 16pt（有图标时与文字对齐）
            HorizontalDivider(
                modifier = Modifier.padding(
                    start = if (item.leadingContent != null) IosMetrics.separatorInsetWithIcon else IosMetrics.separatorInset
                ),
                thickness = 0.5.dp,
                color = MaterialTheme.colorScheme.outlineVariant.copy(alpha = 0.6f),
            )
        }
        ListItem(
            headlineContent = item.headlineContent,
            modifier = item.modifier
                .fillMaxWidth()
                .heightIn(min = IosMetrics.rowMinHeight)
                .then(
                    if (item.onClick != null) {
                        Modifier.clickable(
                            interactionSource = interactionSource,
                            indication = LocalIndication.current,
                            onClick = item.onClick,
                        )
                    } else Modifier
                ),
            overlineContent = item.overlineContent,
            supportingContent = item.supportingContent,
            leadingContent = item.leadingContent,
            trailingContent = when {
                item.trailingContent != null -> item.trailingContent
                // 可点击但没有自定义 trailing 的行，补 iOS chevron
                item.onClick != null -> {
                    {
                        Icon(
                            imageVector = HugeIcons.ArrowRight01,
                            contentDescription = null,
                            tint = MaterialTheme.colorScheme.outline,
                            modifier = Modifier.size(18.dp),
                        )
                    }
                }
                else -> null
            },
            colors = item.colors ?: ListItemDefaults.colors(
                containerColor = androidx.compose.ui.graphics.Color.Transparent
            ),
        )
    }
}

@Composable
fun CardGroup(
    modifier: Modifier = Modifier,
    title: (@Composable () -> Unit)? = null,
    content: CardGroupScope.() -> Unit,
) {
    // Cache the scope across recompositions instead of allocating a fresh CardGroupScopeImpl
    // + N CardGroupItem records every time the parent recomposes. On dense pages (the
    // Local Tools toggle list has 30+ rows) the per-tap allocation churn raced the
    // Switch's 150ms thumb-slide for main-thread frames and animations dropped to a
    // visible <10 fps. Reusing the scope and clearing its items in place avoids the
    // churn without changing the public DSL.
    val scope = remember { CardGroupScopeImpl() }
    scope.items.clear()
    scope.content()

    Column(modifier = modifier) {
        if (title != null) {
            // iOS 分组标题：13pt、systemGray。中文不用英文全大写那套字距，
            // letterSpacing 保持 0，否则汉字会被拉散。
            ProvideTextStyle(MaterialTheme.typography.labelMedium) {
                Box(
                    modifier = Modifier.padding(
                        start = 16.dp,
                        top = 16.dp,
                        bottom = 8.dp,
                    )
                ) {
                    androidx.compose.runtime.CompositionLocalProvider(
                        androidx.compose.material3.LocalContentColor provides
                            MaterialTheme.colorScheme.onSurfaceVariant
                    ) {
                        title()
                    }
                }
            }
        } else {
            // 无标题分组补一段与标题等高的留白，否则它上下的节奏会从 32dp 掉到 16dp
            Spacer(modifier = Modifier.height(IosMetrics.untitledGroupTopGap))
        }
        // iOS 26：分组列表是一整块悬浮的液态玻璃卡片
        Box(
            modifier = Modifier
                .fillMaxWidth()
                .liquidGlass(shape = RoundedCornerShape(IosRadius.card)),
        ) {
            Column(modifier = Modifier.fillMaxWidth()) {
                scope.items.fastForEachIndexed { index, item ->
                    CardGroupListItem(item = item, index = index)
                }
            }
        }
    }
}

@Preview(showBackground = true, showSystemUi = true)
@Composable
private fun CardGroupPreview() {
    Scaffold(
        topBar = {
            LargeFlexibleTopAppBar(
                title = {
                    Text("Card Group")
                },
                colors = CustomColors.topBarColors,
            )
        },
        containerColor = MaterialTheme.colorScheme.background,
    ) { innerPadding ->
        Column(
            modifier = Modifier
                .padding(innerPadding)
                .fillMaxSize()
        ) {
            CardGroup(
                modifier = Modifier.padding(horizontal = 16.dp),
                title = { Text("ABOUT") },
            ) {
                item(
                    headlineContent = { Text("第一项") },
                )
                item(
                    headlineContent = { Text("第二项") },
                    supportingContent = { Text("支持文本") },
                )
                item(
                    onClick = {},
                    headlineContent = { Text("第三项") },
                )
            }
        }
    }
}
