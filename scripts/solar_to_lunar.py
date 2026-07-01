from datetime import date, timedelta


# 农历数据：1900-2049
# 1900-01-31 是农历 1900 年正月初一
LUNAR_INFO = [
    0x04bd8, 0x04ae0, 0x0a570, 0x054d5, 0x0d260, 0x0d950, 0x16554, 0x056a0, 0x09ad0, 0x055d2,
    0x04ae0, 0x0a5b6, 0x0a4d0, 0x0d250, 0x1d255, 0x0b540, 0x0d6a0, 0x0ada2, 0x095b0, 0x14977,
    0x04970, 0x0a4b0, 0x0b4b5, 0x06a50, 0x06d40, 0x1ab54, 0x02b60, 0x09570, 0x052f2, 0x04970,
    0x06566, 0x0d4a0, 0x0ea50, 0x06e95, 0x05ad0, 0x02b60, 0x186e3, 0x092e0, 0x1c8d7, 0x0c950,
    0x0d4a0, 0x1d8a6, 0x0b550, 0x056a0, 0x1a5b4, 0x025d0, 0x092d0, 0x0d2b2, 0x0a950, 0x0b557,
    0x06ca0, 0x0b550, 0x15355, 0x04da0, 0x0a5d0, 0x14573, 0x052d0, 0x0a9a8, 0x0e950, 0x06aa0,
    0x0aea6, 0x0ab50, 0x04b60, 0x0aae4, 0x0a570, 0x05260, 0x0f263, 0x0d950, 0x05b57, 0x056a0,
    0x096d0, 0x04dd5, 0x04ad0, 0x0a4d0, 0x0d4d4, 0x0d250, 0x0d558, 0x0b540, 0x0b6a0, 0x195a6,
    0x095b0, 0x049b0, 0x0a974, 0x0a4b0, 0x0b27a, 0x06a50, 0x06d40, 0x0af46, 0x0ab60, 0x09570,
    0x04af5, 0x04970, 0x064b0, 0x074a3, 0x0ea50, 0x06b58, 0x05ac0, 0x0ab60, 0x096d5, 0x092e0,
    0x0c960, 0x0d954, 0x0d4a0, 0x0da50, 0x07552, 0x056a0, 0x0abb7, 0x025d0, 0x092d0, 0x0cab5,
    0x0a950, 0x0b4a0, 0x0baa4, 0x0ad50, 0x055d9, 0x04ba0, 0x0a5b0, 0x15176, 0x052b0, 0x0a930,
    0x07954, 0x06aa0, 0x0ad50, 0x05b52, 0x04b60, 0x0a6e6, 0x0a4e0, 0x0d260, 0x0ea65, 0x0d530,
    0x05aa0, 0x076a3, 0x096d0, 0x04bd7, 0x04ad0, 0x0a4d0, 0x1d0b6, 0x0d250, 0x0d520, 0x0dd45,
    0x0b5a0, 0x056d0, 0x055b2, 0x049b0, 0x0a577, 0x0a4b0, 0x0aa50, 0x1b255, 0x06d20, 0x0ada0,
]


HEAVENLY_STEMS = ["甲", "乙", "丙", "丁", "戊", "己", "庚", "辛", "壬", "癸"]
EARTHLY_BRANCHES = ["子", "丑", "寅", "卯", "辰", "巳", "午", "未", "申", "酉", "戌", "亥"]

CHINESE_MONTHS = [
    "正月", "二月", "三月", "四月", "五月", "六月",
    "七月", "八月", "九月", "十月", "冬月", "腊月"
]

CHINESE_DAYS = [
    "初一", "初二", "初三", "初四", "初五", "初六", "初七", "初八", "初九", "初十",
    "十一", "十二", "十三", "十四", "十五", "十六", "十七", "十八", "十九", "二十",
    "廿一", "廿二", "廿三", "廿四", "廿五", "廿六", "廿七", "廿八", "廿九", "三十"
]

TIME_BRANCH_NAMES = [
    "子时", "丑时", "寅时", "卯时", "辰时", "巳时",
    "午时", "未时", "申时", "酉时", "戌时", "亥时"
]


def ganzhi_by_index(index):
    """
    根据 60 甲子序号返回干支。
    index = 0 -> 甲子
    index = 1 -> 乙丑
    """
    return HEAVENLY_STEMS[index % 10] + EARTHLY_BRANCHES[index % 12]


def leap_month(year):
    """返回农历 year 年的闰月，0 表示没有闰月。"""
    return LUNAR_INFO[year - 1900] & 0xF


def leap_days(year):
    """返回农历 year 年闰月天数，没有闰月返回 0。"""
    if leap_month(year):
        return 30 if (LUNAR_INFO[year - 1900] & 0x10000) else 29
    return 0


def month_days(year, month):
    """返回农历 year 年 month 月的天数。"""
    return 30 if (LUNAR_INFO[year - 1900] & (0x10000 >> month)) else 29


def lunar_year_days(year):
    """返回农历 year 年全年天数。"""
    total = 0

    for month in range(1, 13):
        total += month_days(year, month)

    total += leap_days(year)

    return total


def get_lunar_months(year):
    """
    返回某农历年的月份列表。
    每项格式：
    月份, 是否闰月, 当月天数
    """
    months = []
    leap = leap_month(year)

    for month in range(1, 13):
        months.append((month, False, month_days(year, month)))

        if leap == month:
            months.append((month, True, leap_days(year)))

    return months


def ganzhi_year(lunar_year):
    """
    农历年份干支。
    例如：2026 -> 丙午
    """
    return HEAVENLY_STEMS[(lunar_year - 4) % 10] + EARTHLY_BRANCHES[(lunar_year - 4) % 12]


def ganzhi_lunar_month(lunar_year, lunar_month):
    """
    农历月份干支。

    月支固定：
    正月寅、二月卯、三月辰、四月巳、五月午、六月未、
    七月申、八月酉、九月戌、十月亥、冬月子、腊月丑。

    月干规则：
    甲己年丙作首，乙庚年戊为头，
    丙辛年庚寅起，丁壬年壬寅行，
    戊癸年甲寅起。
    """
    year_stem_index = (lunar_year - 4) % 10

    first_month_stem_map = {
        0: 2,  # 甲年 -> 丙寅月
        5: 2,  # 己年 -> 丙寅月
        1: 4,  # 乙年 -> 戊寅月
        6: 4,  # 庚年 -> 戊寅月
        2: 6,  # 丙年 -> 庚寅月
        7: 6,  # 辛年 -> 庚寅月
        3: 8,  # 丁年 -> 壬寅月
        8: 8,  # 壬年 -> 壬寅月
        4: 0,  # 戊年 -> 甲寅月
        9: 0,  # 癸年 -> 甲寅月
    }

    stem_index = (first_month_stem_map[year_stem_index] + lunar_month - 1) % 10
    branch_index = (lunar_month + 1) % 12

    return HEAVENLY_STEMS[stem_index] + EARTHLY_BRANCHES[branch_index]


def ganzhi_day_index(solar_date):
    """
    返回日期干支在 60 甲子中的索引。

    以 1900-01-31 为甲辰日作为基准。
    甲辰在 60 甲子中索引为 40。
    """
    base_date = date(1900, 1, 31)
    offset = (solar_date - base_date).days
    return (offset + 40) % 60


def ganzhi_day(solar_date):
    """返回日期干支，例如：丙子。"""
    return ganzhi_by_index(ganzhi_day_index(solar_date))


def time_branch_index(hour, minute=0):
    """
    根据小时分钟返回时辰地支索引。

    子时：23:00 - 00:59
    丑时：01:00 - 02:59
    寅时：03:00 - 04:59
    ...
    亥时：21:00 - 22:59
    """
    if not (0 <= hour <= 23):
        raise ValueError("hour 必须在 0 到 23 之间")

    if not (0 <= minute <= 59):
        raise ValueError("minute 必须在 0 到 59 之间")

    return ((hour + 1) // 2) % 12


def ganzhi_hour(solar_date, hour, minute=0, zi_hour_change_day=False):
    """
    返回时辰干支，例如：丙申。

    参数：
    zi_hour_change_day:
        False：默认按公历日期换日，23:00-23:59 仍算当天日柱。
        True：23:00-23:59 按次日的日干来起时柱，部分八字排盘采用这种算法。
    """
    used_date = solar_date

    if zi_hour_change_day and hour == 23:
        used_date = solar_date + timedelta(days=1)

    day_gz_index = ganzhi_day_index(used_date)
    day_stem_index = day_gz_index % 10
    branch_index = time_branch_index(hour, minute)

    # 五鼠遁：根据日干确定子时的天干
    first_hour_stem_map = {
        0: 0,  # 甲日 -> 甲子时
        5: 0,  # 己日 -> 甲子时
        1: 2,  # 乙日 -> 丙子时
        6: 2,  # 庚日 -> 丙子时
        2: 4,  # 丙日 -> 戊子时
        7: 4,  # 辛日 -> 戊子时
        3: 6,  # 丁日 -> 庚子时
        8: 6,  # 壬日 -> 庚子时
        4: 8,  # 戊日 -> 壬子时
        9: 8,  # 癸日 -> 壬子时
    }

    stem_index = (first_hour_stem_map[day_stem_index] + branch_index) % 10

    return HEAVENLY_STEMS[stem_index] + EARTHLY_BRANCHES[branch_index]


def format_lunar_date(lunar_year, lunar_month, lunar_day, is_leap_month=False):
    """格式化普通农历日期，例如：丙午年五月十七日。"""
    year_text = ganzhi_year(lunar_year) + "年"

    month_text = CHINESE_MONTHS[lunar_month - 1]
    if is_leap_month:
        month_text = "闰" + month_text

    day_text = CHINESE_DAYS[lunar_day - 1] + "日"

    return year_text + month_text + day_text


def format_ganzhi_datetime(lunar_year, lunar_month, solar_date, hour, minute=0, zi_hour_change_day=False):
    """格式化四柱干支，例如：丙午年甲午月丙子日丙申时。"""
    return (
        ganzhi_year(lunar_year) + "年" +
        ganzhi_lunar_month(lunar_year, lunar_month) + "月" +
        ganzhi_day(solar_date) + "日" +
        ganzhi_hour(solar_date, hour, minute, zi_hour_change_day) + "时"
    )


def solar_to_lunar(year, month, day, hour=0, minute=0, zi_hour_change_day=False):
    """
    阳历转阴历/农历，并返回年、月、日、时干支。

    参数：
    year, month, day:
        阳历年月日。

    hour, minute:
        24 小时制时间。
        例如：15, 30 表示 15:30。

    zi_hour_change_day:
        False：默认 00:00 换日。
        True：23:00 就按次日来起时柱。

    返回结果示例：
    {
        "solar_datetime": "2026-07-01 15:30",
        "lunar_year": 2026,
        "lunar_month": 5,
        "lunar_day": 17,
        "is_leap_month": False,
        "lunar_text": "丙午年五月十七日",
        "ganzhi_year": "丙午",
        "ganzhi_month": "甲午",
        "ganzhi_day": "丙子",
        "ganzhi_hour": "丙申",
        "time_branch": "申时",
        "ganzhi_text": "丙午年甲午月丙子日丙申时"
    }
    """
    solar_date = date(year, month, day)

    if not (0 <= hour <= 23):
        raise ValueError("hour 必须在 0 到 23 之间")

    if not (0 <= minute <= 59):
        raise ValueError("minute 必须在 0 到 59 之间")

    base_date = date(1900, 1, 31)

    min_date = base_date
    max_year = 1900 + len(LUNAR_INFO) - 1

    if solar_date < min_date:
        raise ValueError("日期超出支持范围：不能早于 1900-01-31")

    if year > max_year:
        raise ValueError(f"日期超出支持范围：当前数据最大支持到 {max_year} 年")

    offset = (solar_date - base_date).days

    lunar_year = 1900

    while lunar_year <= max_year:
        days_in_year = lunar_year_days(lunar_year)

        if offset < days_in_year:
            break

        offset -= days_in_year
        lunar_year += 1

    for lunar_month, is_leap, days_in_month in get_lunar_months(lunar_year):
        if offset < days_in_month:
            lunar_day = offset + 1

            normal_lunar_text = format_lunar_date(
                lunar_year,
                lunar_month,
                lunar_day,
                is_leap
            )

            gz_year = ganzhi_year(lunar_year)
            gz_month = ganzhi_lunar_month(lunar_year, lunar_month)
            gz_day = ganzhi_day(solar_date)
            gz_hour = ganzhi_hour(
                solar_date,
                hour,
                minute,
                zi_hour_change_day
            )

            gz_text = (
                gz_year + "年" +
                gz_month + "月" +
                gz_day + "日" +
                gz_hour + "时"
            )

            branch_idx = time_branch_index(hour, minute)

            return {
                "solar_datetime": f"{solar_date.isoformat()} {hour:02d}:{minute:02d}",

                # 普通农历
                "lunar_year": lunar_year,
                "lunar_month": lunar_month,
                "lunar_day": lunar_day,
                "is_leap_month": is_leap,
                "lunar_text": normal_lunar_text,

                # 干支四柱
                "ganzhi_year": gz_year,
                "ganzhi_month": gz_month,
                "ganzhi_day": gz_day,
                "ganzhi_hour": gz_hour,
                "time_branch": TIME_BRANCH_NAMES[branch_idx],
                "ganzhi_text": gz_text,

                # 组合展示
                "full_text": f"{gz_text}（农历{normal_lunar_text}）"
            }

        offset -= days_in_month

    raise ValueError("转换失败，请检查输入日期")
