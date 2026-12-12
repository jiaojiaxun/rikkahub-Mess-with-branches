package me.rerere.rikkahub.ui.theme

import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Shapes
import androidx.compose.ui.unit.dp

/**
 * iOS 26 Liquid Glass 的圆角体系：比 iOS 18 更圆、更「同心」。
 *
 * - 玻璃卡片 / 分组列表：26pt
 * - 悬浮导航栏 / 工具条：28pt（接近胶囊）
 * - 气泡：20pt
 * - Sheet：28pt
 *
 * 这里把 Material 的形状 token 映射到最接近的 iOS 26 值，所有使用
 * `MaterialTheme.shapes` 的组件会自动跟随。
 */
val IosShapes = Shapes(
    extraSmall = RoundedCornerShape(10.dp),
    small = RoundedCornerShape(14.dp),
    medium = RoundedCornerShape(18.dp),
    large = RoundedCornerShape(22.dp),
    extraLarge = RoundedCornerShape(26.dp),
    largeIncreased = RoundedCornerShape(28.dp),
    extraLargeIncreased = RoundedCornerShape(32.dp),
    extraExtraLarge = RoundedCornerShape(36.dp),
)

/** iOS 26 圆角常量，组件里直接引用，避免各页面各写一个 16.dp。 */
object IosRadius {
    /** 分组列表 / 玻璃卡片 */
    val card = 26.dp

    /** 大卡片、弹出层 */
    val sheet = 28.dp

    /** 聊天气泡 */
    val bubble = 20.dp

    /** 输入框胶囊 */
    val field = 26.dp
}

/** iOS 分组列表的行高与分隔线 inset。 */
object IosMetrics {
    val rowMinHeight = 44.dp
    val listHorizontalPadding = 16.dp
    val separatorInset = 16.dp

    /** 行首有图标时，分隔线让到文字起始位置：16 边距 + 24 图标 + 16 间距。 */
    val separatorInsetWithIcon = 56.dp

    /** 无标题分组的顶部留白，与有标题分组的标题上边距对齐。 */
    val untitledGroupTopGap = 16.dp
}
