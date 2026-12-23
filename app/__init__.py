"""角色生日倒计时的实现模块。

根目录只保留入口 main.py，其余逻辑都在这个包里：
    window.py          界面组装
    theme.py           配色与字号
    remainDays.py      剩余天数与倒计时计算
    fileOperations.py  data/ 的读写
    paths.py           程序与数据目录定位
    translator.py      多语言文案
    appInfo.py         版本号与仓库地址

补充说明：
- 本文件是 Python 包的初始化文件，只定义包级 docstring，不导入子模块、不
  执行初始化副作用，也不统一重导出公共 API；调用方需按需显式导入具体子模块。
- 其余子模块的职责还包括：clock.py 统一时钟与开发者测试时间；defaultData.py
  内置默认角色数据；settings.py 保存界面语言设置；userData.py 首次启动迁移与
  初始化；mitLicense.py 许可证文本；characterTransfer.py 角色数据导出/导入；
  wheelPicker.py 滚轮选择控件；calendarView.py 生日日历窗口（按真实公历日期标注角色）。
- 子模块之间通常使用相对导入（例如 from . import paths），因此应按包
  ``app`` 导入使用，而不是把 app 目录直接加入搜索路径后以顶层模块方式加载。
- 桌面界面由 Tkinter 提供，文案资源从程序目录下 data/lang/*.json 读取，用户
  数据则通过 paths.py 定位到当前用户的可写目录；本初始化文件本身不触碰
  文件系统、环境变量或界面对象。
"""
