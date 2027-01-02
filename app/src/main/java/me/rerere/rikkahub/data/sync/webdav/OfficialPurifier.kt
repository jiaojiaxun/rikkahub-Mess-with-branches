package me.rerere.rikkahub.data.sync.webdav

// rh573: 这里的 OfficialPurifier（"纯官方格式"导出用的净化器，492 行）已经整体删除。
//   保留这个只有声明的占位文件，是为了 scripts/patch_batch401_magazine_font.py：
//   它把本文件当锚点，文件不在就 exit(0)，会把它后面的 type / theme / strings 三步一起跳掉，
//   于是 SettingPreferencesUIPage 引用的 setting_display_page_chat_font_family_magazine 资源就不存在
//   —— run980 就是这么挂的（UNRESOLVED_REFERENCE，位置 SettingPreferencesUIPage.kt:539）。
//   文件里带着它自己的标记字符串 rh-batch401，401 一读就当成"已打过"直接 return，照常跑后面的步骤。
//   CI 的补丁链里 rh573 排在 401 之后，会把本文件也删掉，所以构建产物里没有任何 OfficialPurifier 代码。
internal object OfficialPurifierRemoved
