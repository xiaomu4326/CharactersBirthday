"""软件最初的默认角色数据（「恢复初始设置」时用来还原）。

内容来自随软件分发的 data/characters_birthday_data.json 与 data/characters_name.json，
运行时的增删改只写 data/ 下的用户数据，不会改动这里的默认值。

补充说明：
- 首次启动且没有可迁移的旧版数据时，userData 会复制这里的字典生成用户
  数据目录中的 characters_birthday_data.json 与 characters_name.json；
  fileOperations.reset_to_defaults() 也通过 dict(...) 浅拷贝这两个字典来
  恢复初始角色。实际写入位置由 paths.user_data_dir() 决定（通常是
  %APPDATA%\\CharactersBirthday），不是随程序分发的只读 data/ 目录。
- 两个字典都是普通 dict，导入时只构造数据，不进行文件或界面操作。当前
  各含 31 个角色，键集合与迭代顺序一致；键名是程序内部标识，同时用于
  关联两张表、收藏记录以及导入/导出匹配，不能随意改名或只改其中一张表。
- DEFAULT_BIRTHDAYS 的值为 "MM-DD" 字符串；DEFAULT_NAMES 的值为界面显
  示名称（可为日文汉字、假名或外文），名称本身不保证唯一，不能替代键名。
- 特殊设定日期（如月見ヤチヨ的 "08-32"）是游戏设定，remainDays 会把不
  存在的日期按“下个月 1 日 00:00”处理，因此这里必须保持原始写法。
- 约定把本模块的字典当作只读模板；运行期增删改应作用于读出的副本或用户
  JSON，不要原地修改 DEFAULT_BIRTHDAYS / DEFAULT_NAMES。
"""

# ---------- 默认生日表 ----------
# 映射：角色内部键名（str） -> 生日（str，"MM-DD"）。当前共 31 项，键顺序
# 与 DEFAULT_NAMES 一致；新增默认角色时两张表必须成对维护。
DEFAULT_BIRTHDAYS = {
    'OumiShiori': '04-01',
    'YashiroMiko': '10-22',
    'YaotoseHinako': '07-02',
    'MiyagiShiori': '09-25',
    'SendaiHatsuki': '08-23',
    'AdachiSakura': '10-19',
    'ShimamuraHōgetsu': '04-10',
    'KinoHimari': '07-18',
    'AsanaGiyori': '11-26',
    'MizukguchiAki': '04-12',
    'IzumiShiho': '10-16',
    'KamiinaBotan': '04-07',
    'TonamiIbuki': '08-08',
    'NanamiTōko': '02-19',
    'KoitoYū': '04-05',
    'AmaoriRenako': '03-03',
    'KoyanagiKaho': '04-10',
    'AmaoriHaruna': '05-28',
    'KotoSatsuki': '07-26',
    'ŌdzukaMai': '08-31',
    'SenaAjisai': '12-12',
    'Anisphia': '04-16',
    'Euphyllia': '11-10',
    'TotsukiShīna': '11-14',
    'KagariMimi': '12-03',
    'SakayoriIroha': '05-11',
    'Kaguya': '07-12',
    'RunamiYachiyo': '08-32',  # 设定上的虚拟日期，由 remainDays 按 9 月 1 日规则处理
    'ClaireFrancois': '03-28',
    'RaeTaylor': '07-19',
    'Tohru': '06-30',
}

# ---------- 默认显示名表 ----------
# 映射：与 DEFAULT_BIRTHDAYS 相同的内部键名 -> 界面展示名称（str）。值可含
# 日文汉字、假名或以点分隔的外文名；只用于显示，不应当作唯一标识或路径。
DEFAULT_NAMES = {
    'OumiShiori': '近江汐莉',
    'YashiroMiko': '社美胡',
    'YaotoseHinako': '八百歳比名子',
    'MiyagiShiori': '宮城志緒里',
    'SendaiHatsuki': '仙台葉月',
    'AdachiSakura': '安達桜',
    'ShimamuraHōgetsu': '島村抱月',
    'KinoHimari': '木野ひまり',
    'AsanaGiyori': '朝凪依',
    'MizukguchiAki': '水口亜季',
    'IzumiShiho': '泉志帆',
    'KamiinaBotan': '上伊那ぼたん',
    'TonamiIbuki': '砺波いぶき',
    'NanamiTōko': '七海燈子',
    'KoitoYū': '小糸侑',
    'AmaoriRenako': '甘織れな子',
    'KoyanagiKaho': '小柳香穂',
    'AmaoriHaruna': '甘織遥奈',
    'KotoSatsuki': '琴紗月',
    'ŌdzukaMai': '王塚真唯',
    'SenaAjisai': '瀬名紫陽花',
    'Anisphia': 'アニスフィア',
    'Euphyllia': 'ユフィリア',
    'TotsukiShīna': 'トツキ・シーナ',
    'KagariMimi': 'カガリ・ミミ',
    'SakayoriIroha': '酒寄彩葉',
    'Kaguya': 'かぐや',
    'RunamiYachiyo': '月見ヤチヨ',
    'ClaireFrancois': 'クレア・フランソワ',
    'RaeTaylor': 'レイ・テイラー',
    'Tohru': 'トール',
}
