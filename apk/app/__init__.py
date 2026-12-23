"""APK 版（Flet）的实现模块。

本文件是 app 包的入口说明与模块导览：导入 app 时只执行本段模块文档，不会在这里创建控件、
读取本地存储或主动导入下列子模块；实际的 Flet 启动入口是同级的 apk/main.py。

根目录只保留入口 main.py，其余逻辑都在这个包里（命名与桌面版 app/ 一致，采用 camelCase）：
    birthdayApp.py      控制器：组合各 Mixin、维护 state、启动应用
    homeView.py         主页控件、卡片/详情刷新、语言持久化与时钟
    settingsViews.py    设置菜单、收藏管理、语言、开发者入口、关于
    characterViews.py   添加 / 修改 / 删除角色子页
    transferView.py     导出 / 导入角色数据页面与文件选择器
    characterActions.py 收藏、增删改、恢复初始设置、启动读回存储
    developer.py        开发者模式测试时间与控制条
    notifications.py    生日系统通知排期
    calendarView.py     生日日历页（按真实公历日期标注角色生日）
    uiWidgets.py        通用 Flet 页面骨架/按钮/搜索选择器/弹窗
    theme.py            配色与字号
    constants.py        存储键、导出格式与通知参数
    clock.py            应用内时钟（开发者测试时间）
    birthdayCore.py     生日日期、倒计时、排序、搜索与提醒时间逻辑
    transfer.py         JSON 导出生成 / 导入校验
    storage.py          Flet 本地键值存储访问
    data.py             内嵌角色数据、三语翻译与 MIT 全文

分层与依赖方向：
- 控制器层：birthdayApp.py 按 Mixin 组装界面、角色操作、通知和开发者模式；各 Mixin 共享同一个
  BirthdayApp 实例上的 state、page 与控件引用。
- 界面层：homeView.py、settingsViews.py、characterViews.py、transferView.py、developer.py 和
  uiWidgets.py 负责 Flet 控件与页面交互。
- 基础层：theme.py、constants.py、clock.py 提供外观、存储键/通知参数与应用时钟；
  birthdayCore.py 负责日期与排序搜索；transfer.py 负责导入导出规则；storage.py 屏蔽 Flet
  新旧存储 API 的差异；data.py 是随包分发的初始数据快照。
- 数据流/副作用：data.py 中的 BIRTHDAYS、NAMES 会在进程内被角色操作修改，变化同时写入客户端
  存储；data.py 源文件本身不会被回写。通知由 notifications.py 排期，界面日期、排序与倒计时
  经 clock.py 取应用当前时间（提醒时刻仍按真实系统时钟），因此开发者模式可临时改变展示上的
  排序与倒计时，但不会改动角色数据或已按真实时间计算的系统闹钟。
"""
