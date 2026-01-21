<div align="center">

# 📖 FletReader

**轻量级桌面阅读器 | Lightweight Desktop Reader**

[![Python](https://img.shields.io/badge/Python-3.8+-blue.svg)](https://python.org)
[![Flet](https://img.shields.io/badge/Flet-0.80+-purple.svg)](https://flet.dev)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

*专为「边工作边摸鱼」设计的悬浮阅读器*

[功能特性](#-功能特性) • [快速开始](#-快速开始) • [使用指南](#-使用指南) • [快捷键](#-快捷键)

</div>

---

## ✨ 功能特性

### 📚 阅读体验
- **多格式支持** - TXT、EPUB 格式，智能编码检测
- **智能分章** - 自动识别章节结构，支持目录导航
- **流式加载** - 大文件秒开，按需加载不卡顿
- **EPUB图片** - 支持显示 EPUB 内嵌图片

### 🎨 个性化
- **多主题** - 日间/夜间/护眼/绿野模式
- **字体调节** - 字号、行距、字体自由设置
- **透明模式** - 透明度可调，支持鼠标穿透
- **置顶悬浮** - 始终保持在其他窗口上方

### 📁 书架管理
- **阅读记录** - 自动保存进度，下次继续
- **书籍系列** - 多卷小说合并管理，连续阅读
- **智能识别** - 自动检测同系列文件

### ⚡ 便捷操作
- **自动滚动** - 可调速度，解放双手
- **快捷键** - 全键盘操作支持
- **摸鱼模式** - 透明+穿透+置顶，懂的都懂

---

## 🚀 快速开始

### 环境要求
- Python 3.8+
- Windows / macOS / Linux

### 安装

```bash
# 克隆项目
git clone https://github.com/yourusername/fletreader.git
cd fletreader

# 安装依赖
pip install -r requirements.txt

# 启动
python main.py
```

### 依赖说明
```
flet>=0.80.0      # UI框架
ebooklib          # EPUB解析
beautifulsoup4    # HTML处理
chardet           # 编码检测
lxml              # XML解析
```

---

## 📖 使用指南

### 打开书籍
1. 点击工具栏 📂 按钮选择文件
2. 或直接拖拽文件到窗口
3. 支持 `.txt` 和 `.epub` 格式

### 创建书籍系列
适用于分卷出版的小说（如 第1卷.epub, 第2卷.epub...）

1. 打开书架 📚
2. 点击书籍右侧菜单 → 「创建系列」
3. 自动检测同目录相似文件
4. 读完一卷自动提示下一卷

### 摸鱼模式设置
```
1. 📌 开启置顶模式（窗口悬浮）
2. ⚙️ 设置 → 调低透明度（30%~50%）
3. ⚙️ 设置 → 开启鼠标穿透
4. 尽情摸鱼！（按 ESC 恢复正常）
```

---

## ⌨️ 快捷键

| 快捷键 | 功能 |
|--------|------|
| `←` / `Page Up` | 上一页 |
| `→` / `Page Down` | 下一页 |
| `Space` | 开始/停止自动滚动 |
| `ESC` | 关闭面板 / 取消鼠标穿透 |
| `Ctrl+T` | 切换鼠标穿透模式 |

---

## 📁 项目结构

```
fletreader/
├── main.py           # 主程序入口
├── config.py         # 配置管理
├── book_parser.py    # 书籍解析
├── themes.py         # 主题定义
├── requirements.txt  # 依赖列表
├── assets/           # 资源文件
│   └── qrcode.png   # 收款二维码（可选）
├── LICENSE           # MIT 协议
└── README.md         # 说明文档
```

---

## 🎯 路线图

- [x] 基础阅读功能
- [x] 多主题支持
- [x] 书架管理
- [x] 书籍系列
- [x] 透明模式
- [x] 鼠标穿透
- [ ] 划词翻译
- [ ] TTS 朗读
- [ ] 在线书源

---

## 🤝 贡献

欢迎提交 Issue 和 Pull Request！

---

## ☕ 支持作者

如果这个项目对你有帮助，可以请作者喝杯咖啡~

点击应用内 ☕ 图标查看收款码

---

## 📄 许可证

[MIT License](LICENSE) © 2026

---

<div align="center">
  <sub>Made with ❤️ and Python</sub>
</div>
