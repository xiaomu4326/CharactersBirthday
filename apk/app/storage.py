"""Flet 客户端键值存储访问（兼容旧版 shared_preferences 与 Flet 1.0.5+ SharedPreferences 服务）。

模块职责：屏蔽不同 Flet 版本的键值存储 API 差异，为上层提供统一的异步 get/set 对象获取入口。
主要符号：_storage(page)。所有具体键名和 JSON 编解码由调用方负责，本模块不解释存储内容。
依赖：flet；新版走 ft.SharedPreferences 服务，旧版优先使用 page.shared_preferences，其次
page.client_storage。
数据流/副作用：_storage 只读取 page 属性；在老版本直接返回已有存储对象，在新版本按页面惰性
构造一次 ft.SharedPreferences()，并尝试缓存到 page._birthday_storage。构造或缓存环节的异常
不会向外抛出：构造函数失败时返回 None，缓存赋值失败则忽略并返回本次实例；调用方把 None
视为存储不可用。真正的读写发生在调用方 await storage.get/set 时，本模块自身不落盘、不联网。
"""
import flet as ft

def _storage(page):
    """取客户端的持久化键值存储。

    旧版 Flet：page.shared_preferences（1.0 起更名）/ page.client_storage。
    Flet 1.0.5+：上面两个属性已不存在，存储改为 SharedPreferences 服务——
    在页面上下文里构造 ft.SharedPreferences() 时会自动注册到当前 page，
    之后用 await prefs.get/set 读写。这里按页面缓存同一个实例复用。

    参数：
    - page：Flet Page 对象（或提供相应属性的页面替身）。

    返回：可 await get/set 的存储对象；若页面没有任何受支持的存储属性、Flet 未提供
    SharedPreferences 类，或其实例化抛异常，则返回 None。本函数不向调用方抛出这些异常。
    副作用：新版路径可能创建服务并写入 page._birthday_storage 作为缓存；若该属性不允许
    赋值，则忽略赋值异常，本次仍返回新实例。缓存命中时不再重复实例化。
    """
    # 旧版兼容：先找 1.0 起更名的 shared_preferences，再回退到更老的 client_storage；
    # 使用 or 意味着假值对象也视作不可用，继续尝试下一兼容分支。
    legacy = getattr(page, "shared_preferences", None) or getattr(page, "client_storage", None)
    if legacy is not None:
        return legacy
    # Flet 1.0.5+ 不再把存储挂在 page 上，改为在页面上下文里构造服务对象。
    prefs_cls = getattr(ft, "SharedPreferences", None)
    if prefs_cls is None:
        return None
    # 同一 page 复用同一个服务实例，避免每次操作都重新注册/创建。
    prefs = getattr(page, "_birthday_storage", None)
    if prefs is None:
        try:
            prefs = prefs_cls()
        except Exception:
            # 服务不可用或不在页面上下文时按“存储不可用”处理，由调用方提示保存失败。
            return None
        try:
            page._birthday_storage = prefs
        except Exception:
            # page 可能禁止动态属性；缓存失败不影响本次返回实例，只是下次会再构造。
            pass
    return prefs
