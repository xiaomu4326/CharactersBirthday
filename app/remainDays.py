"""角色生日日期与倒计时计算。

职责：
- 通过 fileOperations 读取当前用户数据中的角色生日（"MM-DD" 字符串），结合
  clock 提供的应用时钟，计算剩余天数、下一次生日的零点 datetime，以及精确
  到秒的倒计时；界面用这些结果排序、显示剩余天数徽章和详情区倒计时。
- 所有查询均为“现算”：每次调用重新读取用户 JSON，不在模块内缓存。文件
  缺失、无权限、编码或 JSON 解析等 OSError/ValueError 不会被本模块吞掉，
  会传播给调用方；找不到角色或生日不可解析时返回 None。

日期与虚拟生日约定：
- 普通生日按“今年尚未到则取今年，已过则取明年”滚动；2 月 29 日在平年
  回退到 2 月 28 日（由 _make_date()/_make_datetime() 处理）。
- 角色设定中存在现实不存在的生日（如 8 月 32 日），因此 _parse_birthday()
  只做格式和宽松范围拆分（月 1..12、日 1..32），不校验真实日历天数。
  超过 _MAX_DAY 的日期称为虚拟日期，统一映射到“下个月 1 日 00:00”
  （12 月的虚拟日期映射到次年 1 月 1 日 00:00）；到达该时刻即滚到下一年。
- 按天接口以 date 做差，生日当天返回 0；按时刻接口以 datetime 比较，
  目标 <= 当前时刻便滚到下一年，所以生日当天零点之后查到的“下一次生日”
  实际已是明年同一约定日期。
- 使用不带时区的本地 date/datetime，与 clock 模块保持一致，不做时区换算。
"""

from datetime import date, datetime

from . import clock, fileOperations

# 每个月最多允许的"日期"（2 月留到 29 日，闰年由 _make_date 处理）
# 键为 1..12 月，值为该月正常公历中可能出现的最大日号。2 月以 29 为上限，
# 平年的 2 月 29 日不算虚拟日期，而是在构造时回退到 2 月 28 日；超过本表
# 上限的值（如 8 月 32 日、2 月 30 日）走虚拟日期分支，映射到下月 1 日。
_MAX_DAY = {1: 31, 2: 29, 3: 31, 4: 30, 5: 31, 6: 30,
            7: 31, 8: 31, 9: 30, 10: 31, 11: 30, 12: 31}


def _parse_birthday(birthday):
    """把 "MM-DD" 拆成 (月, 日)；格式不对时返回 None。

    只做格式拆分，不校验日期是否真实存在 —— 有些角色设定上的生日
    本身就不存在（例如《超かぐや姫！》的月見ヤチヨ是 8 月 32 日）。

    参数:
        birthday: 预期为 "MM-DD" 形式的字符串。仅按 "-" 拆分并把两段转为
            int；不要求补零，也不检查该月实际有多少天。

    返回:
        tuple[int, int] | None: 月 1..12 且日 1..32 时返回 (month, day)；
        参数没有 split 方法、拆分段数不为 2、含非整数或超出范围则返回 None。
        纯函数，不访问文件、时钟，无副作用。
    """
    try:
        # 生成器解包要求恰好两段；非数字文本或两段数量不对都会抛 ValueError。
        # 上限放宽到 32 是为了让 8 月 32 日等设定日期留给虚拟日期逻辑处理。
        month, day = (int(part) for part in birthday.split("-"))
    except (AttributeError, ValueError):
        return None
    if not (1 <= month <= 12) or not (1 <= day <= 32):
        return None
    return month, day


def _is_virtual_date(month, day):
    """日期是否在现实中不存在（超过当月最大天数，如 8 月 32 日）。

    参数:
        month: 已校验的月份 1..12；若直接传入越界月份会触发 KeyError。
        day: 已解析的日号 1..32。

    返回:
        bool: day 大于 _MAX_DAY[month] 时为 True。2 月 29 日在上限之内，
        因此不算虚拟日期；平年回退由 _make_date()/_make_datetime() 负责。
        纯函数，无副作用。
    """
    return day > _MAX_DAY[month]


def _virtual_date(year, month):
    """设定日期对应的时刻：下个月 1 日（8 月 32 日 → 9 月 1 日）。

    参数:
        year: 当前周期所在的公历年份。
        month: 生日月份 1..12。

    返回:
        date: month 小于 12 时为当年 (month + 1) 月 1 日；month 为 12 时
        为次年 1 月 1 日。不读取 day，也不访问时钟或文件。
    """
    # 12 月顺延得到的是下一年 1 月 1 日，因此年份需要单独加一。
    return date(year + 1, 1, 1) if month == 12 else date(year, month + 1, 1)


def _virtual_moment(year, month):
    """同上，返回 datetime（当天 00:00:00）。

    参数:
        year: 当前周期所在的公历年份。
        month: 生日月份 1..12。

    返回:
        datetime: 下个月 1 日 00:00:00 的不带时区 datetime；12 月返回次年
        1 月 1 日。与 _virtual_date() 对应，供按时刻比较和倒计时使用。
        纯函数，无副作用。
    """
    # datetime 未传时分秒时默认为 00:00:00；12 月同样要顺延到下一年。
    return (datetime(year + 1, 1, 1) if month == 12
            else datetime(year, month + 1, 1))


def get_selected_characters_remaining_days(character_name):
    """根据角色英文名，计算距离其生日还有多少天。

    参数:
        character_name: 角色的英文名。

    返回:
        距离生日的剩余天数（整数）；若找不到该角色或日期无法解析则返回 None。

    补充说明:
        结果为 int，等于目标日期与“今天”的 date 差；生日当天返回 0，明天
        生日返回 1。虚拟生日按“下个月 1 日”规则计算并自动滚动到未来，
        不会得到 0。每次调用都会读取用户生日文件，读取/解析文件的 OSError
        或 ValueError 向上传播；不写文件，不修改时钟。
    """
    # 从文件中读取该角色的生日（格式为 "MM-DD"）
    birthday = fileOperations.read_selected_character_birthday(character_name)
    # 找不到生日数据时返回 None
    if birthday is None:
        return None

    # 生日字符串格式为 "MM-DD"，拆成月份和日期
    parsed = _parse_birthday(birthday)
    if parsed is None:
        return None
    month, day = parsed

    # 今天的日期（走应用时钟：开发者模式开启时可被测试时间覆盖）
    # clock.today() 返回加过测试偏移后的 date；按天差计算，不涉及时分秒。
    today = clock.today()

    # 设定上不存在的日期（8 月 32 日）：按"9 月 1 日 00:00"那一刻计算，
    # 但那一刻一到就翻到明年，所以永远到不了 0 天。
    if _is_virtual_date(month, day):
        target = _virtual_date(today.year, month)
        # 目标日等于今天时 00:00 已经到达，因此用 <= 立即滚到下一年周期；
        # 否则当天会算出 0 天，与“虚拟日期永远在将来”的约定冲突。
        if target <= today:
            target = _virtual_date(today.year + 1, month)
        return (target - today).days

    # 计算今年生日所在的日期（2 月 29 日在非闰年时归到 2 月 28 日）
    birthday_this_year = _make_date(today.year, month, day)
    if birthday_this_year is None:
        return None

    # 如果今年生日已过，则计算明年的生日
    # 这里只判断严格早于今天：生日当天保留今年日期，所以剩余天数可以是 0。
    if birthday_this_year < today:
        birthday_this_year = _make_date(today.year + 1, month, day)
        if birthday_this_year is None:
            return None

    # 返回剩余天数
    return (birthday_this_year - today).days


def _make_date(year, month, day):
    """构造一个日期。

    - 2 月 29 日在平年回退到 2 月 28 日；
    - 其他不存在的日期（如 8 月 32 日这种设定日期）返回 None，交给上层按"无可计算日期"处理。

    参数:
        year, month, day: 预期为公历整数年、月、日。

    返回:
        date | None: 合法日期返回 date(year, month, day)；若构造抛 ValueError
        且日期是 2 月 29 日，则按当年 2 月 28 日回退；其他 ValueError 返回 None。
        非 ValueError（如类型错误）不在此捕获，纯函数无副作用。
    """
    try:
        return date(year, month, day)
    except ValueError:
        # 只有平年 2 月 29 日具有“提前一天”的展示约定，其余非法日期不猜测。
        if month == 2 and day == 29:
            return date(year, 2, 28)
        return None

def get_selected_character_next_birthday(character_name):
    """返回角色下一次生日的时刻（当天 00:00:00 的 datetime）。

    参数:
        character_name: 角色的英文名。

    返回:
        下一次生日的 datetime；找不到角色则返回 None。

    补充说明:
        返回不带时区的本地 datetime，时刻固定为当天 00:00:00。普通生日在
        平年对 2 月 29 日回退到 2 月 28 日；虚拟生日映射为下月 1 日 00:00。
        目标时刻 <= 当前应用时刻规则会滚到下一年，所以生日当天零点之后
        查询到的是下一年的生日时刻。每次调用重新读取用户生日文件，文件
        OSError/ValueError 向上传播；不写文件、不改时钟偏移。
    """
    birthday = fileOperations.read_selected_character_birthday(character_name)
    if birthday is None:
        return None

    parsed = _parse_birthday(birthday)
    if parsed is None:
        return None
    month, day = parsed

    now = clock.now()

    # 设定上不存在的日期：目标就是"下个月 1 日 00:00"，到点即翻到明年
    if _is_virtual_date(month, day):
        target = _virtual_moment(now.year, month)
        # 用 <= 把“恰好等于当前时刻”也视为已进入下一周期：零点一到就滚到明年，
        # 与 remainDays 的虚拟日期倒计时语义保持一致。
        if target <= now:
            target = _virtual_moment(now.year + 1, month)
        return target

    next_birthday = _make_datetime(now.year, month, day)
    if next_birthday is None:
        return None
    # 今年的生日时刻已过，则取明年
    # 此处包含 next_birthday == now 的边界：恰好零点时今年这一刻已不可作为“未来”。
    if next_birthday <= now:
        next_birthday = _make_datetime(now.year + 1, month, day)
        if next_birthday is None:
            return None
    return next_birthday


def get_selected_character_countdown(character_name):
    """计算距离角色下一次生日时刻的精确倒计时（精确到秒）。

    参数:
        character_name: 角色的英文名。

    返回:
        (days, hours, minutes, seconds) 元组；找不到角色则返回 None。

    补充说明:
        正常非负结果中 days 是总天数，hours 为 0..23，minutes 和 seconds
        为 0..59。先由 get_selected_character_next_birthday() 读取文件并基于
        一次 clock.now() 确定目标，再调用一次 clock.now() 求差；差值的
        total_seconds() 经 int() 向零截断小数秒后再用 divmod 逐级拆分。
        两次取时之间可能流逝极短真实时间。读取文件的异常不在此捕获，本函数
        不写文件也不修改时钟状态。
    """
    next_birthday = get_selected_character_next_birthday(character_name)
    if next_birthday is None:
        return None

    # 以应用时钟为准（开发者模式同样生效）；int 截断小数秒得到整秒倒计时。
    total_seconds = int((next_birthday - clock.now()).total_seconds())
    # 86400 秒/天、3600 秒/小时、60 秒/分钟，余数依次向下拆成时分秒。
    days, remainder = divmod(total_seconds, 86400)
    hours, remainder = divmod(remainder, 3600)
    minutes, seconds = divmod(remainder, 60)
    return days, hours, minutes, seconds


def _make_datetime(year, month, day):
    """构造当天 00:00:00 的 datetime。

    - 2 月 29 日在平年回退到 2 月 28 日；
    - 其他不存在的日期返回 None。

    参数:
        year, month, day: 预期为公历整数年、月、日。

    返回:
        datetime | None: 合法日期返回当天 00:00:00 的不带时区 datetime；
        若构造抛 ValueError 且为 2 月 29 日，则回退为当年 2 月 28 日 00:00:00；
        其他 ValueError 返回 None。非 ValueError（如类型错误）不在此捕获。
    """
    try:
        return datetime(year, month, day)
    except ValueError:
        # 与 _make_date 保持同一规则：平年 2 月 29 日按 2 月 28 日零点处理。
        if month == 2 and day == 29:
            return datetime(year, 2, 28)
        return None


def get_all_characters_remaining_days():
    """计算所有角色距离生日的剩余天数。

    返回:
        字典，键为角色名，值为距离生日的剩余天数 (找不到生日的角色值为 None)。

    补充说明:
        结果字典保持 fileOperations.read_all_characters_birthday() 所返回
        映射的键迭代顺序。实现先读一次全部生日数据以取得键，再对每个角色
        调用单角色查询；而单角色查询自身会重新读取生日 JSON，因此 N 个角色
        会触发 N+1 次文件读取，并非基于同一份内存快照计算。读取或解析文件
        的 OSError/ValueError 向上传播，不写文件、不缓存。
    """
    # 读取全部角色的生日数据
    character_birthday_data = fileOperations.read_all_characters_birthday()
    remaining_days_dict = {}
    # 逐个角色计算剩余天数并存入字典
    # 循环里的 birthday 只作为遍历出的值保留；实际计算由单角色函数按键名
    # 再次读取文件完成，因此不要在函数外误以为这里直接使用了该变量做计算。
    for character_name, birthday in character_birthday_data.items():
        remaining_days = get_selected_characters_remaining_days(character_name)
        remaining_days_dict[character_name] = remaining_days
    return remaining_days_dict


# 以下几行起是原文件已有的模块级三引号字符串字面量（位于所有函数之后，不是任何
# 函数的 docstring，也不是入口判断）；为保持可执行结构与原字符串数据不变，
# 本次仅补充说明，未改动、未删除该字符串内容。
"""if __name__ == "__main__":
    # 提示用户输入角色英文名，查询其生日剩余天数
    input_character_name = input("Enter the character's English name to get the remaining days until their birthday: ")
    selected_characters_remaining_days = get_selected_characters_remaining_days(input_character_name)
    if selected_characters_remaining_days is None:
        # 未找到该角色
        print(f"Character '{input_character_name}' not found.")
    else:
        # 打印该角色的生日剩余天数
        print(f"There are {selected_characters_remaining_days} days remaining until {input_character_name}'s birthday.")

    # 打印所有角色的生日剩余天数
    all_characters_remaining_days = get_all_characters_remaining_days()
    print(f"Remaining days until each character's birthday:\n{all_characters_remaining_days}")"""
