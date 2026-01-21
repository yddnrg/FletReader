"""
书籍解析模块 - 章节+子分页混合模式
- 以章节为基本单位
- 长章节自动拆分成子页
- 在段落边界拆分，避免吞字
- 懒加载：只在需要时读取章节内容
"""
import re
import os
from pathlib import Path
from dataclasses import dataclass, field
from typing import List, Optional, Dict
import chardet


# 配置常量
MAX_PAGE_CHARS = 6000      # 每页最大字符数（约3000字）
MIN_PAGE_CHARS = 2000      # 每页最小字符数
CHAPTER_SPLIT_THRESHOLD = 8000  # 超过此字符数的章节会被拆分


def normalize_text(text: str) -> str:
    """标准化文本，清理特殊字符"""
    if not text:
        return text
    
    # 全角转半角映射表
    fullwidth_to_halfwidth = {
        '０': '0', '１': '1', '２': '2', '３': '3', '４': '4',
        '５': '5', '６': '6', '７': '7', '８': '8', '９': '9',
        'Ａ': 'A', 'Ｂ': 'B', 'Ｃ': 'C', 'Ｄ': 'D', 'Ｅ': 'E',
        'Ｆ': 'F', 'Ｇ': 'G', 'Ｈ': 'H', 'Ｉ': 'I', 'Ｊ': 'J',
        'Ｋ': 'K', 'Ｌ': 'L', 'Ｍ': 'M', 'Ｎ': 'N', 'Ｏ': 'O',
        'Ｐ': 'P', 'Ｑ': 'Q', 'Ｒ': 'R', 'Ｓ': 'S', 'Ｔ': 'T',
        'Ｕ': 'U', 'Ｖ': 'V', 'Ｗ': 'W', 'Ｘ': 'X', 'Ｙ': 'Y', 'Ｚ': 'Z',
        'ａ': 'a', 'ｂ': 'b', 'ｃ': 'c', 'ｄ': 'd', 'ｅ': 'e',
        'ｆ': 'f', 'ｇ': 'g', 'ｈ': 'h', 'ｉ': 'i', 'ｊ': 'j',
        'ｋ': 'k', 'ｌ': 'l', 'ｍ': 'm', 'ｎ': 'n', 'ｏ': 'o',
        'ｐ': 'p', 'ｑ': 'q', 'ｒ': 'r', 'ｓ': 's', 'ｔ': 't',
        'ｕ': 'u', 'ｖ': 'v', 'ｗ': 'w', 'ｘ': 'x', 'ｙ': 'y', 'ｚ': 'z',
        '　': ' ',  # 全角空格
        '：': ':', '；': ';', '，': ',', '。': '。',
        '！': '!', '？': '?', '（': '(', '）': ')',
    }
    
    result = []
    for char in text:
        result.append(fullwidth_to_halfwidth.get(char, char))
    
    # 合并多个空格
    text = ''.join(result)
    text = re.sub(r'  +', ' ', text)
    
    return text.strip()


@dataclass
class Chapter:
    """章节信息"""
    title: str
    byte_start: int
    byte_end: int = -1
    char_count: int = 0  # 章节字符数（用于判断是否需要拆分）


@dataclass
class Page:
    """页面信息 - 表示一个可显示的单位"""
    chapter_index: int      # 所属章节索引
    sub_page: int = 0       # 子页索引（0表示章节只有一页）
    total_sub_pages: int = 1  # 该章节总子页数
    char_start: int = 0     # 在章节内容中的字符起始位置
    char_end: int = -1      # 在章节内容中的字符结束位置
    
    @property
    def display_title(self) -> str:
        """显示用的标题"""
        return f"({self.sub_page + 1}/{self.total_sub_pages})" if self.total_sub_pages > 1 else ""


@dataclass
class BookMeta:
    """书籍元信息"""
    title: str
    file_path: str
    file_type: str
    encoding: str
    total_bytes: int
    chapters: List[Chapter]


class StreamingBookReader:
    """
    流式书籍读取器 - 章节+子分页混合模式
    
    核心设计：
    1. 章节为基本单位，目录跳转准确
    2. 长章节自动拆分成子页
    3. 懒加载：只读取当前需要的内容
    4. 缓存：章节内容和分页信息缓存
    """
    
    # 章节识别正则
    CHAPTER_PATTERNS = [
        r'^第[0-9零一二三四五六七八九十百千万]+[章节回卷集部篇].*$',
        r'^[0-9]+[、.．]\s*.{2,30}$',
        r'^Chapter\s+\d+.*$',
        r'^CHAPTER\s+\d+.*$',
        r'^(序章|序言|引子|楔子|前言|后记|番外|尾声|终章).*$',
    ]
    
    def __init__(self, file_path: str):
        self.file_path = file_path
        self.meta: Optional[BookMeta] = None
        
        # 缓存
        self._chapter_content_cache: Dict[int, str] = {}  # 章节内容缓存
        self._chapter_pages_cache: Dict[int, List[Page]] = {}  # 章节分页缓存
        self._pages: List[Page] = []  # 全书页面列表
        
        # 图片映射：使用超短占位符避免分页切断
        # 格式：{id: (本地路径, alt文字)}
        self._image_map: Dict[int, tuple] = {}
        self._next_image_id = 1
        
        self._compiled_patterns = [
            re.compile(p, re.IGNORECASE | re.MULTILINE) 
            for p in self.CHAPTER_PATTERNS
        ]
    
    def open(self) -> bool:
        """打开文件并解析元信息"""
        path = Path(self.file_path)
        if not path.exists():
            return False
        
        ext = path.suffix.lower()
        if ext == ".txt":
            return self._open_txt()
        elif ext == ".epub":
            return self._open_epub()
        return False
    
    def _detect_encoding(self) -> str:
        """检测文件编码"""
        with open(self.file_path, "rb") as f:
            raw_data = f.read(50 * 1024)
        
        result = chardet.detect(raw_data)
        encoding = result.get("encoding", "utf-8")
        
        encoding_map = {"gb2312": "gbk", "gb18030": "gbk", "ascii": "utf-8"}
        return encoding_map.get(encoding.lower() if encoding else "", encoding or "utf-8")
    
    def _open_txt(self) -> bool:
        """打开TXT文件"""
        try:
            encoding = self._detect_encoding()
            file_size = os.path.getsize(self.file_path)
            
            # 扫描章节
            chapters = self._scan_chapters(encoding, file_size)
            
            self.meta = BookMeta(
                title=Path(self.file_path).stem,
                file_path=self.file_path,
                file_type="txt",
                encoding=encoding,
                total_bytes=file_size,
                chapters=chapters,
            )
            
            # 构建页面列表
            self._build_pages()
            
            return True
        except Exception as e:
            print(f"打开TXT失败: {e}")
            return False
    
    def _scan_chapters(self, encoding: str, file_size: int) -> List[Chapter]:
        """扫描章节位置"""
        chapters = []
        
        try:
            with open(self.file_path, "rb") as f:
                byte_pos = 0
                line_num = 0
                
                for line_bytes in f:
                    line_num += 1
                    try:
                        line = line_bytes.decode(encoding, errors="ignore").strip()
                    except:
                        byte_pos += len(line_bytes)
                        continue
                    
                    # 检查是否是章节标题
                    if line and 2 < len(line) < 60:
                        for pattern in self._compiled_patterns:
                            if pattern.match(line):
                                chapters.append(Chapter(
                                    title=normalize_text(line[:50]),
                                    byte_start=byte_pos,
                                ))
                                break
                    
                    byte_pos += len(line_bytes)
                    
        except Exception as e:
            print(f"扫描章节失败: {e}")
        
        # 如果没有找到章节，创建一个虚拟章节
        if not chapters:
            chapters.append(Chapter(
                title="正文",
                byte_start=0,
            ))
        
        # 设置章节结束位置和字符数估计
        for i in range(len(chapters) - 1):
            chapters[i].byte_end = chapters[i + 1].byte_start
            chapters[i].char_count = (chapters[i].byte_end - chapters[i].byte_start) // 2  # 估计
        
        if chapters:
            chapters[-1].byte_end = file_size
            chapters[-1].char_count = (file_size - chapters[-1].byte_start) // 2
        
        return chapters  # 不限制章节数，由UI分页显示
    
    def _open_epub(self) -> bool:
        """打开EPUB文件 - 使用spine顺序+HTML标题提取，更好的兼容性"""
        try:
            from ebooklib import epub
            from bs4 import BeautifulSoup
            import tempfile
            
            book = epub.read_epub(self.file_path)
            
            # 创建临时目录存储图片（使用绝对路径）
            self._epub_temp_dir = tempfile.mkdtemp(prefix="fletreader_epub_")
            self._epub_images = {}
            
            # 1. 提取所有图片资源
            for item in book.get_items():
                media_type = getattr(item, 'media_type', '')
                if 'image' in str(media_type).lower():
                    img_name = item.get_name()
                    img_data = item.get_content()
                    
                    # 使用绝对路径保存图片
                    img_filename = os.path.basename(img_name)
                    img_path = os.path.join(self._epub_temp_dir, img_filename)
                    img_path = os.path.abspath(img_path)  # 确保是绝对路径
                    
                    with open(img_path, 'wb') as f:
                        f.write(img_data)
                    
                    # 多种 key 方式
                    self._epub_images[img_name] = img_path
                    self._epub_images[img_filename] = img_path
                    # 处理各种可能的路径格式
                    clean_name = img_name.replace('\\', '/').split('/')[-1]
                    self._epub_images[clean_name] = img_path
            
            print(f"[EPUB] 提取图片: {len(self._epub_images)//3} 个到 {self._epub_temp_dir}")
            
            # 2. 按 spine 顺序提取内容和章节
            chapters = []
            content_parts = []
            current_byte = 0
            
            # 获取 spine 中的文档顺序
            spine_items = []
            for item_id, linear in book.spine:
                item = book.get_item_with_id(item_id)
                if item:
                    spine_items.append(item)
            
            # 如果 spine 为空，使用所有 XHTML
            if not spine_items:
                spine_items = list(book.get_items_of_type(9))
            
            print(f"[EPUB] Spine 文档: {len(spine_items)} 个")
            
            for item in spine_items:
                soup = BeautifulSoup(item.get_content(), 'html.parser')
                
                # 提取章节标题（从 h1, h2, title 等标签）
                title = self._extract_title_from_html(soup, item.get_name())
                
                # 处理 <img> 标签
                for img in soup.find_all('img'):
                    src = img.get('src', '')
                    if src:
                        local_path = self._find_image_path(src)
                        if local_path:
                            img['data-local-path'] = local_path
                
                # 处理 SVG 中的 <image> 标签
                for img in soup.find_all('image'):
                    # SVG image 使用 xlink:href 或 href
                    src = img.get('{http://www.w3.org/1999/xlink}href', '')
                    if not src:
                        src = img.get('xlink:href', '')
                    if not src:
                        src = img.get('href', '')
                    if src:
                        local_path = self._find_image_path(src)
                        if local_path:
                            img['data-local-path'] = local_path
                
                # 提取文本
                text = self._html_to_text_with_images(soup)
                
                if text.strip():
                    ch = Chapter(
                        title=title,
                        byte_start=current_byte,
                        char_count=len(text),
                    )
                    ch._content = text  # 直接存储内容，避免再次查找
                    chapters.append(ch)
                    content_parts.append(text)
                    
                    current_byte += len(text.encode('utf-8')) + 2
                    ch.byte_end = current_byte
            
            # 3. 保存为临时文件
            temp_file = tempfile.NamedTemporaryFile(mode='w', suffix='.txt', delete=False, encoding='utf-8')
            full_content = '\n\n'.join(content_parts)
            temp_file.write(full_content)
            temp_file.close()
            
            # 获取书名
            title_meta = book.get_metadata('DC', 'title')
            book_title = title_meta[0][0].strip() if title_meta else Path(self.file_path).stem
            
            self.meta = BookMeta(
                title=book_title,
                file_path=temp_file.name,
                file_type="epub",
                encoding="utf-8",
                total_bytes=len(full_content.encode('utf-8')),
                chapters=chapters,
            )
            
            print(f"[EPUB] 加载完成: {book_title}, {len(chapters)} 章节")
            
            self._build_pages()
            return True
            
        except Exception as e:
            print(f"打开EPUB失败: {e}")
            import traceback
            traceback.print_exc()
            return False
    
    def _extract_title_from_html(self, soup, filename: str) -> str:
        """从HTML中提取章节标题"""
        # 优先查找 h1, h2, h3 标签
        for tag in ['h1', 'h2', 'h3', 'title']:
            elem = soup.find(tag)
            if elem and elem.get_text(strip=True):
                return normalize_text(elem.get_text(strip=True)[:60])
        
        # 查找 class 包含 title/chapter 的元素
        for elem in soup.find_all(class_=lambda x: x and ('title' in x.lower() or 'chapter' in x.lower())):
            text = elem.get_text(strip=True)
            if text and len(text) < 100:
                return normalize_text(text[:60])
        
        # 取第一段非空文本
        for p in soup.find_all(['p', 'div']):
            text = p.get_text(strip=True)
            if text and len(text) > 2:
                return normalize_text(text[:60])
        
        # 使用文件名
        return normalize_text(os.path.splitext(os.path.basename(filename))[0])
    
    def _find_image_path(self, src: str) -> Optional[str]:
        """查找图片的本地路径"""
        if not src:
            return None
        
        # 清理路径
        clean_src = src.replace('\\', '/').replace('../', '').replace('./', '')
        basename = os.path.basename(clean_src)
        
        # 尝试多种匹配
        for key in [src, clean_src, basename]:
            if key in self._epub_images:
                return self._epub_images[key]
        
        return None
    
    def _register_image(self, local_path: str, alt: str) -> str:
        """注册图片并返回短占位符"""
        img_id = self._next_image_id
        self._next_image_id += 1
        self._image_map[img_id] = (local_path, alt)
        # 使用特殊Unicode字符包裹的超短占位符：⟦1⟧ 只有3-5字符，不会被分页切断
        return f'\n⟦{img_id}⟧\n'
    
    def get_image_info(self, img_id: int) -> Optional[tuple]:
        """根据占位符ID获取图片信息 (路径, alt文字)"""
        return self._image_map.get(img_id)
    
    def _html_to_text_with_images(self, soup) -> str:
        """将HTML转为文本，使用短占位符标记图片（支持img和SVG image标签）"""
        result = []
        processed_images = set()  # 避免重复
        
        for element in soup.descendants:
            # 处理 <img> 标签
            if element.name == 'img':
                local_path = element.get('data-local-path', '')
                if not local_path:
                    local_path = element.get('src', '')
                alt = element.get('alt', '图片')
                if local_path and local_path not in processed_images:
                    processed_images.add(local_path)
                    result.append(self._register_image(local_path, alt))
            
            # 处理 SVG 中的 <image> 标签
            elif element.name == 'image':
                # SVG image 标签使用 xlink:href 或 href
                local_path = element.get('data-local-path', '')
                if not local_path:
                    local_path = element.get('{http://www.w3.org/1999/xlink}href', '')
                if not local_path:
                    local_path = element.get('xlink:href', '')
                if not local_path:
                    local_path = element.get('href', '')
                
                if local_path and local_path not in processed_images:
                    processed_images.add(local_path)
                    result.append(self._register_image(local_path, '图片'))
            
            elif element.name in ['p', 'div', 'br', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6']:
                result.append('\n')
            elif element.string and element.parent.name not in ['script', 'style', 'svg']:
                text = str(element.string).strip()
                if text:
                    result.append(text + ' ')
        
        # 清理多余空白
        text = ''.join(result)
        import re
        text = re.sub(r'\n{3,}', '\n\n', text)
        return text.strip()
    
    def _parse_toc(self, toc, content_map: dict) -> List[Chapter]:
        """解析TOC结构"""
        chapters = []
        seen_hrefs = set()  # 避免重复
        
        def process_toc_item(item, depth=0):
            if isinstance(item, tuple):
                # (section, children) 格式
                section, children = item
                if hasattr(section, 'title') and section.title:
                    href = getattr(section, 'href', '')
                    base_href = href.split('#')[0] if href else ''
                    
                    if base_href and base_href not in seen_hrefs:
                        seen_hrefs.add(base_href)
                        ch = Chapter(
                            title=section.title.strip(),
                            byte_start=0,
                            char_count=0,
                        )
                        ch._href = href
                        chapters.append(ch)
                
                for child in children:
                    process_toc_item(child, depth + 1)
            elif hasattr(item, 'title') and item.title:
                # 单个Link对象
                href = getattr(item, 'href', '')
                base_href = href.split('#')[0] if href else ''
                
                if base_href and base_href not in seen_hrefs:
                    seen_hrefs.add(base_href)
                    ch = Chapter(
                        title=item.title.strip(),
                        byte_start=0,
                        char_count=0,
                    )
                    ch._href = href
                    chapters.append(ch)
        
        for item in toc:
            process_toc_item(item)
        
        return chapters
    
    def _get_chapter_content_from_map(self, chapter: Chapter, content_map: dict) -> str:
        """从content_map获取章节内容"""
        href = getattr(chapter, '_href', '')
        if not href:
            return ""
        
        # 去掉锚点
        base_href = href.split('#')[0]
        
        # 直接匹配
        if base_href in content_map:
            return content_map[base_href]
        
        # 尝试多种匹配方式
        for key, content in content_map.items():
            # 完全匹配
            if key == base_href:
                return content
            # 后缀匹配
            if key.endswith(base_href) or base_href.endswith(key):
                return content
            # 文件名匹配
            if os.path.basename(key) == os.path.basename(base_href):
                return content
        
        return ""
    
    def get_image_path(self, img_marker: str) -> Optional[str]:
        """从图片标记获取图片路径"""
        # 格式: [IMG:path:alt]
        if img_marker.startswith('[IMG:') and img_marker.endswith(']'):
            parts = img_marker[5:-1].rsplit(':', 1)
            if parts:
                return parts[0]
        return None
    
    def _build_pages(self):
        """构建全书页面列表"""
        self._pages = []
        
        if not self.meta:
            return
        
        for chapter_idx, chapter in enumerate(self.meta.chapters):
            # 估计该章节需要多少子页
            estimated_pages = max(1, chapter.char_count // MAX_PAGE_CHARS + 1)
            
            if estimated_pages == 1:
                # 短章节：一页
                self._pages.append(Page(
                    chapter_index=chapter_idx,
                    sub_page=0,
                    total_sub_pages=1,
                    char_start=0,
                    char_end=-1,
                ))
            else:
                # 长章节：先创建占位页面，实际分页在加载时确定
                for sub in range(estimated_pages):
                    self._pages.append(Page(
                        chapter_index=chapter_idx,
                        sub_page=sub,
                        total_sub_pages=estimated_pages,
                        char_start=sub * MAX_PAGE_CHARS,
                        char_end=(sub + 1) * MAX_PAGE_CHARS if sub < estimated_pages - 1 else -1,
                    ))
    
    def _load_chapter_content(self, chapter_index: int) -> str:
        """懒加载章节内容"""
        if chapter_index in self._chapter_content_cache:
            return self._chapter_content_cache[chapter_index]
        
        if not self.meta or chapter_index >= len(self.meta.chapters):
            return ""
        
        chapter = self.meta.chapters[chapter_index]
        
        try:
            with open(self.meta.file_path, "rb") as f:
                f.seek(chapter.byte_start)
                raw_data = f.read(chapter.byte_end - chapter.byte_start)
                content = raw_data.decode(self.meta.encoding, errors="ignore")
                
                # 缓存（最多缓存5个章节）
                if len(self._chapter_content_cache) >= 5:
                    # 删除最旧的
                    oldest = min(self._chapter_content_cache.keys())
                    del self._chapter_content_cache[oldest]
                
                self._chapter_content_cache[chapter_index] = content
                
                # 更新章节的实际字符数
                chapter.char_count = len(content)
                
                return content
                
        except Exception as e:
            print(f"加载章节失败: {e}")
            return ""
    
    def _split_chapter_into_pages(self, chapter_index: int, content: str) -> List[Page]:
        """将章节内容拆分成子页（在段落边界拆分，避免切断图片标记）"""
        if chapter_index in self._chapter_pages_cache:
            return self._chapter_pages_cache[chapter_index]
        
        pages = []
        content_len = len(content)
        
        if content_len <= MAX_PAGE_CHARS:
            # 短章节：一页
            pages.append(Page(
                chapter_index=chapter_index,
                sub_page=0,
                total_sub_pages=1,
                char_start=0,
                char_end=content_len,
            ))
        else:
            # 长章节：在段落边界拆分
            current_start = 0
            sub_page = 0
            
            while current_start < content_len:
                # 目标结束位置
                target_end = min(current_start + MAX_PAGE_CHARS, content_len)
                
                if target_end >= content_len:
                    # 最后一页
                    actual_end = content_len
                else:
                    # 在段落边界（双换行或单换行）处拆分
                    # 先找双换行
                    search_start = max(current_start + MIN_PAGE_CHARS, target_end - 500)
                    double_newline = content.rfind('\n\n', search_start, target_end + 200)
                    
                    if double_newline > current_start + MIN_PAGE_CHARS:
                        actual_end = double_newline + 2
                    else:
                        # 找单换行
                        single_newline = content.rfind('\n', search_start, target_end + 100)
                        if single_newline > current_start + MIN_PAGE_CHARS:
                            actual_end = single_newline + 1
                        else:
                            # 没有好的分割点，强制分割
                            actual_end = target_end
                    
                    # 检查是否在图片标记中间切断了，如果是则调整
                    # 传入 current_start 作为最小位置，防止死循环
                    actual_end = self._adjust_split_for_image_marker(content, actual_end, current_start + 100)
                
                pages.append(Page(
                    chapter_index=chapter_index,
                    sub_page=sub_page,
                    total_sub_pages=0,  # 稍后更新
                    char_start=current_start,
                    char_end=actual_end,
                ))
                
                current_start = actual_end
                sub_page += 1
            
            # 更新总子页数
            total = len(pages)
            for p in pages:
                p.total_sub_pages = total
        
        self._chapter_pages_cache[chapter_index] = pages
        return pages
    
    def _adjust_split_for_image_marker(self, content: str, split_pos: int, min_pos: int = 0) -> int:
        """
        检查分割位置是否在图片标记 [IMG||...||...] 中间，如果是则调整
        返回调整后的安全分割位置
        
        Args:
            content: 内容文本
            split_pos: 原始分割位置
            min_pos: 最小允许的分割位置（防止死循环）
        """
        # 向前查找最近的 [IMG|| 开始标记（最多向前找500字符，足够覆盖长路径）
        search_start = max(min_pos, split_pos - 500)
        last_img_start = content.rfind('[IMG||', search_start, split_pos)
        
        if last_img_start == -1:
            # 没有图片标记在附近，安全
            return split_pos
        
        # 找到这个图片标记的结束位置（找 ] 的位置，但限制在合理范围内）
        img_end = content.find(']', last_img_start, last_img_start + 500)
        
        if img_end == -1:
            # 找不到结束标记，可能格式有问题，保持原位置
            return split_pos
        
        if img_end < split_pos:
            # 图片标记在分割点之前已经完整结束，安全
            return split_pos
        
        # 分割点在图片标记内部！需要调整
        # 方案1：在图片标记之后分割（把整个图片放到当前页）
        after_img = img_end + 1
        if after_img <= split_pos + 200:  # 如果图片标记不太长，放到当前页
            return after_img
        
        # 方案2：在图片标记之前分割（把图片放到下一页）
        # 在图片标记前找一个换行符作为分割点
        safe_pos = content.rfind('\n', search_start, last_img_start)
        if safe_pos > min_pos:
            return safe_pos + 1
        
        # 方案3：如果找不到换行，直接在图片标记开始处分割
        if last_img_start > min_pos:
            return last_img_start
        
        # 最后保底：返回原位置
        return split_pos
    
    # ===== 公共API =====
    
    def get_total_pages(self) -> int:
        """获取总页数"""
        return len(self._pages)
    
    def get_chapter_count(self) -> int:
        """获取章节数"""
        return len(self.meta.chapters) if self.meta else 0
    
    def get_chapter_info(self, chapter_index: int) -> Optional[Chapter]:
        """获取章节信息"""
        if not self.meta or chapter_index >= len(self.meta.chapters):
            return None
        return self.meta.chapters[chapter_index]
    
    def get_page_for_chapter(self, chapter_index: int) -> int:
        """获取章节对应的页码"""
        for i, page in enumerate(self._pages):
            if page.chapter_index == chapter_index:
                return i
        return 0
    
    def read_page(self, page_index: int) -> tuple[str, int, int, str]:
        """
        读取指定页的内容
        返回: (文本内容, 当前页码, 总页数, 页面标题)
        """
        if not self.meta or page_index < 0 or page_index >= len(self._pages):
            return "", 0, 0, ""
        
        page = self._pages[page_index]
        chapter_index = page.chapter_index
        
        # 懒加载章节内容
        content = self._load_chapter_content(chapter_index)
        
        # 获取实际的分页信息
        actual_pages = self._split_chapter_into_pages(chapter_index, content)
        
        # 找到对应的子页
        if page.sub_page < len(actual_pages):
            actual_page = actual_pages[page.sub_page]
            char_start = actual_page.char_start
            char_end = actual_page.char_end if actual_page.char_end > 0 else len(content)
            page_content = content[char_start:char_end]
            
            # 页面标题
            chapter = self.meta.chapters[chapter_index]
            if actual_page.total_sub_pages > 1:
                title = f"{chapter.title} ({actual_page.sub_page + 1}/{actual_page.total_sub_pages})"
            else:
                title = chapter.title
            
            return page_content, page_index, len(self._pages), title
        else:
            # 子页索引超出，返回整章内容
            return content, page_index, len(self._pages), self.meta.chapters[chapter_index].title
    
    def read_chapter(self, chapter_index: int) -> str:
        """读取整章内容（用于目录跳转）"""
        return self._load_chapter_content(chapter_index)
    
    def close(self):
        """关闭并清理缓存"""
        self._chapter_content_cache.clear()
        self._chapter_pages_cache.clear()


def parse_book(file_path: str) -> Optional[StreamingBookReader]:
    """打开书籍"""
    reader = StreamingBookReader(file_path)
    if reader.open():
        return reader
    return None
