"""应用元信息：桌面版的版本号与项目仓库地址。

本模块只保存两个字符串常量，导入时没有文件、网络或界面副作用。桌面版
在「关于」页读取 APP_VERSION 展示版本号，并用 GITHUB_URL 展示、在外部
浏览器中打开项目主页；修改或重置用户数据不会改动这里的值。

版本号同步约定：本文件 APP_VERSION 与 apk/pyproject.toml 的
project.version、移动端内嵌数据模块 apk/app/data.py 的 APP_VERSION
需要保持一致，发布新版本时应一并核对更新。
"""

# ---------- 应用元信息 ----------
# 应用版本号字符串；采用“主版本.次版本.修订号”形式，仅用于展示与打包信息核对。
APP_VERSION = "1.2.1"

# 项目 GitHub 仓库的 HTTPS 地址；只作为文本/链接目标，本模块本身不访问网络。
GITHUB_URL = "https://github.com/xiaomu4326/CharactersBirthday"
