"""
FletReader - 轻量级阅读器
章节+子分页混合模式 - 章节跳转准确，长章节自动拆分
"""
import flet as ft
import asyncio
import os
from typing import Optional
from pathlib import Path

from config import ConfigManager
from book_parser import StreamingBookReader
from themes import get_theme, get_all_themes


class FletReader:
    """FletReader 阅读器主类"""
    
    def __init__(self, page: ft.Page):
        self.page = page
        self.config = ConfigManager()
        
        # 流式读取器
        self.reader: Optional[StreamingBookReader] = None
        
        # 当前页码
        self.current_page = 0
        self.total_pages = 0
        
        # UI状态
        self.sidebar_visible = False
        self.settings_visible = False
        self.auto_scroll_active = False
        self._scroll_task = None
        
        # 目录分页状态
        self.toc_page = 0
        self.toc_page_size = 50  # 每页显示50个章节
        
        # 系列阅读状态
        self.current_series_id = None  # 当前正在阅读的系列ID
        self.current_series_book_index = 0  # 当前在系列中的书籍索引
        
        # 透明模式状态
        self.click_through_enabled = False
        self._hwnd = None  # Windows 窗口句柄
        
        # 当前主题
        self.current_theme = get_theme(self.config.config.reading.theme)
        
        # 初始化
        self._setup_page()
        self._build_ui()
    
    def _setup_page(self):
        """配置页面"""
        cfg = self.config.config.window
        
        self.page.title = "FletReader"
        self.page.window.width = cfg.width
        self.page.window.height = cfg.height
        self.page.window.min_width = 400
        self.page.window.min_height = 300
        
        if cfg.left > 0:
            self.page.window.left = cfg.left
        if cfg.top > 0:
            self.page.window.top = cfg.top
        
        # 置顶模式
        self.is_pinned = cfg.always_on_top
        self.page.window.always_on_top = self.is_pinned
        
        # 透明度
        self.page.window.opacity = cfg.opacity
        
        self.page.padding = 0
        self.page.spacing = 0
        self.page.bgcolor = self.current_theme.bg_color
        
        self.page.on_keyboard_event = self._on_keyboard
        self.page.window.on_event = self._on_window_event
    
    def _on_keyboard(self, e: ft.KeyboardEvent):
        """键盘事件"""
        if e.key == " " and self.reader:
            self._toggle_auto_scroll()
        elif e.key == "Escape":
            if self.click_through_enabled:
                # 按 ESC 关闭鼠标穿透
                self._toggle_click_through()
            elif self.sidebar_visible:
                self._toggle_sidebar()
            elif self.settings_visible:
                self._toggle_settings()
        elif e.key == "Arrow Left" or e.key == "Page Up":
            self._prev_page()
        elif e.key == "Arrow Right" or e.key == "Page Down":
            self._next_page()
        elif e.key == "T" and e.ctrl:
            # Ctrl+T 切换鼠标穿透
            self._toggle_click_through()
    
    def _on_window_event(self, e):
        """窗口事件"""
        if e.data == "close":
            self._save_state()
    
    def _create_pin_button(self, theme):
        """创建置顶按钮"""
        self.pin_button = ft.IconButton(
            icon=ft.Icons.PUSH_PIN if self.is_pinned else ft.Icons.PUSH_PIN_OUTLINED,
            icon_color=ft.Colors.AMBER_400 if self.is_pinned else theme.toolbar_icon,
            tooltip="置顶模式 (当前: 开启)" if self.is_pinned else "置顶模式 (当前: 关闭)",
            on_click=lambda e: self._toggle_pin(),
        )
        return self.pin_button
    
    def _toggle_pin(self):
        """切换置顶模式"""
        self.is_pinned = not self.is_pinned
        self.page.window.always_on_top = self.is_pinned
        
        # 更新按钮图标
        theme = self.current_theme
        self.pin_button.icon = ft.Icons.PUSH_PIN if self.is_pinned else ft.Icons.PUSH_PIN_OUTLINED
        self.pin_button.icon_color = ft.Colors.AMBER_400 if self.is_pinned else theme.toolbar_icon
        self.pin_button.tooltip = "置顶模式 (当前: 开启)" if self.is_pinned else "置顶模式 (当前: 关闭)"
        
        # 保存配置
        self.config.config.window.always_on_top = self.is_pinned
        self.config.save_config()
        
        self.page.update()
    
    def _on_opacity_change(self, e):
        """透明度改变"""
        opacity = e.control.value
        self.page.window.opacity = opacity
        self.opacity_label.value = f"透明度: {int(opacity * 100)}%"
        
        # 保存配置
        self.config.config.window.opacity = opacity
        self.config.save_config()
        
        self.page.update()
    
    def _on_click_through_change(self, e):
        """切换鼠标穿透（从开关）"""
        self.click_through_enabled = e.control.value
        self._set_click_through(self.click_through_enabled)
        self.page.update()
    
    def _toggle_click_through(self):
        """切换鼠标穿透（快捷键）"""
        self.click_through_enabled = not self.click_through_enabled
        self._set_click_through(self.click_through_enabled)
        
        # 同步开关状态
        if hasattr(self, 'click_through_switch'):
            self.click_through_switch.value = self.click_through_enabled
        
        self.page.update()
    
    def _set_click_through(self, enabled: bool):
        """设置鼠标穿透（仅Windows）"""
        import sys
        if sys.platform != 'win32':
            return
        
        try:
            import ctypes
            from ctypes import wintypes
            
            user32 = ctypes.windll.user32
            
            # 获取窗口句柄（获取前台窗口，应该是我们的窗口）
            hwnd = user32.GetForegroundWindow()
            
            GWL_EXSTYLE = -20
            WS_EX_TRANSPARENT = 0x00000020
            WS_EX_LAYERED = 0x00080000
            
            # 获取当前样式
            style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            
            if enabled:
                # 启用穿透：添加 WS_EX_TRANSPARENT 和 WS_EX_LAYERED
                new_style = style | WS_EX_TRANSPARENT | WS_EX_LAYERED
            else:
                # 禁用穿透：移除 WS_EX_TRANSPARENT
                new_style = (style | WS_EX_LAYERED) & ~WS_EX_TRANSPARENT
            
            user32.SetWindowLongW(hwnd, GWL_EXSTYLE, new_style)
            
        except Exception as ex:
            print(f"设置鼠标穿透失败: {ex}")
    
    def _build_ui(self):
        """构建UI"""
        theme = self.current_theme
        cfg = self.config.config.reading
        
        # 文件选择器
        self.file_picker = ft.FilePicker()
        
        # ===== 工具栏 =====
        self.title_text = ft.Text(
            "FletReader",
            size=14,
            color=theme.text_color,
            weight=ft.FontWeight.W_500,
        )
        
        self.toolbar = ft.Container(
            content=ft.Row([
                ft.Row([
                    ft.IconButton(
                        icon=ft.Icons.MENU_BOOK,
                        icon_color=theme.toolbar_icon,
                        tooltip="目录",
                        on_click=lambda e: self._toggle_sidebar(),
                    ),
                    ft.IconButton(
                        icon=ft.Icons.LIBRARY_BOOKS,
                        icon_color=theme.toolbar_icon,
                        tooltip="书架",
                        on_click=lambda e: self._toggle_bookshelf(),
                    ),
                    ft.IconButton(
                        icon=ft.Icons.FOLDER_OPEN,
                        icon_color=theme.toolbar_icon,
                        tooltip="打开文件",
                        on_click=lambda e: self._open_file(),
                    ),
                ], spacing=0),
                ft.Container(content=self.title_text, expand=True, alignment=ft.Alignment.CENTER),
                ft.Row([
                    ft.IconButton(
                        icon=ft.Icons.PLAY_CIRCLE_OUTLINE,
                        icon_color=theme.toolbar_icon,
                        tooltip="自动滚动 (空格键)",
                        on_click=lambda e: self._toggle_auto_scroll(),
                    ),
                    self._create_pin_button(theme),
                    ft.IconButton(
                        icon=ft.Icons.SETTINGS,
                        icon_color=theme.toolbar_icon,
                        tooltip="设置",
                        on_click=lambda e: self._toggle_settings(),
                    ),
                    ft.IconButton(
                        icon=ft.Icons.COFFEE,
                        icon_color=ft.Colors.AMBER_400,
                        tooltip="Buy me a coffee ☕",
                        on_click=lambda e: self._show_donate_dialog(),
                    ),
                ], spacing=0),
            ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
            bgcolor=theme.toolbar_bg,
            padding=ft.Padding(8, 4, 8, 4),
            border=ft.Border(bottom=ft.BorderSide(1, theme.border_color)),
        )
        
        # ===== 侧边栏（目录）=====
        self.toc_list = ft.ListView(spacing=2, padding=10, expand=True)
        self.toc_page_label = ft.Text("", size=11, color=ft.Colors.with_opacity(0.6, theme.text_color))
        self.toc_prev_btn = ft.IconButton(
            icon=ft.Icons.KEYBOARD_ARROW_UP,
            icon_size=20,
            tooltip="上一批章节",
            on_click=lambda e: self._toc_prev_page(),
            disabled=True,
        )
        self.toc_next_btn = ft.IconButton(
            icon=ft.Icons.KEYBOARD_ARROW_DOWN,
            icon_size=20,
            tooltip="下一批章节",
            on_click=lambda e: self._toc_next_page(),
            disabled=True,
        )
        self.toc_locate_btn = ft.TextButton(
            content=ft.Text("定位当前", size=11),
            on_click=lambda e: self._toc_locate_current(),
        )
        
        self.sidebar = ft.Container(
            content=ft.Column([
                ft.Container(
                    content=ft.Row([
                        ft.Text("目录", size=16, weight=ft.FontWeight.W_600, color=theme.text_color),
                        ft.IconButton(icon=ft.Icons.CLOSE, icon_size=18, on_click=lambda e: self._toggle_sidebar()),
                    ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
                    padding=ft.Padding(16, 12, 8, 8),
                    border=ft.Border(bottom=ft.BorderSide(1, theme.border_color)),
                ),
                self.toc_list,
                # 目录分页控件
                ft.Container(
                    content=ft.Row([
                        self.toc_prev_btn,
                        ft.Column([
                            self.toc_page_label,
                            self.toc_locate_btn,
                        ], spacing=0, horizontal_alignment=ft.CrossAxisAlignment.CENTER),
                        self.toc_next_btn,
                    ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
                    padding=ft.Padding(8, 4, 8, 4),
                    border=ft.Border(top=ft.BorderSide(1, theme.border_color)),
                ),
            ], spacing=0, expand=True),
            width=280,
            bgcolor=theme.sidebar_bg,
            visible=False,
        )
        
        # ===== 设置面板 =====
        self.font_size_slider = ft.Slider(
            min=12, max=32, divisions=20, value=cfg.font_size,
            label="{value}", on_change=self._on_font_size_change,
        )
        self.line_height_slider = ft.Slider(
            min=1.2, max=3.0, divisions=18, value=cfg.line_height,
            label="{value}", on_change=self._on_line_height_change,
        )
        self.scroll_speed_slider = ft.Slider(
            min=50, max=1000, divisions=19, value=min(cfg.auto_scroll_speed, 1000),
            label="{value} px/s", on_change=self._on_scroll_speed_change,
        )
        
        # 透明度控制
        window_cfg = self.config.config.window
        self.opacity_slider = ft.Slider(
            min=0.1, max=1.0, divisions=18, value=window_cfg.opacity,
            label="{value}", on_change=self._on_opacity_change,
        )
        self.opacity_label = ft.Text(f"透明度: {int(window_cfg.opacity * 100)}%", size=13, color=theme.text_color)
        
        self.click_through_switch = ft.Switch(
            value=getattr(self, 'click_through_enabled', False),
            on_change=self._on_click_through_change,
            active_color=ft.Colors.AMBER_400,
        )
        
        theme_options = [ft.DropdownOption(key=t.name, text=t.display_name) for t in get_all_themes().values()]
        self.theme_dropdown = ft.Dropdown(
            options=theme_options, value=theme.name, width=180,
            on_select=self._on_theme_change,
        )
        
        self.settings_panel = ft.Container(
            content=ft.Column([
                ft.Container(
                    content=ft.Row([
                        ft.Text("设置", size=16, weight=ft.FontWeight.W_600, color=theme.text_color),
                        ft.IconButton(icon=ft.Icons.CLOSE, icon_size=18, on_click=lambda e: self._toggle_settings()),
                    ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
                    padding=ft.Padding(16, 12, 8, 8),
                    border=ft.Border(bottom=ft.BorderSide(1, theme.border_color)),
                ),
                ft.Container(
                    content=ft.Column([
                        ft.Text("主题", size=13, color=theme.text_color),
                        self.theme_dropdown,
                        ft.Divider(),
                        ft.Text("字号", size=13, color=theme.text_color),
                        self.font_size_slider,
                        ft.Text("行距", size=13, color=theme.text_color),
                        self.line_height_slider,
                        ft.Text("滚动速度", size=13, color=theme.text_color),
                        self.scroll_speed_slider,
                        ft.Divider(),
                        self.opacity_label,
                        self.opacity_slider,
                        ft.Row([
                            ft.Text("鼠标穿透", size=13, color=theme.text_color),
                            ft.Container(expand=True),
                            self.click_through_switch,
                        ]),
                        ft.Text("按 ESC 或 Ctrl+T 取消穿透", size=10, color=ft.Colors.with_opacity(0.5, theme.text_color)),
                    ], spacing=8),
                    padding=16,
                ),
            ], spacing=0, scroll=ft.ScrollMode.AUTO, expand=True),
            width=260,
            bgcolor=theme.sidebar_bg,
            visible=False,
        )
        
        # ===== 书架面板 =====
        self.bookshelf_list = ft.ListView(spacing=4, padding=10, expand=True)
        self.bookshelf_panel = ft.Container(
            content=ft.Column([
                ft.Container(
                    content=ft.Row([
                        ft.Text("书架", size=16, weight=ft.FontWeight.W_600, color=theme.text_color),
                        ft.IconButton(icon=ft.Icons.CLOSE, icon_size=18, on_click=lambda e: self._toggle_bookshelf()),
                    ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
                    padding=ft.Padding(16, 12, 8, 8),
                    border=ft.Border(bottom=ft.BorderSide(1, theme.border_color)),
                ),
                self.bookshelf_list,
            ], spacing=0, expand=True),
            width=320,
            bgcolor=theme.sidebar_bg,
            visible=False,
        )
        self.bookshelf_visible = False
        
        # ===== 阅读内容区 =====
        self.content_text = ft.Text(
            "",
            size=cfg.font_size,
            color=theme.text_color,
            font_family=cfg.font_family,
            selectable=False,
            style=ft.TextStyle(height=cfg.line_height),
        )
        
        self.content_column = ft.Column(
            controls=[
                ft.Container(
                    content=self.content_text,
                    padding=ft.Padding(24, 16, 24, 16),
                ),
            ],
            scroll=ft.ScrollMode.AUTO,
            expand=True,
        )
        
        # 翻页导航栏
        self.progress_label = ft.Text("", size=12, color=ft.Colors.with_opacity(0.7, theme.text_color))
        self.chapter_label = ft.Text("", size=11, color=ft.Colors.with_opacity(0.5, theme.text_color), max_lines=1, overflow=ft.TextOverflow.ELLIPSIS)
        
        self.prev_btn = ft.IconButton(
            icon=ft.Icons.KEYBOARD_ARROW_LEFT,
            tooltip="上一页 (← / PageUp)",
            on_click=lambda e: self._prev_page(),
            icon_color=theme.text_color,
            disabled=True,
        )
        self.next_btn = ft.IconButton(
            icon=ft.Icons.KEYBOARD_ARROW_RIGHT,
            tooltip="下一页 (→ / PageDown)",
            on_click=lambda e: self._next_page(),
            icon_color=theme.text_color,
            disabled=True,
        )
        
        self.nav_bar = ft.Container(
            content=ft.Column([
                ft.Row([
                    self.prev_btn,
                    ft.Column([
                        self.chapter_label,
                        self.progress_label,
                    ], spacing=0, horizontal_alignment=ft.CrossAxisAlignment.CENTER),
                    self.next_btn,
                ], alignment=ft.MainAxisAlignment.CENTER, spacing=8),
            ], spacing=0),
            bgcolor=theme.toolbar_bg,
            padding=ft.Padding(8, 4, 8, 4),
            border=ft.Border(top=ft.BorderSide(1, theme.border_color)),
            visible=False,
        )
        
        # ===== 欢迎页 =====
        last_book = self.config.config.last_book.file_path
        has_last_book = last_book and Path(last_book).exists()
        
        welcome_buttons = [
            ft.FilledButton(
                content=ft.Row([
                    ft.Icon(ft.Icons.FOLDER_OPEN, size=18, color=ft.Colors.WHITE),
                    ft.Text("打开书籍", color=ft.Colors.WHITE),
                ], spacing=8, alignment=ft.MainAxisAlignment.CENTER),
                on_click=lambda e: self._open_file(),
            ),
        ]
        
        if has_last_book:
            book_name = Path(last_book).stem[:20]
            welcome_buttons.insert(0, ft.FilledButton(
                content=ft.Row([
                    ft.Icon(ft.Icons.HISTORY, size=18, color=ft.Colors.WHITE),
                    ft.Text(f"继续阅读: {book_name}", color=ft.Colors.WHITE),
                ], spacing=8, alignment=ft.MainAxisAlignment.CENTER),
                on_click=lambda e: self._load_book(last_book),
                style=ft.ButtonStyle(bgcolor=ft.Colors.GREEN_700),
            ))
        
        self.welcome_view = ft.Container(
            content=ft.Column([
                ft.Container(expand=True),
                ft.Icon(ft.Icons.AUTO_STORIES, size=64, color=ft.Colors.with_opacity(0.3, theme.text_color)),
                ft.Text("FletReader", size=24, color=theme.text_color, weight=ft.FontWeight.W_300),
                ft.Text("轻量级阅读器", size=12, color=ft.Colors.with_opacity(0.5, theme.text_color)),
                ft.Container(height=24),
                ft.Column(welcome_buttons, spacing=8, horizontal_alignment=ft.CrossAxisAlignment.CENTER),
                ft.Container(height=8),
                ft.Text("支持 TXT、EPUB 格式", size=11, color=ft.Colors.with_opacity(0.4, theme.text_color)),
                ft.Container(expand=True),
                ft.Text("快捷键: ←→翻页, 空格=自动滚动, ESC=关闭面板", size=10, color=ft.Colors.with_opacity(0.3, theme.text_color)),
                ft.Container(height=16),
            ], horizontal_alignment=ft.CrossAxisAlignment.CENTER, expand=True),
            bgcolor=theme.bg_color,
            expand=True,
            visible=True,
        )
        
        # 阅读视图
        self.reading_view = ft.Container(
            content=ft.Column([
                ft.Container(content=self.content_column, expand=True),
                self.nav_bar,
            ], spacing=0),
            bgcolor=theme.bg_color,
            expand=True,
            visible=False,
        )
        
        # ===== 主布局 =====
        self.main_content = ft.Container(
            content=self.welcome_view,
            expand=True,
        )
        
        main_layout = ft.Column([
            self.toolbar,
            ft.Row([
                self.sidebar,
                self.bookshelf_panel,
                self.main_content,
                self.settings_panel,
            ], spacing=0, expand=True),
        ], spacing=0, expand=True)
        
        self.page.add(main_layout)
    
    def _toggle_sidebar(self):
        """切换目录"""
        self.sidebar_visible = not self.sidebar_visible
        self.sidebar.visible = self.sidebar_visible
        if self.sidebar_visible:
            if self.settings_visible:
                self.settings_visible = False
                self.settings_panel.visible = False
            if self.bookshelf_visible:
                self.bookshelf_visible = False
                self.bookshelf_panel.visible = False
        self.page.update()
    
    def _toggle_settings(self):
        """切换设置"""
        self.settings_visible = not self.settings_visible
        self.settings_panel.visible = self.settings_visible
        if self.settings_visible and self.sidebar_visible:
            self.sidebar_visible = False
            self.sidebar.visible = False
        if self.settings_visible and self.bookshelf_visible:
            self.bookshelf_visible = False
            self.bookshelf_panel.visible = False
        self.page.update()
    
    def _toggle_bookshelf(self):
        """切换书架"""
        self.bookshelf_visible = not self.bookshelf_visible
        self.bookshelf_panel.visible = self.bookshelf_visible
        
        # 关闭其他面板
        if self.bookshelf_visible:
            if self.sidebar_visible:
                self.sidebar_visible = False
                self.sidebar.visible = False
            if self.settings_visible:
                self.settings_visible = False
                self.settings_panel.visible = False
            # 刷新书架列表
            self._update_bookshelf_list()
        
        self.page.update()
    
    def _update_bookshelf_list(self):
        """更新书架列表显示（支持系列）"""
        theme = self.current_theme
        bookshelf = self.config.get_bookshelf()
        all_series = self.config.get_all_series()
        
        self.bookshelf_list.controls.clear()
        
        if not bookshelf and not all_series:
            self.bookshelf_list.controls.append(
                ft.Container(
                    content=ft.Column([
                        ft.Icon(ft.Icons.LIBRARY_BOOKS, size=48, color=ft.Colors.with_opacity(0.3, theme.text_color)),
                        ft.Text("书架空空如也", size=14, color=ft.Colors.with_opacity(0.5, theme.text_color)),
                        ft.Text("打开书籍后会自动添加", size=11, color=ft.Colors.with_opacity(0.3, theme.text_color)),
                    ], horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=8),
                    padding=ft.Padding(20, 40, 20, 40),
                    alignment=ft.Alignment.CENTER,
                )
            )
            return
        
        # 收集已经在系列中的书籍路径
        books_in_series = set()
        for s in all_series:
            for bp in s.get("books", []):
                books_in_series.add(bp)
        
        # 1. 先显示系列
        for series in all_series:
            series_id = series.get("id", "")
            series_name = series.get("name", "未命名系列")
            series_books = series.get("books", [])
            current_idx = series.get("current_book_index", 0)
            
            # 计算系列总进度
            total_progress = 0
            valid_books = 0
            for bp in series_books:
                for item in bookshelf:
                    if item.get("file_path") == bp:
                        pg = item.get("page_index", 0)
                        tt = item.get("total_pages", 1)
                        total_progress += (pg + 1) / max(tt, 1) * 100
                        valid_books += 1
                        break
            avg_progress = total_progress / max(valid_books, 1) if valid_books > 0 else 0
            
            # 系列头部
            expanded_key = f"series_{series_id}_expanded"
            is_expanded = getattr(self, expanded_key, False)
            
            series_header = ft.Container(
                content=ft.Column([
                    ft.Row([
                        ft.Icon(
                            ft.Icons.KEYBOARD_ARROW_DOWN if is_expanded else ft.Icons.KEYBOARD_ARROW_RIGHT,
                            size=18, color=theme.text_color,
                        ),
                        ft.Icon(ft.Icons.FOLDER_SPECIAL, size=18, color=ft.Colors.AMBER_400),
                        ft.Text(
                            series_name[:20] + "..." if len(series_name) > 20 else series_name,
                            size=13, weight=ft.FontWeight.W_600, color=theme.text_color,
                            expand=True, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS,
                        ),
                        ft.Text(f"{len(series_books)}卷", size=11, color=ft.Colors.with_opacity(0.5, theme.text_color)),
                        ft.PopupMenuButton(
                            icon=ft.Icons.MORE_VERT,
                            icon_size=16,
                            icon_color=ft.Colors.with_opacity(0.5, theme.text_color),
                            items=[
                                ft.PopupMenuItem(content=ft.Text("添加书籍"), on_click=lambda e, sid=series_id: self._add_books_to_series(sid)),
                                ft.PopupMenuItem(content=ft.Text("编辑系列"), on_click=lambda e, sid=series_id: self._edit_series(sid)),
                                ft.PopupMenuItem(content=ft.Text("删除系列"), on_click=lambda e, sid=series_id: self._delete_series(sid)),
                            ],
                        ),
                    ], spacing=4, alignment=ft.MainAxisAlignment.START),
                    ft.Row([
                        ft.Container(
                            content=ft.Container(
                                width=avg_progress * 1.2, height=3,
                                bgcolor=ft.Colors.GREEN_400 if avg_progress > 90 else ft.Colors.AMBER_400,
                                border_radius=2,
                            ),
                            width=120, height=3,
                            bgcolor=ft.Colors.with_opacity(0.2, theme.text_color),
                            border_radius=2,
                        ),
                        ft.Text(f"{avg_progress:.0f}%", size=10, color=ft.Colors.with_opacity(0.6, theme.text_color)),
                    ], spacing=8),
                ], spacing=4),
                padding=ft.Padding(8, 8, 4, 8),
                bgcolor=ft.Colors.with_opacity(0.08, theme.text_color),
                border_radius=8,
                on_click=lambda e, sid=series_id: self._toggle_series_expand(sid),
                ink=True,
            )
            self.bookshelf_list.controls.append(series_header)
            
            # 展开时显示系列中的书籍
            if is_expanded:
                for i, bp in enumerate(series_books):
                    book_info = None
                    for item in bookshelf:
                        if item.get("file_path") == bp:
                            book_info = item
                            break
                    
                    title = book_info.get("title", Path(bp).stem) if book_info else Path(bp).stem
                    page_idx = book_info.get("page_index", 0) if book_info else 0
                    total = book_info.get("total_pages", 1) if book_info else 1
                    exists = Path(bp).exists()
                    progress = (page_idx + 1) / max(total, 1) * 100
                    is_current = (i == current_idx)
                    
                    book_item = ft.Container(
                        content=ft.Row([
                            ft.Container(width=16),  # 缩进
                            ft.Text(f"{i+1}.", size=11, color=ft.Colors.with_opacity(0.5, theme.text_color), width=20),
                            ft.Icon(
                                ft.Icons.BOOKMARK if is_current else ft.Icons.BOOK,
                                size=14,
                                color=ft.Colors.AMBER_400 if is_current else (theme.text_color if exists else ft.Colors.RED_300),
                            ),
                            ft.Text(
                                title[:16] + "..." if len(title) > 16 else title,
                                size=12, color=theme.text_color if exists else ft.Colors.with_opacity(0.5, theme.text_color),
                                expand=True, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS,
                            ),
                            ft.Text(f"{progress:.0f}%", size=10, color=ft.Colors.with_opacity(0.5, theme.text_color)),
                            ft.IconButton(
                                icon=ft.Icons.REMOVE_CIRCLE_OUTLINE,
                                icon_size=14,
                                icon_color=ft.Colors.with_opacity(0.4, theme.text_color),
                                tooltip="从系列移除",
                                on_click=lambda e, sid=series_id, fp=bp: self._remove_book_from_series(sid, fp),
                            ),
                        ], spacing=2),
                        padding=ft.Padding(4, 4, 0, 4),
                        on_click=lambda e, fp=bp, pg=page_idx, sidx=i, sid=series_id: self._open_series_book(sid, sidx, fp, pg) if Path(fp).exists() else None,
                        ink=True,
                    )
                    self.bookshelf_list.controls.append(book_item)
        
        # 2. 显示不在系列中的独立书籍
        standalone_books = [item for item in bookshelf if item.get("file_path") not in books_in_series]
        
        if standalone_books and all_series:
            # 添加分隔符
            self.bookshelf_list.controls.append(
                ft.Container(
                    content=ft.Row([
                        ft.Container(height=1, bgcolor=ft.Colors.with_opacity(0.1, theme.text_color), expand=True),
                        ft.Text("独立书籍", size=10, color=ft.Colors.with_opacity(0.4, theme.text_color)),
                        ft.Container(height=1, bgcolor=ft.Colors.with_opacity(0.1, theme.text_color), expand=True),
                    ], spacing=8),
                    padding=ft.Padding(8, 12, 8, 8),
                )
            )
        
        for item in standalone_books:
            file_path = item.get("file_path", "")
            title = item.get("title", Path(file_path).stem if file_path else "未知")
            page_idx = item.get("page_index", 0)
            total = item.get("total_pages", 1)
            last_time = item.get("last_read_time", "")
            exists = Path(file_path).exists() if file_path else False
            progress = (page_idx + 1) / max(total, 1) * 100
            
            book_item = ft.Container(
                content=ft.Column([
                    ft.Row([
                        ft.Icon(
                            ft.Icons.BOOK if exists else ft.Icons.BROKEN_IMAGE,
                            size=18, color=theme.text_color if exists else ft.Colors.RED_300,
                        ),
                        ft.Text(
                            title[:22] + "..." if len(title) > 22 else title,
                            size=13, weight=ft.FontWeight.W_500,
                            color=theme.text_color if exists else ft.Colors.with_opacity(0.5, theme.text_color),
                            expand=True, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS,
                        ),
                        ft.PopupMenuButton(
                            icon=ft.Icons.MORE_VERT,
                            icon_size=16,
                            icon_color=ft.Colors.with_opacity(0.5, theme.text_color),
                            items=[
                                ft.PopupMenuItem(content=ft.Text("创建系列"), on_click=lambda e, fp=file_path: self._create_series_from_book(fp)),
                                ft.PopupMenuItem(content=ft.Text("添加到系列"), on_click=lambda e, fp=file_path: self._show_add_to_series_dialog(fp)),
                                ft.PopupMenuItem(content=ft.Text("从书架移除"), on_click=lambda e, fp=file_path: self._remove_from_bookshelf(fp)),
                            ],
                        ),
                    ], spacing=8, alignment=ft.MainAxisAlignment.START),
                    ft.Row([
                        ft.Container(
                            content=ft.Container(
                                width=progress * 1.2, height=3,
                                bgcolor=ft.Colors.GREEN_400 if progress > 90 else ft.Colors.BLUE_400,
                                border_radius=2,
                            ),
                            width=120, height=3,
                            bgcolor=ft.Colors.with_opacity(0.2, theme.text_color),
                            border_radius=2,
                        ),
                        ft.Text(f"{progress:.0f}%", size=10, color=ft.Colors.with_opacity(0.6, theme.text_color)),
                        ft.Container(expand=True),
                        ft.Text(last_time, size=10, color=ft.Colors.with_opacity(0.4, theme.text_color)),
                    ], spacing=8),
                ], spacing=4),
                padding=ft.Padding(12, 8, 4, 8),
                bgcolor=ft.Colors.with_opacity(0.05, theme.text_color),
                border_radius=8,
                on_click=lambda e, fp=file_path, pg=page_idx: self._open_from_bookshelf(fp, pg) if Path(fp).exists() else None,
                ink=True,
            )
            self.bookshelf_list.controls.append(book_item)
    
    def _open_from_bookshelf(self, file_path: str, page_index: int):
        """从书架打开书籍"""
        self._toggle_bookshelf()  # 关闭书架面板
        self._load_book(file_path, page_index)
    
    def _toggle_series_expand(self, series_id: str):
        """切换系列展开/折叠状态"""
        key = f"series_{series_id}_expanded"
        current = getattr(self, key, False)
        setattr(self, key, not current)
        self._update_bookshelf_list()
        self.page.update()
    
    def _open_series_book(self, series_id: str, book_index: int, file_path: str, page_index: int):
        """打开系列中的书籍"""
        self.current_series_id = series_id
        self.current_series_book_index = book_index
        self.config.update_series(series_id, current_book_index=book_index)
        self.config.save_config()
        self._toggle_bookshelf()
        self._load_book(file_path, page_index)
    
    def _create_series_from_book(self, file_path: str):
        """从书籍创建系列（智能检测同系列文件）"""
        similar_files = self.config.detect_similar_files(file_path)
        
        if similar_files:
            # 有相似文件，显示确认对话框
            self._show_create_series_dialog(similar_files)
        else:
            # 没有相似文件，直接创建单本系列
            self._show_create_series_dialog([file_path])
    
    def _show_create_series_dialog(self, book_paths: list):
        """显示创建系列对话框"""
        theme = self.current_theme
        
        # 推测系列名称
        if book_paths:
            first_name = Path(book_paths[0]).stem
            # 去除数字后缀
            import re
            suggested_name = re.sub(r'\s*[-_]?\s*\d+$', '', first_name)
            suggested_name = re.sub(r'\s*第\d+[卷册部]$', '', suggested_name)
        else:
            suggested_name = "新系列"
        
        name_field = ft.TextField(
            value=suggested_name,
            label="系列名称",
            border_color=theme.border_color,
            focused_border_color=ft.Colors.BLUE_400,
            text_style=ft.TextStyle(color=theme.text_color),
            label_style=ft.TextStyle(color=ft.Colors.with_opacity(0.6, theme.text_color)),
        )
        
        # 书籍列表（可勾选）
        book_checks = []
        for bp in book_paths:
            cb = ft.Checkbox(
                label=Path(bp).stem[:30],
                value=True,
                check_color=ft.Colors.BLUE_400,
            )
            book_checks.append((bp, cb))
        
        def on_create(e):
            name = name_field.value.strip()
            if not name:
                name = "未命名系列"
            
            selected_books = [bp for bp, cb in book_checks if cb.value]
            if selected_books:
                self.config.create_series(name, selected_books)
                self.config.save_config()
                self._update_bookshelf_list()
            
            dialog.open = False
            self.page.update()
        
        def on_cancel(e):
            dialog.open = False
            self.page.update()
        
        dialog = ft.AlertDialog(
            title=ft.Text("创建书籍系列", size=16, weight=ft.FontWeight.W_600),
            content=ft.Container(
                content=ft.Column([
                    name_field,
                    ft.Container(height=8),
                    ft.Text(f"包含 {len(book_paths)} 本书籍：", size=12, color=ft.Colors.with_opacity(0.7, theme.text_color)),
                    ft.Container(
                        content=ft.Column([cb for _, cb in book_checks], spacing=4),
                        height=200 if len(book_paths) > 5 else None,
                        padding=8,
                    ),
                ], spacing=8, tight=True),
                width=350,
            ),
            actions=[
                ft.TextButton("取消", on_click=on_cancel),
                ft.FilledButton("创建", on_click=on_create),
            ],
        )
        
        self.page.overlay.append(dialog)
        dialog.open = True
        self.page.update()
    
    def _edit_series(self, series_id: str):
        """编辑系列"""
        series = self.config.get_series(series_id)
        if not series:
            return
        
        theme = self.current_theme
        
        name_field = ft.TextField(
            value=series.get("name", ""),
            label="系列名称",
            border_color=theme.border_color,
            focused_border_color=ft.Colors.BLUE_400,
            text_style=ft.TextStyle(color=theme.text_color),
            label_style=ft.TextStyle(color=ft.Colors.with_opacity(0.6, theme.text_color)),
        )
        
        def on_save(e):
            name = name_field.value.strip()
            if name:
                self.config.update_series(series_id, name=name)
                self.config.save_config()
                self._update_bookshelf_list()
            dialog.open = False
            self.page.update()
        
        def on_cancel(e):
            dialog.open = False
            self.page.update()
        
        dialog = ft.AlertDialog(
            title=ft.Text("编辑系列", size=16, weight=ft.FontWeight.W_600),
            content=ft.Container(content=name_field, width=300),
            actions=[
                ft.TextButton("取消", on_click=on_cancel),
                ft.FilledButton("保存", on_click=on_save),
            ],
        )
        
        self.page.overlay.append(dialog)
        dialog.open = True
        self.page.update()
    
    def _delete_series(self, series_id: str):
        """删除系列"""
        def on_confirm(e):
            self.config.delete_series(series_id)
            self.config.save_config()
            self._update_bookshelf_list()
            dialog.open = False
            self.page.update()
        
        def on_cancel(e):
            dialog.open = False
            self.page.update()
        
        dialog = ft.AlertDialog(
            title=ft.Text("删除系列", size=16, weight=ft.FontWeight.W_600),
            content=ft.Text("删除系列后，书籍仍保留在书架中。确定删除？"),
            actions=[
                ft.TextButton("取消", on_click=on_cancel),
                ft.FilledButton("删除", on_click=on_confirm, style=ft.ButtonStyle(bgcolor=ft.Colors.RED_400)),
            ],
        )
        
        self.page.overlay.append(dialog)
        dialog.open = True
        self.page.update()
    
    def _add_books_to_series(self, series_id: str):
        """向系列中添加书籍（从书架选择）"""
        series = self.config.get_series(series_id)
        if not series:
            return
        
        theme = self.current_theme
        bookshelf = self.config.get_bookshelf()
        series_books = set(series.get("books", []))
        
        # 获取不在该系列中的书籍
        available_books = [item for item in bookshelf if item.get("file_path") not in series_books]
        
        if not available_books:
            # 没有可添加的书籍，提示打开新文件
            dialog = ft.AlertDialog(
                title=ft.Text("添加书籍", size=16, weight=ft.FontWeight.W_600),
                content=ft.Text("书架中没有其他可添加的书籍。\n请先打开新书籍，再添加到系列中。"),
                actions=[ft.TextButton("确定", on_click=lambda e: self._close_dialog(dialog))],
            )
            self.page.overlay.append(dialog)
            dialog.open = True
            self.page.update()
            return
        
        # 书籍选择列表
        book_checks = []
        for item in available_books:
            fp = item.get("file_path", "")
            title = item.get("title", Path(fp).stem)
            cb = ft.Checkbox(label=title[:35], value=False, check_color=ft.Colors.BLUE_400)
            book_checks.append((fp, cb))
        
        def on_add(e):
            selected = [fp for fp, cb in book_checks if cb.value]
            for fp in selected:
                self.config.add_book_to_series(series_id, fp)
            self.config.save_config()
            self._update_bookshelf_list()
            dialog.open = False
            self.page.update()
        
        dialog = ft.AlertDialog(
            title=ft.Text(f"添加书籍到「{series.get('name', '')}」", size=16, weight=ft.FontWeight.W_600),
            content=ft.Container(
                content=ft.Column([cb for _, cb in book_checks], spacing=4, scroll=ft.ScrollMode.AUTO),
                width=350, height=300 if len(book_checks) > 6 else None,
            ),
            actions=[
                ft.TextButton("取消", on_click=lambda e: self._close_dialog(dialog)),
                ft.FilledButton("添加", on_click=on_add),
            ],
        )
        self.page.overlay.append(dialog)
        dialog.open = True
        self.page.update()
    
    def _remove_book_from_series(self, series_id: str, file_path: str):
        """从系列中移除书籍"""
        self.config.remove_book_from_series(series_id, file_path)
        self.config.save_config()
        self._update_bookshelf_list()
        self.page.update()
    
    def _show_add_to_series_dialog(self, file_path: str):
        """显示添加到系列的对话框"""
        all_series = self.config.get_all_series()
        theme = self.current_theme
        
        if not all_series:
            # 没有系列，提示先创建
            dialog = ft.AlertDialog(
                title=ft.Text("添加到系列", size=16, weight=ft.FontWeight.W_600),
                content=ft.Text("还没有任何系列。\n请先创建一个系列。"),
                actions=[
                    ft.TextButton("取消", on_click=lambda e: self._close_dialog(dialog)),
                    ft.FilledButton("创建系列", on_click=lambda e: (self._close_dialog(dialog), self._create_series_from_book(file_path))),
                ],
            )
            self.page.overlay.append(dialog)
            dialog.open = True
            self.page.update()
            return
        
        # 系列选择
        selected_series = [None]
        
        def on_select(e, sid):
            selected_series[0] = sid
            for rb in radio_buttons:
                rb.value = (rb.data == sid)
            self.page.update()
        
        radio_buttons = []
        for s in all_series:
            sid = s.get("id")
            name = s.get("name", "未命名")
            book_count = len(s.get("books", []))
            rb = ft.Radio(
                label=f"{name} ({book_count}卷)",
                value=False,
                data=sid,
            )
            radio_buttons.append(rb)
        
        series_list = ft.Column([
            ft.Container(
                content=ft.Row([
                    ft.Radio(value=(i == 0), data=all_series[i].get("id")),
                    ft.Text(f"{all_series[i].get('name', '')} ({len(all_series[i].get('books', []))}卷)", size=13),
                ], spacing=8),
                on_click=lambda e, sid=all_series[i].get("id"): on_select(e, sid),
                ink=True,
                padding=8,
            )
            for i in range(len(all_series))
        ], spacing=4)
        
        # 默认选中第一个
        if all_series:
            selected_series[0] = all_series[0].get("id")
        
        def on_add(e):
            if selected_series[0]:
                self.config.add_book_to_series(selected_series[0], file_path)
                self.config.save_config()
                self._update_bookshelf_list()
            dialog.open = False
            self.page.update()
        
        dialog = ft.AlertDialog(
            title=ft.Text("添加到系列", size=16, weight=ft.FontWeight.W_600),
            content=ft.Container(content=series_list, width=300),
            actions=[
                ft.TextButton("取消", on_click=lambda e: self._close_dialog(dialog)),
                ft.FilledButton("添加", on_click=on_add),
            ],
        )
        self.page.overlay.append(dialog)
        dialog.open = True
        self.page.update()
    
    def _close_dialog(self, dialog):
        """关闭对话框"""
        dialog.open = False
        self.page.update()
    
    def _show_donate_dialog(self):
            """显示捐赠对话框 - 紧凑版"""
            theme = self.current_theme
            
            # 检查二维码图片是否存在
            qrcode_path = Path(__file__).parent / "assets" / "qrcode.png"
            
            # 修改：图片尺寸稍微改小一点 (200 -> 180)
            img_size = 180

            if qrcode_path.exists():
                qr_content = ft.Image(
                    src=str(qrcode_path),
                    width=img_size,
                    height=img_size,
                    fit="contain",
                )
            else:
                qr_content = ft.Container(
                    content=ft.Column([
                        ft.Icon(ft.Icons.QR_CODE_2, size=60, color=ft.Colors.with_opacity(0.3, theme.text_color)), # size 80->60
                        ft.Text("请在 assets/qrcode.png\n放置您的收款二维码", size=11, 
                                color=ft.Colors.with_opacity(0.5, theme.text_color), text_align=ft.TextAlign.CENTER),
                    ], horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=4),
                    width=img_size,
                    height=img_size,
                    alignment=ft.Alignment.CENTER,
                    bgcolor=ft.Colors.with_opacity(0.05, theme.text_color), #稍微加个背景方便看区域
                    border_radius=8,
                )
            
            dialog = ft.AlertDialog(
                title=ft.Row([
                    ft.Icon(ft.Icons.COFFEE, color=ft.Colors.AMBER_400, size=24),
                    ft.Text("Buy me a coffee ☕", size=16, weight=ft.FontWeight.W_600),
                ], spacing=8, alignment=ft.MainAxisAlignment.CENTER), # 标题居中
                content=ft.Container(
                    content=ft.Column([
                        ft.Text("如果这个阅读器对你有帮助，", size=13, color=theme.text_color),
                        ft.Text("可以请作者喝杯咖啡 ☕", size=13, color=theme.text_color),
                        ft.Container(height=8), # 减小间距 (12 -> 8)
                        qr_content,
                        ft.Container(height=4), # 减小间距 (8 -> 4)
                        ft.Text("感谢支持！", size=12, color=ft.Colors.with_opacity(0.6, theme.text_color)),
                    ], 
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER, 
                    spacing=2,     # 减小元素间距 (4 -> 2)
                    tight=True     # 关键：紧凑模式，只占用必要的高度
                    ),
                    width=260,     # 宽度稍微改窄 (280 -> 260)
                    padding=ft.Padding(0, 0, 0, 0), # 减少内部边距
                ),
                actions=[
                    ft.TextButton("关闭", on_click=lambda e: self._close_dialog(dialog)),
                ],
                actions_alignment=ft.MainAxisAlignment.CENTER,
                shape=ft.RoundedRectangleBorder(radius=10), # 稍微圆角一点
            )
            
            self.page.overlay.append(dialog)
            dialog.open = True
            self.page.update()
    
    def _remove_from_bookshelf(self, file_path: str):
        """从书架移除书籍"""
        self.config.remove_from_bookshelf(file_path)
        self.config.save_config()
        self._update_bookshelf_list()
        self.page.update()
    
    def _save_to_bookshelf(self):
        """保存当前书籍到书架"""
        if self.reader and self.reader.meta:
            self.config.update_bookshelf(
                file_path=self.reader.file_path,
                title=self.reader.meta.title,
                page_index=self.current_page,
                total_pages=self.total_pages,
            )
            self.config.save_config()
    
    def _toggle_auto_scroll(self):
        """切换自动滚动"""
        if not self.reader:
            return
        
        self.auto_scroll_active = not self.auto_scroll_active
        
        if self.auto_scroll_active:
            self._start_auto_scroll()
        else:
            self._stop_auto_scroll()
    
    def _start_auto_scroll(self):
        """启动自动滚动"""
        speed = self.config.config.reading.auto_scroll_speed
        
        async def scroll_loop():
            interval = 1/120  # 120fps
            while self.auto_scroll_active:
                try:
                    delta = speed * interval
                    await self.content_column.scroll_to(delta=delta, duration=0)
                except:
                    pass
                await asyncio.sleep(interval)
        
        self._scroll_task = self.page.run_task(scroll_loop)
    
    def _stop_auto_scroll(self):
        """停止自动滚动"""
        self.auto_scroll_active = False
        if self._scroll_task:
            try:
                self._scroll_task.cancel()
            except:
                pass
            self._scroll_task = None
    
    def _open_file(self):
        """打开文件"""
        async def pick():
            try:
                files = await self.file_picker.pick_files(
                    allowed_extensions=["txt", "epub"],
                    dialog_title="选择书籍",
                    file_type=ft.FilePickerFileType.CUSTOM,
                )
                if files and len(files) > 0:
                    self._load_book(files[0].path)
            except Exception as e:
                print(f"选择文件错误: {e}")
        
        self.page.run_task(pick)
    
    def _load_book(self, file_path: str, page_index: int = 0):
        """加载书籍"""
        if not file_path or not Path(file_path).exists():
            return
        
        # 关闭之前的读取器
        if self.reader:
            self.reader.close()
        
        # 创建新的读取器
        self.reader = StreamingBookReader(file_path)
        
        if not self.reader.open():
            self.reader = None
            return
        
        # 初始化页码
        self.total_pages = self.reader.get_total_pages()
        self.current_page = min(page_index, self.total_pages - 1) if page_index > 0 else 0
        
        # 更新标题
        self.title_text.value = self.reader.meta.title
        
        # 更新目录
        self._update_toc()
        
        # 读取当前页
        self._load_current_page()
        
        # 切换到阅读视图
        self.main_content.content = self.reading_view
        self.welcome_view.visible = False
        self.reading_view.visible = True
        self.nav_bar.visible = True
        
        # 保存进度和书架
        self.config.update_reading_progress(file_path, 0)
        self._save_to_bookshelf()
        
        self.page.update()
    
    def _load_current_page(self):
        """加载当前页内容（支持图片）"""
        if not self.reader:
            return
        
        text, page_idx, total, title = self.reader.read_page(self.current_page)
        self.total_pages = total
        
        # 解析内容，分离文本和图片
        self._render_content(text)
        
        # 更新导航
        self._update_nav(title)
        
        # 滚动到顶部
        async def scroll_top():
            try:
                await self.content_column.scroll_to(offset=0, duration=0)
            except:
                pass
        self.page.run_task(scroll_top)
    
    def _render_content(self, text: str):
        """渲染内容（支持文本和图片混合）"""
        import re
        
        theme = self.current_theme
        cfg = self.config.config.reading
        
        # 清空现有内容
        self.content_column.controls.clear()
        
        # 图片占位符格式: ⟦数字⟧（超短占位符，不会被分页切断）
        img_pattern = r'⟦(\d+)⟧'
        
        matches = list(re.finditer(img_pattern, text))
        
        if not matches:
            # 纯文本，使用单个Text控件（更高效）
            self.content_text = ft.Text(
                text,
                size=cfg.font_size,
                color=theme.text_color,
                font_family=cfg.font_family,
                selectable=False,
                style=ft.TextStyle(height=cfg.line_height),
            )
            self.content_column.controls.append(
                ft.Container(
                    content=self.content_text,
                    padding=ft.Padding(24, 16, 24, 16),
                )
            )
        else:
            # 包含图片，按顺序分段渲染
            last_end = 0
            
            for match in matches:
                # 图片前的文本
                before_text = text[last_end:match.start()].strip()
                if before_text:
                    self.content_column.controls.append(
                        ft.Container(
                            content=ft.Text(
                                before_text,
                                size=cfg.font_size,
                                color=theme.text_color,
                                font_family=cfg.font_family,
                                selectable=False,
                                style=ft.TextStyle(height=cfg.line_height),
                            ),
                            padding=ft.Padding(24, 8, 24, 8),
                        )
                    )
                
                # 从占位符获取图片信息
                img_id = int(match.group(1))
                img_info = self.reader.get_image_info(img_id) if self.reader else None
                
                if img_info:
                    img_path, img_alt = img_info
                    
                    # 检查图片是否存在
                    if os.path.exists(img_path):
                        # 使用绝对路径
                        abs_path = os.path.abspath(img_path)
                        self.content_column.controls.append(
                            ft.Container(
                                content=ft.Column([
                                    ft.Image(
                                        src=abs_path,
                                        fit="contain",
                                        width=min(400, int(self.page.window.width * 0.6) if self.page.window.width else 400),
                                    ),
                                    ft.Text(
                                        img_alt if img_alt != "图片" else "",
                                        size=11,
                                        color=ft.Colors.with_opacity(0.5, theme.text_color),
                                        italic=True,
                                    ),
                                ], horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=4),
                                padding=ft.Padding(24, 12, 24, 12),
                                alignment=ft.Alignment.CENTER,
                            )
                        )
                    else:
                        # 图片文件不存在
                        self.content_column.controls.append(
                            ft.Container(
                                content=ft.Text(
                                    f"[图片: {img_alt}]",
                                    size=12,
                                    color=ft.Colors.with_opacity(0.5, theme.text_color),
                                    italic=True,
                                ),
                                padding=ft.Padding(24, 8, 24, 8),
                                alignment=ft.Alignment.CENTER,
                            )
                        )
                else:
                    # 找不到图片信息（占位符无效）
                    self.content_column.controls.append(
                        ft.Container(
                            content=ft.Text(
                                f"[图片 #{img_id}]",
                                size=12,
                                color=ft.Colors.with_opacity(0.5, theme.text_color),
                                italic=True,
                            ),
                            padding=ft.Padding(24, 8, 24, 8),
                            alignment=ft.Alignment.CENTER,
                        )
                    )
                
                last_end = match.end()
            
            # 最后一个图片后的文本
            after_text = text[last_end:].strip()
            if after_text:
                self.content_column.controls.append(
                    ft.Container(
                        content=ft.Text(
                            after_text,
                            size=cfg.font_size,
                            color=theme.text_color,
                            font_family=cfg.font_family,
                            selectable=False,
                            style=ft.TextStyle(height=cfg.line_height),
                        ),
                        padding=ft.Padding(24, 8, 24, 8),
                    )
                )
    
    def _update_nav(self, title: str = ""):
        """更新导航状态"""
        self.progress_label.value = f"第 {self.current_page + 1} / {self.total_pages} 页"
        self.chapter_label.value = title
        self.prev_btn.disabled = self.current_page <= 0
        self.next_btn.disabled = self.current_page >= self.total_pages - 1
    
    def _prev_page(self):
        """上一页"""
        if self.reader and self.current_page > 0:
            self.current_page -= 1
            self._load_current_page()
            self._save_to_bookshelf()  # 保存进度
            self.page.update()
    
    def _next_page(self):
        """下一页"""
        if not self.reader:
            return
        
        if self.current_page < self.total_pages - 1:
            self.current_page += 1
            self._load_current_page()
            self._save_to_bookshelf()  # 保存进度
            self.page.update()
        else:
            # 已经是最后一页，检查是否有下一卷
            self._check_next_volume()
    
    def _check_next_volume(self):
        """检查并提示下一卷"""
        if not self.current_series_id:
            # 不在系列中，检查是否属于某个系列
            if self.reader:
                series = self.config.get_series_for_book(self.reader.file_path)
                if series:
                    self.current_series_id = series.get("id")
                    books = series.get("books", [])
                    try:
                        self.current_series_book_index = books.index(self.reader.file_path)
                    except ValueError:
                        return
                else:
                    return
            else:
                return
        
        series = self.config.get_series(self.current_series_id)
        if not series:
            return
        
        books = series.get("books", [])
        next_index = self.current_series_book_index + 1
        
        if next_index < len(books):
            next_book = books[next_index]
            if Path(next_book).exists():
                self._show_next_volume_dialog(next_book, next_index)
    
    def _show_next_volume_dialog(self, next_book_path: str, next_index: int):
        """显示继续阅读下一卷对话框"""
        theme = self.current_theme
        next_title = Path(next_book_path).stem
        
        def on_continue(e):
            self.current_series_book_index = next_index
            self.config.update_series(self.current_series_id, current_book_index=next_index)
            self.config.save_config()
            dialog.open = False
            self.page.update()
            self._load_book(next_book_path, 0)
        
        def on_stay(e):
            dialog.open = False
            self.page.update()
        
        dialog = ft.AlertDialog(
            title=ft.Row([
                ft.Icon(ft.Icons.CELEBRATION, color=ft.Colors.AMBER_400),
                ft.Text("🎉 本卷已读完！", size=16, weight=ft.FontWeight.W_600),
            ], spacing=8),
            content=ft.Column([
                ft.Text("恭喜完成本卷阅读！", size=14),
                ft.Container(height=8),
                ft.Text(f"下一卷：{next_title[:30]}...", size=13, color=ft.Colors.with_opacity(0.8, theme.text_color)),
            ], spacing=4, tight=True),
            actions=[
                ft.TextButton("留在这里", on_click=on_stay),
                ft.FilledButton(
                    content=ft.Row([
                        ft.Icon(ft.Icons.ARROW_FORWARD, size=16, color=ft.Colors.WHITE),
                        ft.Text("继续阅读下一卷", color=ft.Colors.WHITE),
                    ], spacing=4),
                    on_click=on_continue,
                ),
            ],
        )
        
        self.page.overlay.append(dialog)
        dialog.open = True
        self.page.update()
    
    def _update_toc(self):
        """更新目录（分页显示）"""
        if not self.reader or not self.reader.meta:
            return
        
        self.toc_list.controls.clear()
        theme = self.current_theme
        
        total_chapters = len(self.reader.meta.chapters)
        start_idx = self.toc_page * self.toc_page_size
        end_idx = min(start_idx + self.toc_page_size, total_chapters)
        
        chapters = self.reader.meta.chapters[start_idx:end_idx]
        
        cfg = self.config.config.reading
        
        for i, chapter in enumerate(chapters):
            actual_idx = start_idx + i
            # 显示章节标题和估计页数
            char_count = chapter.char_count
            page_hint = f" ({char_count // 1000}k字)" if char_count > 3000 else ""
            
            self.toc_list.controls.append(
                ft.TextButton(
                    content=ft.Row([
                        ft.Text(
                            f"{actual_idx + 1}.",
                            size=12,
                            color=ft.Colors.with_opacity(0.5, theme.text_color),
                            width=35,
                            font_family=cfg.font_family,
                        ),
                        ft.Text(
                            chapter.title + page_hint,
                            size=13,
                            color=theme.text_color,
                            max_lines=2,
                            overflow=ft.TextOverflow.ELLIPSIS,
                            expand=True,
                            font_family=cfg.font_family,
                        ),
                    ], spacing=4),
                    on_click=lambda e, idx=actual_idx: self._goto_chapter(idx),
                )
            )
        
        # 更新分页控件状态
        total_toc_pages = (total_chapters + self.toc_page_size - 1) // self.toc_page_size
        self.toc_page_label.value = f"章节 {start_idx + 1}-{end_idx} / {total_chapters}"
        self.toc_prev_btn.disabled = self.toc_page <= 0
        self.toc_next_btn.disabled = self.toc_page >= total_toc_pages - 1
    
    def _toc_prev_page(self):
        """目录上一页"""
        if self.toc_page > 0:
            self.toc_page -= 1
            self._update_toc()
            self.page.update()
    
    def _toc_next_page(self):
        """目录下一页"""
        if self.reader and self.reader.meta:
            total_chapters = len(self.reader.meta.chapters)
            total_toc_pages = (total_chapters + self.toc_page_size - 1) // self.toc_page_size
            if self.toc_page < total_toc_pages - 1:
                self.toc_page += 1
                self._update_toc()
                self.page.update()
    
    def _toc_locate_current(self):
        """定位到当前章节所在的目录页"""
        if not self.reader:
            return
        
        # 获取当前页对应的章节索引
        if self.current_page < len(self.reader._pages):
            current_chapter_idx = self.reader._pages[self.current_page].chapter_index
            # 计算该章节在哪一页目录
            self.toc_page = current_chapter_idx // self.toc_page_size
            self._update_toc()
            self.page.update()
    
    def _goto_chapter(self, chapter_index: int):
        """跳转章节"""
        if not self.reader:
            return
        
        # 获取章节对应的页码
        page_index = self.reader.get_page_for_chapter(chapter_index)
        self.current_page = page_index
        self._load_current_page()
        
        self._toggle_sidebar()
        self.page.update()
    
    def _on_font_size_change(self, e):
        """字体大小变化"""
        size = int(e.control.value)
        self.config.update_reading_settings(font_size=size)
        self.config.save_config()
        if self.content_text:
            self.content_text.size = size
            self.page.update()
    
    def _on_line_height_change(self, e):
        """行高变化"""
        height = round(e.control.value, 1)
        self.config.update_reading_settings(line_height=height)
        self.config.save_config()
        if self.content_text:
            self.content_text.style = ft.TextStyle(height=height)
            self.page.update()
    
    def _on_scroll_speed_change(self, e):
        """滚动速度变化"""
        speed = int(e.control.value)
        self.config.update_reading_settings(auto_scroll_speed=speed)
        self.config.save_config()
    
    def _on_theme_change(self, e):
        """主题变化"""
        theme_name = e.control.value
        self.config.update_reading_settings(theme=theme_name)
        self.config.save_config()
        self.current_theme = get_theme(theme_name)
        self._apply_theme()
        self.page.update()
    
    def _apply_theme(self):
        """应用主题到所有UI组件"""
        theme = self.current_theme
        
        # 页面背景
        self.page.bgcolor = theme.bg_color
        
        # 工具栏
        self.toolbar.bgcolor = theme.toolbar_bg
        self.toolbar.border = ft.Border(bottom=ft.BorderSide(1, theme.border_color))
        self.title_text.color = theme.text_color
        
        # 更新工具栏按钮颜色（通过遍历）
        for row in self.toolbar.content.controls:
            if isinstance(row, ft.Row):
                for btn in row.controls:
                    if isinstance(btn, ft.IconButton) and btn != self.pin_button:
                        btn.icon_color = theme.toolbar_icon
        
        # 置顶按钮特殊处理（保持状态颜色）
        if not self.is_pinned:
            self.pin_button.icon_color = theme.toolbar_icon
        
        # 侧边栏（目录）
        self.sidebar.bgcolor = theme.sidebar_bg
        
        # 书架面板
        self.bookshelf_panel.bgcolor = theme.sidebar_bg
        
        # 设置面板
        self.settings_panel.bgcolor = theme.sidebar_bg
        
        # 阅读区域
        self.reading_view.bgcolor = theme.bg_color
        self.content_text.color = theme.text_color
        
        # 欢迎页
        self.welcome_view.bgcolor = theme.bg_color
        
        # 导航栏
        self.nav_bar.bgcolor = theme.toolbar_bg
        self.nav_bar.border = ft.Border(top=ft.BorderSide(1, theme.border_color))
        self.progress_label.color = ft.Colors.with_opacity(0.7, theme.text_color)
        self.chapter_label.color = ft.Colors.with_opacity(0.5, theme.text_color)
        self.prev_btn.icon_color = theme.text_color
        self.next_btn.icon_color = theme.text_color
        
        # 目录分页按钮
        self.toc_page_label.color = ft.Colors.with_opacity(0.6, theme.text_color)
        
        # 设置面板内的标签
        if hasattr(self, 'opacity_label'):
            self.opacity_label.color = theme.text_color
        
        # 刷新目录列表（重新生成以应用新颜色）
        if self.reader:
            self._update_toc()
        
        # 刷新书架列表
        if self.bookshelf_visible:
            self._update_bookshelf_list()
        
        # 重新加载当前页面内容以应用新颜色
        if self.reader:
            self._load_current_page()
    
    def _save_state(self):
        """保存状态"""
        try:
            self.config.update_window_state(
                width=int(self.page.window.width or 600),
                height=int(self.page.window.height or 800),
                left=int(self.page.window.left or 100),
                top=int(self.page.window.top or 100),
                always_on_top=False,
                opacity=1.0,
            )
            self.config.save_config()
        except:
            pass


def main(page: ft.Page):
    """入口"""
    FletReader(page)


if __name__ == "__main__":
    ft.app(main)
