"""MIT License 全文（与仓库根目录 LICENSE 文件完全一致）。

本模块集中保存应用许可证正文，供桌面版「关于」界面只读展示；打包分发时
也无需依赖外部 LICENSE 文件即可显示完整内容。MIT_LICENSE 按 UTF-8 文本
原样保存，包括所有空行与末尾换行，必须与仓库根目录的 LICENSE 文件逐字符
一致；如需调整许可证，必须同步更新两处，不能只改其中一份。

模块导入时只创建一个字符串常量，不读取文件、不访问网络，也没有函数或类。
调用方应原样展示该常量，不要裁剪空白、重新折行或作 HTML/格式转义。
"""

# 完整 MIT 许可证正文；三引号内每一行（含空行和结束前的换行）均为许可证数据。
MIT_LICENSE = """MIT License

Copyright (c) 2026 近江汐莉

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
"""
