"""语言切换与文案翻译：从只读资源 data/lang 下的 JSON 文件读取键值文案。

职责与数据流：
- 每个 Translator 实例保存当前语言代码和一份已加载的文案字典。实例化或
  调用 set_lang() 时以 UTF-8 读取 <base_dir>/<lang>.json；默认 base_dir
  为 paths.resource_dir()/lang，即程序目录下的 data/lang。加载完成后，
  translate() 只查询内存字典，不再访问磁盘。
- JSON 文件预期是对象映射：键为界面代码使用的文案键，值为对应语言的展示
  文本（通常为 str，可包含 {name} 形式的命名占位符）。本模块按原样加载，
  不合并多语言回退文案，也不校验值的类型。
- 语言代码白名单与缺失回退由调用方（例如 settings.load_language() 与
  window）处理；本模块不限制 lang 的取值。语言文件缺失、无权限、编码或
  JSON 解析失败时，异常直接向调用方传播。
- 模块导入时不执行文件读取；只有创建 Translator 实例并调用 set_lang()
  才发生资源 I/O。实例之间不共享缓存，也不提供线程同步。
"""

import json
import os

from . import paths


class Translator:
    """面向单个语言资源文件的轻量内存翻译器。

    实例状态：
        _base_dir (str): 语言资源目录路径，不含文件名。
        lang (str): 当前语言代码，由调用方传入。
        _text (dict): 最近一次成功加载的 JSON 对象，供 translate() 查表。

    构造时即加载文案；切换语言可再次调用 set_lang()。实例间不共享状态，
    查表不做线程加锁，并发修改语言与读取文案时需由调用方自行协调。
    """

    def __init__(self, lang="zh", base_dir=None):
        """初始化翻译器并立即加载指定语言的文案文件。

        参数:
            lang: 语言代码，默认 "zh"；用于拼出 <base_dir>/<lang>.json。
            base_dir: 可选的语言资源目录；为 None 或假值时使用随程序分发
                的默认目录 paths.resource_dir()/lang。传入值不做展开或校验。

        返回:
            None。

        副作用/异常:
            设置实例资源目录后立即调用 set_lang(lang)，读取并解析 JSON。
            文件不存在、无权限、解码失败或 JSON 无效时异常向外传播，对象
            构造失败；不会自动回退到其它语言。
        """
        # base_dir 为空/None 时回落到只读资源 data/lang；显式传目录便于测试
        # 或其它资源布局，使用 ``or`` 意味着空字符串也会走默认目录。
        self._base_dir = base_dir or os.path.join(paths.resource_dir(), "lang")
        self.set_lang(lang)

    def set_lang(self, lang):
        """切换语言，例如 "zh" 或 "en"。

        参数:
            lang: 字符串语言代码，直接参与文件名拼接；本方法不做白名单或
                路径安全校验，调用方应传入受控的语言标识。

        返回:
            None。

        副作用/异常:
            先写入 self.lang，再以 UTF-8 打开 f"{_base_dir}/{lang}.json" 并将
            json.load() 的结果赋给 self._text。读取、解码或 JSON 解析失败时
            异常向上传播；由于先改了语言标记，失败后 self.lang 可能已是新值
            而 self._text 仍保留旧文案，本方法不具备失败回滚语义。
            不验证 JSON 根类型；若非对象，之后调用 translate() 可能失败。
        """
        self.lang = lang
        # 使用 "/" 拼接；Python 在 Windows 上也接受正斜杠路径，且字符串结果
        # 与资源目录中真实的 <lang>.json 文件名一一对应。
        path = f"{self._base_dir}/{lang}.json"
        with open(path, "r", encoding="utf-8") as file:
            self._text = json.load(file)

    def translate(self, text_key, **kwargs):
        """取 text_key 对应的文案，可用关键字参数填充占位符（如 {n}）。

        参数名不用 key，是为了让文案占位符可以直接叫 {key}。

        参数:
            text_key: 要查询的文案键，通常为 str。若当前语言字典中没有该键，
                回退值为 text_key 本身，便于界面显示缺失的键名而不崩溃。
            **kwargs: 传给 str.format(**kwargs) 的命名占位符参数，例如
                translate("remaining_days", n=3)。键名可包含 key，因为本方法
                的形参叫 text_key 而不是 key。

        返回:
            未传任何关键字参数时，直接返回 _text.get(text_key, text_key)
            的原始值，不对花括号做解析；传入至少一个关键字参数时，返回
            text.format(**kwargs) 的结果（正常文案为 str）。

        异常:
            格式化时若缺少命名占位符、含位置占位符或花括号语法错误，
            str.format 可能抛 KeyError、IndexError 或 ValueError；若对应值
            不是 str 则可能抛 AttributeError。本方法不捕获这些异常。

        副作用:
            只读取实例内存中的 _text 与 kwargs，不修改状态、不读文件。
        """
        # 缺键时以键名占位显示；正常翻译不会修改原字典。
        text = self._text.get(text_key, text_key)
        if kwargs:
            # 只有确有占位符参数时才调用 format；无参调用保持原文，不解释
            # 文案中可能出现的普通花括号。format 使用命名替换而非 % 格式化。
            return text.format(**kwargs)
        return text
