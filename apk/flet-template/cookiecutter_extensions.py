"""Flet 自定义构建模板的 Cookiecutter/Jinja2 扩展：向模板暴露 pyproject 查询函数。

模块职责：在打包前的模板渲染阶段读取 Cookiecutter 上下文里传入的 pyproject 配置，让模板可按
点分路径查询工具配置并据此生成平台工程文件。本扩展本身不改写任何文件，只提供 Jinja 全局函数；
真正的条件判断、默认值选择与文本/配置写入由各模板在渲染时完成。

主要符号：
- FletExtension：继承 jinja2.ext.Extension，在初始化时向 Jinja 环境注册 get_pyproject；
- get_pyproject(context, setting)：带 @pass_context 的绑定方法，模板中写成 get_pyproject("...")。

依赖与接入：jinja2 的 Extension、pass_context；apk/flet-template/cookiecutter.json 的
_extensions 列出 "cookiecutter_extensions.FletExtension"，Cookiecutter 构建时据此加载本模块。
模板示例包括 android/app/build.gradle.kts 查询 tool.flet.android.min_sdk_version，以及
flet_generated.dart、windows/runner/flutter_window.cpp 查询 hide_window_on_start 等配置。

数据流：构建器把 pyproject.toml 解析结果放入 context["cookiecutter"]["pyproject"]，模板调用
get_pyproject 后按键路径逐层 .get；缺失时返回 None，由模板决定回退值。副作用：类初始化会修改
传入 Jinja environment 的 globals 字典；查询过程只读，不访问网络或磁盘。
"""
from jinja2 import pass_context
from jinja2.ext import Extension


class FletExtension(Extension):
    """为 Flet 模板环境注册 get_pyproject 的 Jinja2 扩展。

实例由 Cookiecutter 加载模板扩展时创建；__init__ 向环境注册全局函数，供构建前的模板渲染
表达式读取配置。扩展只负责注册与查询，不维护额外业务状态，也不执行构建或文件替换。
    """

    def __init__(self, environment):
        """初始化扩展并注册模板全局函数。

        参数 environment：Jinja2 Environment（由 Cookiecutter 在加载扩展时传入）。返回 None。
        先调用父类 Extension 的初始化，再把绑定的 self.get_pyproject 写入
        environment.globals["get_pyproject"]；同名全局若已存在会被覆盖。
        失败路径：environment 缺少可写 globals 或父类初始化失败时异常向外传播，不在此吞掉。
        副作用：原地修改 environment.globals。
        """
        super(FletExtension, self).__init__(environment)
        # 注册为 Jinja 全局函数；@pass_context 会在模板调用时自动注入上下文，模板无需手传 context。
        environment.globals["get_pyproject"] = self.get_pyproject

    @pass_context
    def get_pyproject(self, context, setting):
        """按点分路径读取构建模板上下文里的 pyproject 配置。

        参数：
        - context：由 @pass_context 自动注入的 Jinja 渲染上下文，模板调用时不显式传入；函数从
          context["cookiecutter"]["pyproject"] 取配置，缺失时按空字典处理。
        - setting：相对 pyproject 根部的点分键路径（如 "tool.flet.android.min_sdk_version"）；
          为空字符串或 None 等假值时直接返回整个 pyproject（无该配置时为空字典）。

        返回：找到的配置值，可以是字符串、数值、布尔、列表或字典，不做类型转换；路径中任意
        一级不存在或取到 None 时返回 None，供模板用 or/条件表达式提供默认值。
        失败路径：若 setting 是真值但不是字符串，或中间层值不是字典，后续 .split/.get 可能抛
        AttributeError 或 TypeError；这些编程性错误不捕获，由模板渲染阶段暴露。无 I/O、
        不修改配置对象。
        """
        # Cookiecutter 把 pyproject 的解析结果放在 cookiecutter.pyproject；上下文缺项时退化为 {}。
        pyproject = context.get("cookiecutter", {}).get("pyproject", {})

        # 传入空字符串等假值时返回整份 pyproject，便于模板查看全部配置。
        if not setting:
            return pyproject

        d = pyproject
        # 按 "tool" → "flet" → ... 逐层查找；某层缺失即得到 None 并返回，避免对 None 继续查下一层。
        for k in setting.split("."):
            d = d.get(k)
            # 任一层未配置就立即返回 None，由模板选择平台默认值，避免继续对 None 调用 .get。
            if d is None:
                return None
        return d
