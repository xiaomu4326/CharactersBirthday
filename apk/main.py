"""APK 版入口：启动 Flet 应用。

根目录只保留入口 main.py；实现代码均在 app/ 包内（命名规则与桌面版 app/ 一致，采用 camelCase）：
- app/birthdayApp.py：BirthdayApp 控制器（组合各 Mixin、维护 state 并启动）
- app/homeView.py：主页控件、卡片/详情刷新、语言与时钟
- app/settingsViews.py：设置菜单、收藏管理、语言、开发者模式、关于
- app/characterViews.py：添加 / 修改 / 删除角色子页
- app/transferView.py：导出 / 导入角色数据页面与文件选择器
- app/characterActions.py：收藏、增删改、恢复初始设置、读回本地存储
- app/developer.py：开发者模式测试时间与底部控制条
- app/notifications.py：生日系统通知排期（AlarmManager）
- app/uiWidgets.py：通用页面骨架、按钮、搜索选择器与结果弹窗
- app/theme.py / constants.py / clock.py / birthdayCore.py / transfer.py / storage.py / data.py：主题、常量、时钟、日期逻辑、JSON 校验、存储与内嵌数据

职责与边界：
- 本文件只导入 Flet 与 app.birthdayApp.main，然后调用 ft.run(main) 把页面构建回调交给 Flet；
  这里不定义业务函数、不保存应用状态，也不在导入阶段读取本地存储。
- 主要符号：ft（Flet 运行时模块）和 main（由 BirthdayApp(page).run() 实现的页面入口回调）。
- 依赖：第三方包 flet，以及同级的 app.birthdayApp；后者会继续导入各功能 Mixin、内嵌数据与通知模块。
- 数据流/副作用：ft.run(main) 启动 Flet 事件循环，在页面就绪时调用 main(page)。BirthdayApp
  随即初始化状态与控件、挂载首页，并通过 page.run_task 启动每秒刷新、本地数据读回与通知权限请求。
"""
# Flet 提供页面对象、控件、事件循环与 run 启动函数。
import flet as ft

from app.birthdayApp import main

# 把页面构建回调交给 Flet；应用真正启动和状态初始化都发生在 main(page) 调用之后。
ft.run(main)
