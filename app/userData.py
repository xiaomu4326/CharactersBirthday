"""首次启动时初始化用户数据目录，并把旧版便携布局的 data/ 用户数据迁移过来。

目录约定（见 app/paths.py）：
- 安装目录只放只读资源（lang / icon / LICENSE），Program Files 下无需写入权限；
- 角色数据、收藏、设置都写入当前用户的 %APPDATA%\\CharactersBirthday；
- 迁移来源优先级：
    1. 环境变量 CHARACTERSBIRTHDAY_LEGACY_DATA_DIR（测试 / 高级用法，设置后只用它）；
    2. 安装器写入程序目录的 legacy_data_source.txt（用户在安装时选择的旧版数据目录）；
    3. 程序目录下的 data/（旧版便携布局：把新 exe 放进旧文件夹时自动识别）。
  只迁移实际存在的文件：characters_birthday_data.json / characters_name.json /
  favorites.json / settings.json；不覆盖用户目录里已有的同名文件。
- 迁移是复制（不改动旧目录），成功后写入 .initialized 标记，以后不再重复迁移
  （避免用户在新版清空收藏或切换语言后被旧版文件回灌）。
- 首次启动没有可迁移数据时，用内置默认数据（defaultData.py）生成两个角色 JSON。
"""

import json
import locale
import os
import tempfile
from datetime import datetime

from . import defaultData, paths

INITIALIZED_MARKER = ".initialized"
BIRTHDAYS_FILE = "characters_birthday_data.json"
NAMES_FILE = "characters_name.json"
CHARACTER_FILES = (BIRTHDAYS_FILE, NAMES_FILE)
MIGRATABLE_FILES = CHARACTER_FILES + ("favorites.json", "settings.json")


def _atomic_write_bytes(path, data):
    directory = os.path.dirname(path)
    os.makedirs(directory, exist_ok=True)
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
                pass
        raise


def _atomic_copy(source, target):
    with open(source, "rb") as file:
        data = file.read()
    _atomic_write_bytes(target, data)


def _atomic_write_json(path, value):
    text = json.dumps(value, ensure_ascii=False, indent=4)
    _atomic_write_bytes(path, text.encode("utf-8"))


def _write_default_characters(user_dir):
    _atomic_write_json(os.path.join(user_dir, BIRTHDAYS_FILE),
                       dict(defaultData.DEFAULT_BIRTHDAYS))
    _atomic_write_json(os.path.join(user_dir, NAMES_FILE),
                       dict(defaultData.DEFAULT_NAMES))


def _resolve_data_directory(candidate):
    """把候选路径规范成旧版数据目录（本身或其上级的 data 子目录），找不到返回 None。"""
    if not candidate:
        return None
    path = os.path.abspath(os.path.expandvars(os.path.expanduser(candidate)))
    if not os.path.isdir(path):
        return None
    if any(os.path.exists(os.path.join(path, name)) for name in MIGRATABLE_FILES):
        return path
    nested = os.path.join(path, "data")
    if os.path.isdir(nested) and any(
            os.path.exists(os.path.join(nested, name)) for name in MIGRATABLE_FILES):
        return nested
    return None


def _pointer_source():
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
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        encodings.insert(0, "utf-16")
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
        line = line.strip().strip('"')
        if line:
            return line
    return None


def _find_legacy_source():
    user_dir = os.path.normcase(os.path.abspath(paths.user_data_dir()))
    override = os.environ.get(paths.LEGACY_DATA_DIR_ENV)
    if override is not None and override.strip():
        candidates = [override.strip()]
    else:
        candidates = []
        pointer = _pointer_source()
        if pointer:
            candidates.append(pointer)
        candidates.append(paths.legacy_data_dir())
    for candidate in candidates:
        resolved = _resolve_data_directory(candidate)
        if resolved and os.path.normcase(os.path.abspath(resolved)) != user_dir:
            return resolved
    return None


def ensure_initialized(legacy_source=None, force=False):
    """确保用户数据目录可用（首次启动迁移 / 默认初始化）。

    参数：
        legacy_source: 显式指定迁移源目录（覆盖自动探测），主要供测试 / 安装器调用。
        force: 即使已有 .initialized 标记也重新尝试迁移缺失文件（不覆盖已有文件）。
    返回报告 dict：user_dir / first_run / source / migrated / defaults_created / errors。
    """
    user_dir = paths.user_data_dir()
    os.makedirs(user_dir, exist_ok=True)
    marker = os.path.join(user_dir, INITIALIZED_MARKER)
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
        source = legacy_source if legacy_source is not None else _find_legacy_source()
        resolved = _resolve_data_directory(source) if source else None
        if resolved:
            report["source"] = resolved
            for name in MIGRATABLE_FILES:
                src = os.path.join(resolved, name)
                dst = os.path.join(user_dir, name)
                if not os.path.isfile(src) or os.path.exists(dst):
                    continue
                try:
                    _atomic_copy(src, dst)
                    report["migrated"].append(name)
                except OSError as exc:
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
                    {key: defaultData.DEFAULT_BIRTHDAYS.get(key, "") for key in names},
                )
        except (OSError, ValueError) as exc:
            report["errors"].append(f"repair birthdays: {exc}")

    if not os.path.exists(marker):
        try:
            _atomic_write_text_marker(marker)
        except OSError as exc:
            report["errors"].append(f"marker: {exc}")
    return report


def _atomic_write_text_marker(marker):
    payload = json.dumps(
        {"initialized_at": datetime.now().isoformat(timespec="seconds")},
        ensure_ascii=False,
    )
    _atomic_write_bytes(marker, payload.encode("utf-8"))
