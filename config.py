"""
配置管理模块 - 处理窗口状态、阅读进度和用户设置的持久化
"""
import json
import os
from pathlib import Path
from dataclasses import dataclass, asdict, field
from typing import Optional, Dict, Any


@dataclass
class WindowConfig:
    """窗口配置"""
    width: int = 600
    height: int = 800
    left: int = 100
    top: int = 100
    always_on_top: bool = False
    opacity: float = 1.0
    frameless_mode: bool = True  # 无边框模式开关


@dataclass
class ReadingConfig:
    """阅读设置"""
    font_size: int = 18
    line_height: float = 1.8
    font_family: str = "Microsoft YaHei"
    theme: str = "day"  # day, night, eye
    auto_scroll_speed: int = 200  # 像素/秒 (范围: 50-1000)


@dataclass
class BookProgress:
    """书籍阅读进度"""
    file_path: str = ""
    scroll_offset: float = 0.0
    chapter_index: int = 0
    last_read_time: str = ""


@dataclass
class BookshelfItem:
    """书架项目"""
    file_path: str = ""
    title: str = ""  # 书名
    page_index: int = 0  # 当前页码
    total_pages: int = 0  # 总页数
    last_read_time: str = ""  # 最后阅读时间
    series_id: str = ""  # 所属系列ID（空表示单独书籍）


@dataclass
class BookSeries:
    """书籍系列"""
    id: str = ""  # 系列唯一ID
    name: str = ""  # 系列名称
    books: list = field(default_factory=list)  # 书籍文件路径列表（有序）
    current_book_index: int = 0  # 当前阅读到第几本
    created_time: str = ""  # 创建时间
    

@dataclass 
class AppConfig:
    """应用总配置"""
    window: WindowConfig = field(default_factory=WindowConfig)
    reading: ReadingConfig = field(default_factory=ReadingConfig)
    last_book: BookProgress = field(default_factory=BookProgress)
    recent_books: list = field(default_factory=list)  # 最近打开的书籍列表（旧格式，保持兼容）
    bookshelf: list = field(default_factory=list)  # 书架（新格式，存储完整信息）
    series: list = field(default_factory=list)  # 书籍系列列表


class ConfigManager:
    """配置管理器"""
    
    def __init__(self, config_dir: Optional[str] = None):
        if config_dir is None:
            # 默认存储在用户目录下
            config_dir = Path.home() / ".fletreader"
        self.config_dir = Path(config_dir)
        self.config_file = self.config_dir / "config.json"
        self.config = self._load_config()
    
    def _load_config(self) -> AppConfig:
        """加载配置文件"""
        if not self.config_file.exists():
            return AppConfig()
        
        try:
            with open(self.config_file, "r", encoding="utf-8") as f:
                data = json.load(f)
            
            # 手动构建配置对象
            window = WindowConfig(**data.get("window", {}))
            reading = ReadingConfig(**data.get("reading", {}))
            last_book = BookProgress(**data.get("last_book", {}))
            recent_books = data.get("recent_books", [])
            bookshelf = data.get("bookshelf", [])
            
            series = data.get("series", [])
            
            return AppConfig(
                window=window,
                reading=reading,
                last_book=last_book,
                recent_books=recent_books,
                bookshelf=bookshelf,
                series=series
            )
        except Exception as e:
            print(f"加载配置失败: {e}")
            return AppConfig()
    
    def save_config(self):
        """保存配置到文件"""
        self.config_dir.mkdir(parents=True, exist_ok=True)
        
        data = {
            "window": asdict(self.config.window),
            "reading": asdict(self.config.reading),
            "last_book": asdict(self.config.last_book),
            "recent_books": self.config.recent_books,
            "bookshelf": self.config.bookshelf,
            "series": self.config.series
        }
        
        try:
            with open(self.config_file, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"保存配置失败: {e}")
    
    def update_window_state(self, width: int, height: int, left: int, top: int,
                           always_on_top: bool, opacity: float):
        """更新窗口状态"""
        self.config.window.width = width
        self.config.window.height = height
        self.config.window.left = left
        self.config.window.top = top
        self.config.window.always_on_top = always_on_top
        self.config.window.opacity = opacity
    
    def update_reading_progress(self, file_path: str, scroll_offset: float, 
                                chapter_index: int = 0):
        """更新阅读进度"""
        from datetime import datetime
        self.config.last_book.file_path = file_path
        self.config.last_book.scroll_offset = scroll_offset
        self.config.last_book.chapter_index = chapter_index
        self.config.last_book.last_read_time = datetime.now().isoformat()
        
        # 更新最近阅读列表
        if file_path and file_path not in self.config.recent_books:
            self.config.recent_books.insert(0, file_path)
            self.config.recent_books = self.config.recent_books[:10]  # 只保留10本
    
    def update_reading_settings(self, font_size: int = None, line_height: float = None,
                                font_family: str = None, theme: str = None,
                                auto_scroll_speed: int = None):
        """更新阅读设置"""
        if font_size is not None:
            self.config.reading.font_size = font_size
        if line_height is not None:
            self.config.reading.line_height = line_height
        if font_family is not None:
            self.config.reading.font_family = font_family
        if theme is not None:
            self.config.reading.theme = theme
        if auto_scroll_speed is not None:
            self.config.reading.auto_scroll_speed = auto_scroll_speed
    
    def update_bookshelf(self, file_path: str, title: str, page_index: int, total_pages: int):
        """更新书架（添加或更新书籍）"""
        from datetime import datetime
        
        # 查找是否已存在
        for i, item in enumerate(self.config.bookshelf):
            if item.get("file_path") == file_path:
                # 更新现有记录
                self.config.bookshelf[i] = {
                    "file_path": file_path,
                    "title": title,
                    "page_index": page_index,
                    "total_pages": total_pages,
                    "last_read_time": datetime.now().strftime("%Y-%m-%d %H:%M")
                }
                # 移到最前面
                item = self.config.bookshelf.pop(i)
                self.config.bookshelf.insert(0, item)
                return
        
        # 添加新记录
        self.config.bookshelf.insert(0, {
            "file_path": file_path,
            "title": title,
            "page_index": page_index,
            "total_pages": total_pages,
            "last_read_time": datetime.now().strftime("%Y-%m-%d %H:%M")
        })
        
        # 只保留最近50本
        self.config.bookshelf = self.config.bookshelf[:50]
    
    def remove_from_bookshelf(self, file_path: str):
        """从书架移除书籍"""
        self.config.bookshelf = [
            item for item in self.config.bookshelf 
            if item.get("file_path") != file_path
        ]
    
    def get_bookshelf(self) -> list:
        """获取书架列表"""
        return self.config.bookshelf
    
    # ===== 系列管理 =====
    
    def create_series(self, name: str, book_paths: list) -> str:
        """创建书籍系列，返回系列ID"""
        from datetime import datetime
        import uuid
        
        series_id = str(uuid.uuid4())[:8]
        
        self.config.series.append({
            "id": series_id,
            "name": name,
            "books": book_paths,
            "current_book_index": 0,
            "created_time": datetime.now().strftime("%Y-%m-%d %H:%M")
        })
        
        # 更新书架中书籍的 series_id
        for item in self.config.bookshelf:
            if item.get("file_path") in book_paths:
                item["series_id"] = series_id
        
        return series_id
    
    def get_series(self, series_id: str) -> Optional[dict]:
        """获取系列信息"""
        for s in self.config.series:
            if s.get("id") == series_id:
                return s
        return None
    
    def get_all_series(self) -> list:
        """获取所有系列"""
        return self.config.series
    
    def update_series(self, series_id: str, name: str = None, books: list = None, 
                      current_book_index: int = None):
        """更新系列信息"""
        for s in self.config.series:
            if s.get("id") == series_id:
                if name is not None:
                    s["name"] = name
                if books is not None:
                    s["books"] = books
                    # 更新书架中书籍的 series_id
                    for item in self.config.bookshelf:
                        fp = item.get("file_path")
                        if fp in books:
                            item["series_id"] = series_id
                        elif item.get("series_id") == series_id and fp not in books:
                            item["series_id"] = ""
                if current_book_index is not None:
                    s["current_book_index"] = current_book_index
                return True
        return False
    
    def delete_series(self, series_id: str):
        """删除系列"""
        # 清除书架中书籍的 series_id
        for item in self.config.bookshelf:
            if item.get("series_id") == series_id:
                item["series_id"] = ""
        
        # 删除系列
        self.config.series = [s for s in self.config.series if s.get("id") != series_id]
    
    def add_book_to_series(self, series_id: str, file_path: str):
        """将书籍添加到系列"""
        for s in self.config.series:
            if s.get("id") == series_id:
                if file_path not in s["books"]:
                    s["books"].append(file_path)
                    # 更新书架
                    for item in self.config.bookshelf:
                        if item.get("file_path") == file_path:
                            item["series_id"] = series_id
                return True
        return False
    
    def remove_book_from_series(self, series_id: str, file_path: str):
        """从系列中移除书籍"""
        for s in self.config.series:
            if s.get("id") == series_id:
                if file_path in s["books"]:
                    s["books"].remove(file_path)
                    # 更新书架
                    for item in self.config.bookshelf:
                        if item.get("file_path") == file_path:
                            item["series_id"] = ""
                return True
        return False
    
    def get_series_for_book(self, file_path: str) -> Optional[dict]:
        """获取书籍所属的系列"""
        for s in self.config.series:
            if file_path in s.get("books", []):
                return s
        return None
    
    def detect_similar_files(self, file_path: str) -> list:
        """检测同目录下相似文件名的文件（用于智能识别系列）"""
        import re
        
        path = Path(file_path)
        if not path.exists():
            return []
        
        directory = path.parent
        filename = path.stem
        ext = path.suffix.lower()
        
        # 尝试提取基础名称（去除数字、卷号等）
        # 匹配模式：XXX - 01, XXX_01, XXX 第1卷, XXX(1) 等
        patterns = [
            r'^(.+?)\s*[-_]\s*\d+',  # XXX - 01, XXX_01
            r'^(.+?)\s*第\d+[卷册部]',  # XXX 第1卷
            r'^(.+?)\s*[（(]\d+[)）]',  # XXX(1)
            r'^(.+?)\s*\d+$',  # XXX01
        ]
        
        base_name = None
        for pattern in patterns:
            match = re.match(pattern, filename)
            if match:
                base_name = match.group(1).strip()
                break
        
        if not base_name:
            return []
        
        # 查找同目录下相似文件
        similar_files = []
        for f in directory.iterdir():
            if f.suffix.lower() == ext and f != path:
                if f.stem.startswith(base_name):
                    similar_files.append(str(f))
        
        # 包含当前文件并排序
        all_files = [file_path] + similar_files
        all_files.sort()
        
        return all_files if len(all_files) > 1 else []