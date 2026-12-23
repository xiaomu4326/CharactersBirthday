"""桌面版用户设置的持久化：读写 %APPDATA%\\CharactersBirthday\\settings.json。

目前保存的内容：
- language: "zh" / "en" / "ja"（界面语言；退出重进后保留）

settings.json 不存在、损坏或字段非法时回退默认值，保证程序仍能正常启动。
角色数据（characters_birthday_data.json / characters_name.json / favorites.json）
与这里的设置分开存放：「恢复初始设置」不会改动 settings.json，所以语言选择会被保留。

实现约定：
- 所在目录由 paths.user_data_dir() 动态决定：标准 Windows 下是当前用户
  AppData 漫游目录中的 CharactersBirthday，非 Windows 开发环境和测试可用
  环境变量覆盖；本模块不硬编码盘符或用户名。
- 读取按 UTF-8 解析 JSON，预期根为对象、language 为支持的字符串；任何文件
  读取/解码/解析问题都静默回退到默认语言，不抛给启动流程，也不尝试修复旧文件。
- 保存时先校验语言，再尽量保留旧 JSON 中的其它顶层键；先写同目录临时文件，
  成功关闭后再用 os.replace 原子替换。这样进程中断或磁盘写入失败时不会把
  原 settings.json 留成写了一半的损坏文件。
- 文件统一以 UTF-8（无 BOM）、LF 换行写出，ensure_ascii=False 保留可读字符。
"""

import json
import os
import tempfile

from . import paths

# ---------- 语言设置默认值与合法集合 ----------
# settings.json 缺失、不可读/解析失败、根不是对象或字段非法时使用的回退语言。
DEFAULT_LANGUAGE = "zh"
# 允许保存的界面语言代码（有序元组）；校验与资源文件名使用同一组代码，
# 新增语言时需同时在 data/lang 提供对应的 <lang>.json 文案文件。
SUPPORTED_LANGUAGES = ("zh", "en", "ja")


def settings_file():
    """返回设置文件的绝对路径：<用户数据目录>/settings.json。

    参数:
        无。

    返回:
        str: 当前 paths.user_data_dir() 与 "settings.json" 拼接出的路径。
        每次调用都重新计算，因此环境变量覆盖或用户目录变化会影响结果；
        不检查目录/文件是否存在，也不创建目录。
    """
    return os.path.join(paths.user_data_dir(), "settings.json")


def load_language():
    """读取上次保存的界面语言；文件不存在、损坏或语言不受支持时返回 "zh"。

    参数:
        无。

    返回:
        str: SUPPORTED_LANGUAGES 中的语言代码；文件缺失、读取失败、UTF-8
        解码失败、JSON 无效、根不是对象、缺少 language 键或值不受支持时，
        一律返回 DEFAULT_LANGUAGE（"zh"）。

    副作用/异常:
        只以 UTF-8 只读打开设置文件，不修改或修复磁盘内容；预期不会向
        调用方抛出文件或 JSON 解析异常。未捕获的异常仅可能来自非文件层面的
        意外错误。
    """
    try:
        with open(settings_file(), "r", encoding="utf-8") as file:
            data = json.load(file)
    except (OSError, ValueError):
        # OSError 涵盖文件不存在/无权限；ValueError 涵盖 JSON 解码与 UTF-8 解码失败。
        return DEFAULT_LANGUAGE
    # 顶层必须是对象才能按字段读取；数组、字符串等异常根结构一律当作损坏配置。
    if not isinstance(data, dict):
        return DEFAULT_LANGUAGE
    # 缺少 language 键视为默认；有键但值不在白名单（或类型异常）也回退。
    language = data.get("language", DEFAULT_LANGUAGE)
    if language not in SUPPORTED_LANGUAGES:
        return DEFAULT_LANGUAGE
    return language


def save_language(language):
    """把界面语言保存到 <用户数据目录>/settings.json。

    - 原子写入：先写同目录临时文件再 os.replace，避免写一半留下损坏的设置文件；
    - 保留 settings.json 中已有的其它键（为以后的设置项留余地）；
    - 语言不受支持抛 ValueError；写盘失败抛 OSError，由调用方决定如何提示。

    参数:
        language: 要保存的界面语言代码，必须属于 SUPPORTED_LANGUAGES。

    返回:
        None。

    异常:
        ValueError: language 不受支持时，在访问文件系统之前抛出，消息为
            f"unsupported language: {language}"。
        OSError: 创建目录、生成临时文件、写入或原子替换失败时向上传播；
            清理临时文件若再遇到 OSError 会被忽略，不覆盖原始异常。

    副作用:
        必要时创建用户数据目录，写入并替换 settings.json。若旧文件是有效
        的 JSON 对象则保留其它顶层键，仅更新 language；旧文件缺失、损坏或
        根不是对象时从空对象开始，相当于用新对象覆盖旧内容。
    """
    if language not in SUPPORTED_LANGUAGES:
        raise ValueError(f"unsupported language: {language}")

    path = settings_file()
    data = {}
    try:
        with open(path, "r", encoding="utf-8") as file:
            existing = json.load(file)
        # 只有旧文件根为对象时才复用；否则丢弃异常结构，避免把 language 写进列表等。
        if isinstance(existing, dict):
            data = existing
    except (OSError, ValueError):
        # 首次保存或旧文件损坏时不应阻断保存，直接以空对象作为合并基底。
        pass

    # 合并语义：只覆盖 language，其余可解析的顶层设置保持原样。
    data["language"] = language
    directory = os.path.dirname(path)
    # 用户数据目录可能尚未初始化（例如独立调用本函数），临时文件也要求同目录存在。
    os.makedirs(directory, exist_ok=True)
    # 在目标目录内创建隐藏临时文件，保证后续 os.replace 是同文件系统原子替换；
    # mkstemp 返回的文件描述符交给 fdopen 接管，默认独占且权限较严格。
    fd, temp_path = tempfile.mkstemp(prefix=".tmp-", suffix=".json", dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as file:
            # 与项目其他 JSON 一致：保留非 ASCII 字符、4 空格缩进、固定 LF 换行。
            json.dump(data, file, ensure_ascii=False, indent=4)
        # with 块正常退出时文件已刷新并关闭，此时再原子替换目标路径。
        os.replace(temp_path, path)
    except BaseException:
        # 写入、替换失败或被中断时清理临时残留，再原样重新抛出；
        # 清理本身失败不能掩蔽真正原因，所以清理用 OSError 单独捕获。
        if os.path.exists(temp_path):
            try:
                os.remove(temp_path)
            except OSError:
                pass
        raise
