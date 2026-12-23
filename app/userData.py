"""首次启动时初始化用户数据目录，并把旧版便携布局的 data/ 用户数据迁移过来。

职责与数据流：
- 本模块负责让用户数据目录达到可启动状态：按需复制旧版文件、补齐缺失的
  角色文件、写入初始化标记。日常角色增删改查由 fileOperations 等模块负责。
- 依赖标准库 json / locale / os / tempfile / datetime，以及同包 paths（用户
  目录、旧版目录、指针文件路径）和 defaultData（内置角色默认值）。
- 公开入口是 ensure_initialized()，返回包含 user_dir / first_run / source /
  migrated / defaults_created / errors 的报告 dict；其余以下划线开头的函数
  都是内部辅助步骤，不弹界面、不打印输出。

目录约定（见 app/paths.py）：
- 安装目录只放只读资源（lang / icon / LICENSE），Program Files 下无需写入权限；
- 角色数据、收藏、设置都写入当前用户数据目录。Windows 标准位置为
  %APPDATA%\\CharactersBirthday；环境变量 CHARACTERSBIRTHDAY_DATA_DIR 非空时
  优先使用它（测试/高级用法）；非 Windows 开发环境回退到
  ~/.config/CharactersBirthday；
- 迁移来源优先级：
    1. 环境变量 CHARACTERSBIRTHDAY_LEGACY_DATA_DIR（测试 / 高级用法；非空时
       只用它，空白字符串按未设置处理）；
    2. 安装器写入程序目录的 legacy_data_source.txt（用户在安装时选择的旧版数据目录）；
    3. 程序目录下的 data/（旧版便携布局：把新 exe 放进旧文件夹时自动识别）。
  只迁移实际存在的普通文件：characters_birthday_data.json /
  characters_name.json / favorites.json / settings.json；不覆盖用户目录里已有
  的同名文件，也不修改旧目录。

持久化格式与边界条件：
- 迁移按二进制原样复制（不改编码、不解析内容），每次经同目录临时文件再
  os.replace 原子写入目标；复制失败记入报告并继续处理其它文件。
- .initialized 只控制旧版数据迁移是否自动执行：首次流程走到末尾时，若用户目录
  没有该标记就尝试写入带本地时间（JSON、UTF-8、无末尾换行）的标记；后续普通
  启动见到标记就跳过迁移，避免用户清空收藏或切换语言后被旧版文件回灌。
  force=True 可强制重跑迁移，标记本身写入失败也会记入 errors。即使前面有单项
  错误被记入 errors，流程仍会尝试写标记，所以迁移错误不会在下次普通启动自动重试。
- 迁移后两个角色文件都缺失时，用 defaultData.DEFAULT_BIRTHDAYS 与
  DEFAULT_NAMES 生成两份 JSON（UTF-8 无 BOM、4 空格缩进、不追加末尾换行）。
  只缺其一时做有限修复：缺名称表则按键名占位；缺生日表则内置角色取默认生日，
  自定义角色填空字符串，无法还原的真实自定义生日不会被伪造。settings.json
  不在这里生成，由 settings 模块按需读写。
- 角色文件的默认生成/缺件修复在 first_run 分支之外，每次调用 ensure_initialized
  都会检查并执行；标记存在或 force=False 时仍可自愈缺失的角色文件，修复失败
  若文件依然缺失，下次调用还会重试。
- 各文件写入相互独立，没有跨全部文件的事务或整体回滚；错误通过报告返回，
  只有创建用户目录失败等未进入逐项容错的异常会直接抛出。
"""

import json
import locale
import os
import tempfile
from datetime import datetime

from . import defaultData, paths

# ---- 用户数据文件名与初始化流程使用的文件清单 ----
# 标记位于用户数据目录，记录该目录已经处理过首次迁移/初始化流程。
INITIALIZED_MARKER = ".initialized"
# 两份核心角色文件；缺任意一份时 ensure_initialized 会尝试做有限修复。
BIRTHDAYS_FILE = "characters_birthday_data.json"
NAMES_FILE = "characters_name.json"
CHARACTER_FILES = (BIRTHDAYS_FILE, NAMES_FILE)
# 首次迁移按此顺序探测并复制：角色两份在前，收藏与设置在后。
MIGRATABLE_FILES = CHARACTER_FILES + ("favorites.json", "settings.json")


def _atomic_write_bytes(path, data):
    """把字节串原子写入指定路径，必要时创建父目录。

    参数:
        path: 目标文件路径；父目录不存在时会创建。
        data: bytes-like 字节数据，原样写入，不做编码或换行转换。

    实现与失败处理:
        在目标同目录用 tempfile.mkstemp 创建 ".tmp-*.json" 临时文件，写入全部
        字节后用 os.replace 覆盖目标。成功返回 None。try 块内（写入或替换）
        抛 BaseException 时，若临时文件仍存在则尝试 os.remove；清理时的 OSError
        被忽略，随后重新抛出原异常。mkstemp 之前的目录创建失败、以及 mkstemp
        自身失败直接传播。替换前旧目标保持不变；不 fsync，不保证掉电持久性。
    """
    directory = os.path.dirname(path)
    os.makedirs(directory, exist_ok=True)
    # 临时文件必须落在目标同目录，保证 os.replace 不跨文件系统且覆盖是原子替换。
    fd, temp_path = tempfile.mkstemp(prefix=".tmp-", suffix=".json", dir=directory)
    try:
        with os.fdopen(fd, "wb") as file:
            file.write(data)
        os.replace(temp_path, path)
    except BaseException:
        if os.path.exists(temp_path):
            try:
                os.remove(temp_path)
            except OSError:
                # 清理失败时保留最初异常，临时文件残留可在之后人工清理。
                pass
        raise


def _atomic_copy(source, target):
    """把 source 的全部字节原样复制到 target，并以原子方式发布。

    二进制读取源文件后再调用 _atomic_write_bytes；不解析 JSON、不改换行、
    不复制权限/时间戳等元数据。读取失败时尚未触碰 target；写入失败时由
    _atomic_write_bytes 清理临时文件并保留原目标（若原本存在）。返回 None。

    参数:
        source: 已存在的源文件路径。
        target: 目标文件路径，通常尚不存在。
    """
    with open(source, "rb") as file:
        data = file.read()
    _atomic_write_bytes(target, data)


def _atomic_write_json(path, value):
    """把 JSON 可序列化值写成固定风格的 UTF-8 文件。

    先 json.dumps(value, ensure_ascii=False, indent=4)，再以 UTF-8（无 BOM）
    编码并交给 _atomic_write_bytes 原子写入。不排序键、不追加末尾换行；
    文本内换行使用 json.dumps 默认的 LF，最终以二进制写入，不做平台换行转换。
    序列化错误发生在创建临时文件之前；I/O 失败清理规则见 _atomic_write_bytes。
    返回 None。
    """
    text = json.dumps(value, ensure_ascii=False, indent=4)
    _atomic_write_bytes(path, text.encode("utf-8"))


def _write_default_characters(user_dir):
    """在指定用户数据目录生成两份内置默认角色 JSON。

    分别把 defaultData.DEFAULT_BIRTHDAYS 与 DEFAULT_NAMES 复制为普通 dict 后，
    按先 BIRTHDAYS_FILE、后 NAMES_FILE 的顺序调用 _atomic_write_json（UTF-8、
    4 空格缩进、无末尾换行）。两次写入各自原子但并非共同事务：第二份失败时
    第一份可能已经生成。不创建收藏或 settings.json，也不写 .initialized。
    返回 None；写入异常由调用方捕获。

    参数:
        user_dir: 已存在的用户数据目录路径。
    """
    _atomic_write_json(os.path.join(user_dir, BIRTHDAYS_FILE),
                       dict(defaultData.DEFAULT_BIRTHDAYS))
    _atomic_write_json(os.path.join(user_dir, NAMES_FILE),
                       dict(defaultData.DEFAULT_NAMES))


def _resolve_data_directory(candidate):
    """把候选路径规范成旧版数据目录（本身或其 data 子目录），找不到返回 None。

    先对候选执行 expandvars、expanduser 和 abspath；若结果不是目录则无效。
    识别顺序：
        1. 候选目录本身直接包含 MIGRATABLE_FILES 中任一文件名（仅检查存在性，
           不要求是普通文件）时返回该目录；
        2. 否则查看 <候选目录>/data：它必须是目录且包含任一可迁移文件名，才返回
           这个嵌套 data 目录。
    直接目录优先于 data 子目录。本函数只读，不创建/修改文件，也不验证候选
    内容是否为合法 JSON，不负责排除当前用户数据目录（由 _find_legacy_source
    做路径比较）。空候选或未识别时返回 None。
    """
    if not candidate:
        return None
    path = os.path.abspath(os.path.expandvars(os.path.expanduser(candidate)))
    if not os.path.isdir(path):
        return None
    # 先认候选本身：它可能就是旧版 data/ 目录，或者安装器选择的目录。
    if any(os.path.exists(os.path.join(path, name)) for name in MIGRATABLE_FILES):
        return path
    # 再兼容传入安装根目录/便携程序目录的情况，向下找一层 data 子目录。
    nested = os.path.join(path, "data")
    if os.path.isdir(nested) and any(
            os.path.exists(os.path.join(nested, name)) for name in MIGRATABLE_FILES):
        return nested
    return None


def _pointer_source():
    """读取安装器指针文件，返回其中第一条非空路径文本。

    指针文件路径由 paths.legacy_pointer_file() 给出（程序目录下）。读取失败
    （如文件不存在）返回 None。原始字节按以下顺序尝试解码，采用第一个成功的
    编码：若开头是 UTF-16 LE/BE BOM 先试 "utf-16"；随后为 "utf-8-sig"、
    locale.getpreferredencoding(False)、"mbcs"、"latin-1" 兜底。未知编码或
    解码失败则继续下一个，latin-1 可接受任意字节。

    解码后的文本按行切分，每行先 strip 空白再剥掉首尾双引号，返回第一条非空
    内容；空文件或只有引号/空白时返回 None。本函数不展开环境变量或 ~，
    也不验证目标目录；这些由 _resolve_data_directory 完成。
    """
    pointer = paths.legacy_pointer_file()
    try:
        with open(pointer, "rb") as file:
            raw = file.read()
    except OSError:
        return None
    # Inno Setup 的 SaveStringToFile 按系统 ANSI 代码页写入（中文 Windows 为 GBK）；
    # 新版本/测试也可能写成 UTF-8，这里依次尝试解码，兼容中文路径。
    text = None
    encodings = ["utf-8-sig"]
    # utf-8-sig 同时支持带 BOM 和无 BOM 的 UTF-8；UTF-16 仅在检测到 BOM 时提前试。
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        encodings.insert(0, "utf-16")
    # 非 Windows 上 "mbcs" 不可用会被 LookupError 跳过；latin-1 保证总能得到文本。
    encodings.extend([locale.getpreferredencoding(False), "mbcs", "latin-1"])
    for encoding in encodings:
        try:
            text = raw.decode(encoding)
            break
        except (UnicodeDecodeError, LookupError):
            continue
    if not text:
        return None
    for line in text.splitlines():
        # 安装器可能写入带双引号路径或额外空白/空行；只取第一条有效文本。
        line = line.strip().strip('"')
        if line:
            return line
    return None


def _find_legacy_source():
    """按优先级自动探测旧版数据目录，排除当前用户目录自身。

    若环境变量 paths.LEGACY_DATA_DIR_ENV（CHARACTERSBIRTHDAY_LEGACY_DATA_DIR）
    存在且 strip 后非空，则候选列表只有该路径，不再读取指针或程序目录 data。
    否则依次加入 _pointer_source() 读出的指针路径（如有）和
    paths.legacy_data_dir()（程序目录下 data/）。

    每个候选交给 _resolve_data_directory 识别；返回第一个有效且
    normcase(abspath(...)) 后不等于当前 paths.user_data_dir() 的目录，跳过把
    用户数据目录自身当迁移源的候选。找不到返回 None。只读探测，不复制文件。
    """
    user_dir = os.path.normcase(os.path.abspath(paths.user_data_dir()))
    override = os.environ.get(paths.LEGACY_DATA_DIR_ENV)
    if override is not None and override.strip():
        # 非空覆盖变量具有独占性：即便路径无效也不回退到指针文件或便携 data/。
        candidates = [override.strip()]
    else:
        candidates = []
        pointer = _pointer_source()
        if pointer:
            candidates.append(pointer)
        candidates.append(paths.legacy_data_dir())
    for candidate in candidates:
        resolved = _resolve_data_directory(candidate)
        # 防止把 %APPDATA% 当前用户目录误当旧版目录；normcase 兼容 Windows 大小写。
        if resolved and os.path.normcase(os.path.abspath(resolved)) != user_dir:
            return resolved
    return None


def ensure_initialized(legacy_source=None, force=False):
    """确保用户数据目录可用：首次迁移、默认初始化与缺文件修复。

    参数:
        legacy_source: 显式指定迁移源（目录本身或包含 data/ 的目录），主要供
            测试 / 安装器调用。为 None 时调用 _find_legacy_source() 自动探测；
            传入空字符串或无法识别的值时不会回退自动探测，而是直接跳过迁移。
            显式值不参与“排除当前用户目录”的过滤，但复制循环发现目标已存在
            时不会覆盖自身。
        force: 为 True 时即使已有 .initialized 也令 first_run=True，并重跑迁移
            缺失文件；仍不覆盖已有目标文件，也不重写已有标记。角色缺件修复与
            默认初始化不受 first_run 限制，无论 force 取何值每次调用都会检查。

    返回:
        报告 dict，键依次为 user_dir、first_run、source、migrated、
        defaults_created、errors：
        - source: 最终识别出的迁移源目录（只要 _resolve_data_directory 成功，
          即使其中没有可复制的普通文件也会记录），否则 None；
        - migrated: 实际成功复制的文件名列表，顺序同 MIGRATABLE_FILES；
        - errors: 各阶段捕获到的错误文本（多数来自 OSError，修复阶段也捕获
          ValueError），记入后继续后续步骤；
        - defaults_created: 仅在两个角色文件原本都不存在且默认数据两份全部
          写成功时为 True。

    流程与边界:
        1. 先 os.makedirs 创建用户数据目录；这里失败直接抛异常，不生成报告。
        2. first_run 且有有效迁移源时，逐个检查 MIGRATABLE_FILES：仅复制“源是
           普通文件且目标路径尚不存在”的项，按字节原子复制。不覆盖已有文件，
           不改动来源；单项 OSError 记入 errors 后继续。目标存在性用
           os.path.exists，目录或损坏文件同样视为已存在而跳过。
        3. 此步骤位于 first_run 分支之外，每次调用都执行：两个角色文件都缺失
           时写内置默认数据；只缺名称时以生日表键生成
           {键名: 键名}；只缺生日时以名称表键生成生日，内置角色取默认生日，
           其它键填空字符串。读取或写入的 OSError/ValueError 记入 errors；
           JSON 顶层不是 dict 时静默跳过修复，不单独记错误。
        4. 标记不存在时尝试原子写初始化时间；失败记入 errors。即使前面步骤
           已有单项错误，只要执行到此处仍会写标记。标记存在后，后续普通启动
           只跳过第 2 步迁移，第 3 步缺件自愈仍会执行，所以仍未补齐的角色文件
           下次调用会再尝试修复；若标记写入失败，下次启动仍会 first_run=True
           并重试迁移。需要强制重跑迁移时传 force=True。

        没有跨文件事务或整体回滚；返回的报告是完成结果，不表示所有步骤都成功。
    """
    user_dir = paths.user_data_dir()
    os.makedirs(user_dir, exist_ok=True)
    marker = os.path.join(user_dir, INITIALIZED_MARKER)
    # first_run 仅由标记是否存在或强制标志决定；已有目标文件的保护另在复制处判断。
    first_run = not os.path.exists(marker) or force
    report = {
        "user_dir": user_dir,
        "first_run": first_run,
        "source": None,
        "migrated": [],
        "defaults_created": False,
        "errors": [],
    }

    if first_run:
        # 只有未显式指定（None）才自动探测；显式空字符串视为“关闭自动来源”。
        source = legacy_source if legacy_source is not None else _find_legacy_source()
        resolved = _resolve_data_directory(source) if source else None
        if resolved:
            report["source"] = resolved
            for name in MIGRATABLE_FILES:
                src = os.path.join(resolved, name)
                dst = os.path.join(user_dir, name)
                # 只迁移实际存在的普通文件，且绝不覆盖用户目录已有的同名路径。
                if not os.path.isfile(src) or os.path.exists(dst):
                    continue
                try:
                    _atomic_copy(src, dst)
                    report["migrated"].append(name)
                except OSError as exc:
                    # 单个文件失败只记录，继续尝试剩余文件及后续初始化步骤。
                    report["errors"].append(f"{name}: {exc}")

    birthdays_path = os.path.join(user_dir, BIRTHDAYS_FILE)
    names_path = os.path.join(user_dir, NAMES_FILE)
    have_birthdays = os.path.isfile(birthdays_path)
    have_names = os.path.isfile(names_path)
    if not have_birthdays and not have_names:
        try:
            _write_default_characters(user_dir)
            report["defaults_created"] = True
        except OSError as exc:
            report["errors"].append(f"defaults: {exc}")
    elif have_birthdays and not have_names:
        # 极少数部分迁移/损坏场景：保留角色数据，仅补一份名称（用键名占位）
        try:
            with open(birthdays_path, "r", encoding="utf-8") as file:
                birthdays = json.load(file)
            if isinstance(birthdays, dict):
                _atomic_write_json(names_path, {key: key for key in birthdays})
        except (OSError, ValueError) as exc:
            report["errors"].append(f"repair names: {exc}")
    elif have_names and not have_birthdays:
        # 保留已有输出名称未知生日的情况：无法可靠还原自定义角色生日，仅确保能启动
        try:
            with open(names_path, "r", encoding="utf-8") as file:
                names = json.load(file)
            if isinstance(names, dict):
                _atomic_write_json(
                    birthdays_path,
                    # 内置角色用默认生日，自定义角色的真实生日不可考，留空字符串占位。
                    {key: defaultData.DEFAULT_BIRTHDAYS.get(key, "") for key in names},
                )
        except (OSError, ValueError) as exc:
            report["errors"].append(f"repair birthdays: {exc}")

    if not os.path.exists(marker):
        try:
            _atomic_write_text_marker(marker)
        except OSError as exc:
            report["errors"].append(f"marker: {exc}")
        # 即便上面有 errors，标记也会照常写入；它只用于阻止后续普通启动再次自动迁移。
        # 缺件修复位于 first_run 分支之外、本次已经执行，不受该标记阻止；
        # 标记也不会让本次迁移失败在下次普通启动自动重试。
    return report


def _atomic_write_text_marker(marker):
    """原子写入初始化标记文件，内容为 JSON 格式的本地初始化时间。

    生成 {"initialized_at": "YYYY-MM-DDTHH:MM:SS"}（datetime.now() 本地时间、
    秒精度、无时区、ensure_ascii=False），编码为 UTF-8 无 BOM、无末尾换行，
    交给 _atomic_write_bytes 覆盖 marker 路径。返回 None；失败时由
    _atomic_write_bytes 清理临时文件并抛出异常，供 ensure_initialized 记录。

    参数:
        marker: 标记文件的完整路径，目录应已存在（调用方先创建用户目录）。
    """
    payload = json.dumps(
        {"initialized_at": datetime.now().isoformat(timespec="seconds")},
        ensure_ascii=False,
    )
    _atomic_write_bytes(marker, payload.encode("utf-8"))
