"""
主题系统 - 提供日间/夜间/护眼三种阅读模式
"""
from dataclasses import dataclass
from typing import Dict


@dataclass
class Theme:
    """主题配置"""
    name: str
    display_name: str
    bg_color: str           # 背景色
    text_color: str         # 文字颜色
    toolbar_bg: str         # 工具栏背景
    toolbar_icon: str       # 工具栏图标颜色
    sidebar_bg: str         # 侧边栏背景
    accent_color: str       # 强调色
    border_color: str       # 边框颜色
    hover_color: str        # 悬停颜色
    scrollbar_color: str    # 滚动条颜色


# 预设主题
THEMES: Dict[str, Theme] = {
    "day": Theme(
        name="day",
        display_name="日间模式",
        bg_color="#FFFFFF",
        text_color="#2C3E50",
        toolbar_bg="#F8F9FA",
        toolbar_icon="#495057",
        sidebar_bg="#F1F3F5",
        accent_color="#3498DB",
        border_color="#DEE2E6",
        hover_color="#E9ECEF",
        scrollbar_color="#CED4DA"
    ),
    "night": Theme(
        name="night",
        display_name="夜间模式",
        bg_color="#1A1A2E",
        text_color="#B8B8C8",
        toolbar_bg="#16213E",
        toolbar_icon="#A0A0B0",
        sidebar_bg="#0F0F1A",
        accent_color="#4ECDC4",
        border_color="#2A2A4A",
        hover_color="#252545",
        scrollbar_color="#3A3A5A"
    ),
    "eye": Theme(
        name="eye",
        display_name="护眼模式",
        bg_color="#F5EDDC",
        text_color="#5D4E37",
        toolbar_bg="#EBE3D2",
        toolbar_icon="#6D5E47",
        sidebar_bg="#E5DDC8",
        accent_color="#8B7355",
        border_color="#D5C9B0",
        hover_color="#EDE5D4",
        scrollbar_color="#C5B99A"
    ),
    # 额外主题：深绿护眼
    "green": Theme(
        name="green",
        display_name="绿野模式",
        bg_color="#CCE8CF",
        text_color="#2D4A32",
        toolbar_bg="#B8DDB8",
        toolbar_icon="#3D5A42",
        sidebar_bg="#A8CDA8",
        accent_color="#4A7C50",
        border_color="#98BD98",
        hover_color="#BCE8BC",
        scrollbar_color="#88AD88"
    ),
}


def get_theme(name: str) -> Theme:
    """获取主题配置"""
    return THEMES.get(name, THEMES["day"])


def get_all_themes() -> Dict[str, Theme]:
    """获取所有主题"""
    return THEMES.copy()


def get_theme_names() -> list:
    """获取所有主题名称列表"""
    return [(t.name, t.display_name) for t in THEMES.values()]


# 系统字体列表（常用中文字体）
FONT_FAMILIES = [
    ("Microsoft YaHei", "微软雅黑"),
    ("SimSun", "宋体"),
    ("SimHei", "黑体"),
    ("KaiTi", "楷体"),
    ("FangSong", "仿宋"),
    ("Microsoft JhengHei", "微软正黑"),
    ("Source Han Sans CN", "思源黑体"),
    ("Source Han Serif CN", "思源宋体"),
    ("Noto Sans CJK SC", "Noto黑体"),
    ("PingFang SC", "苹方"),
    ("Hiragino Sans GB", "冬青黑体"),
]


def get_font_families() -> list:
    """获取可用字体列表"""
    return FONT_FAMILIES.copy()
