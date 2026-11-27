# L4D2-CaptionGuiCompiler

> A tiny, zero-dependency GUI that **batch-compiles Left 4 Dead 2 caption/subtitle `.txt` files into `.dat`** using Valve's official `captioncompiler.exe`.
>
> 一个零依赖的小工具：**批量把求生之路2 的字幕 txt 编译成 dat**，GUI 图形界面，调用 Valve 官方 `captioncompiler.exe`。

**[English](#english) | [简体中文](#简体中文)**

---

## English

### Why this tool?

Compiling custom captions for Left 4 Dead 2 the official way is painful:

1. The `.txt` must be **UTF-16 LE** encoded;
2. It must be manually placed inside one of five game folders
   (`left4dead2` / `left4dead2_dlc1` / `left4dead2_dlc2` / `left4dead2_dlc3` / `update`),
   otherwise `captioncompiler.exe` can't find it;
3. You have to drag the file onto `Left 4 Dead 2\bin\captioncompiler.exe` in Explorer;
4. Large files fail and must be **renamed to `.bat`** and compiled again;
5. Worst of all: on current installations (2024 Authoring Tools + 2026 game updates)
   the classic drag-and-drop simply **fails silently with exit code 1** —
   the 2024 build of `captioncompiler.exe` can't locate `gameinfo.txt` by itself.

**L4D2-CaptionCompiler does all of this automatically**, including the `-game`
argument that fixes the silent failure — you just pick files and click Start.

### Features

- Batch conversion: add files, add a whole folder (recursive), or scan the game folders
- Encoding guard: auto-detects UTF-8 / GBK / UTF-8 BOM / BOM-less UTF-16 and
  converts to UTF-16 LE — external files are never modified, only the temp copy
- Auto staging: copies each txt into a valid game folder, cleans up afterwards
- Always passes `-game <folder>` to `captioncompiler.exe` (the reliable invocation,
  verified against the real compiler)
- Large-file fallback: automatically retries with a `.bat` extension
  (the community workaround) when a direct compile fails
- Safety: an existing old `.dat` is backed up to `.bak` and restored if the new
  compile fails — you can't brick a working subtitle mod
- Result `.dat` appears next to your original txt; an optional extra copy stays in
  the game folder and works in-game immediately
- Interface language: 简体中文 / 繁體中文 / English / Русский (switchable, remembered)
- Single ~10 MB exe, **no Python required** — or run from source with Python 3.8+

### Requirements

- Windows
- Left 4 Dead 2 with **Left 4 Dead 2 Authoring Tools** installed in Steam
  (the Authoring Tools provide `bin\captioncompiler.exe`)

### Usage

1. Get `L4D2字幕编译工具.exe` from [Releases](../../releases) (or run `l4d2_caption_converter.py`).
2. Launch it, confirm the game root folder
   (e.g. `C:\Program Files (x86)\Steam\steamapps\common\Left 4 Dead 2`) —
   it's auto-detected and remembered.
   The status line shows whether `captioncompiler.exe` was found and which of the
   five game folders are usable (✓ has `gameinfo.txt`, △ missing, ✗ absent).
3. Add the txt files you want to compile, then click **Start**.
4. The compiled `.dat` lands **next to your original txt**; if the
   "keep a copy in the game folder" option is on (default), the game folder copy
   takes effect in-game right away.

### How it works

| Manual workflow (the old way) | L4D2-CaptionCompiler |
| --- | --- |
| txt must be UTF-16 LE | encoding auto-detected and converted |
| copy txt into a game folder yourself | auto-copied to a staging folder, auto-cleaned |
| drag txt onto `bin\captioncompiler.exe` — often fails silently | always invoked with `-game`, the reliable way |
| rename big files to `.bat` yourself | automatic `.bat` retry |
| dat appears wherever the txt was | dat copied back next to your original txt |

Caption files in **any language** (schinese / tchinese / russian / english / …)
compile fine — the subtitle language is decided by the `"Language"` field inside
the txt, no extra setting needed.

### Build from source

```
pip install pyinstaller
pyinstaller --onefile --noconsole l4d2_caption_converter.py
```

### Tests

```
python test_l4d2_caption_converter.py
```

36 checks covering encoding detection, staging, `.bat` fallback, in-place
compilation and backup/restore — no game installation required.

### License

[MIT](LICENSE). Not affiliated with Valve. Left 4 Dead 2 is a trademark of Valve Corporation.

---

## 简体中文

### 为什么需要这个工具？

官方流程编译 L4D2 字幕非常麻烦：

1. txt 必须是 **UTF-16 LE** 编码；
2. 必须手动放进五个游戏目录之一
   （`left4dead2` / `left4dead2_dlc1` / `left4dead2_dlc2` / `left4dead2_dlc3` / `update`），
   否则 `captioncompiler.exe` 找不到文件；
3. 要在资源管理器里把 txt 拖到 `Left 4 Dead 2\bin\captioncompiler.exe` 上；
4. 大文件会编译失败，必须**改名成 `.bat`** 再编一次；
5. 最坑的是：在当前版本的 L4D2 上（2024 版工具 + 2026 年游戏更新），
   直接拖拽会**静默失败、退出码 1**——因为 2024 版 captioncompiler
   自己找不到 `gameinfo.txt`。

**L4D2-CaptionCompiler 把这些全部自动化**，包括修复静默失败的 `-game`
参数——你只需要选文件、点开始。

### 功能特性

- 批量转换：添加文件 / 添加整个文件夹（递归）/ 扫描游戏目录
- 编码把关：自动识别 UTF-8 / GBK / 带 BOM 的 UTF-8 / 无 BOM 的 UTF-16，
  转成 UTF-16 LE——外部文件只转游戏目录里的临时副本，原文件不动
- 自动暂存：把 txt 复制进合法的游戏目录编译，转完自动清理
- 始终以 `-game <目录>` 方式调用 `captioncompiler.exe`（真机验证过的可靠调用方式）
- 大文件回退：直接编译失败时自动改用 `.bat` 扩展名重试（社区通用解法）
- 安全兜底：游戏目录里已有的旧 `.dat` 会先备份成 `.bak`，
  新编译失败则自动恢复——不会弄坏正在用的字幕
- 编译出的 `.dat` 自动放回 **txt 原位置**；默认在游戏目录里也保留一份，进游戏直接生效
- 界面语言：简体中文 / 繁體中文 / English / Русский（可切换，自动记忆）
- 单文件约 10MB 的 exe，**无需安装 Python**；也可用 Python 3.8+ 直接跑源码

### 环境要求

- Windows
- Steam 里的 Left 4 Dead 2，且已安装 **Left 4 Dead 2 Authoring Tools**
  （编译器 `bin\captioncompiler.exe` 来自 Authoring Tools）

### 使用方法

1. 从 [Releases](../../releases) 下载 `L4D2字幕编译工具.exe`
   （或直接运行 `l4d2_caption_converter.py`）。
2. 打开后确认游戏根目录（如 `J:\SteamLibrary\steamapps\common\Left 4 Dead 2`），
   会自动检测并记住。状态栏显示 `captioncompiler.exe` 是否找到、
   五个游戏目录是否可用（✓ 有 gameinfo.txt、△ 缺失、✗ 不存在）。
3. 添加要编译的 txt，点 **开始转换**。
4. `.dat` 生成在 **txt 旁边**；默认选项下游戏目录里也留了一份，进游戏立即生效。

### 工作原理

| 原版手动流程 | L4D2-CaptionCompiler |
| --- | --- |
| txt 必须是 UTF-16 LE | 编码自动检测并转换 |
| 自己把 txt 拷进游戏目录 | 自动复制到暂存目录、自动清理 |
| 拖到 `bin\captioncompiler.exe` 上，经常静默失败 | 自动带 `-game` 调用，可靠方式 |
| 大文件自己改名 `.bat` | 自动回退重试 |
| dat 出现在 txt 所在处 | dat 自动复制回 txt 原位置 |

**任何语言**的字幕文件（schinese / tchinese / russian / english / …）都能编译——
字幕语言由 txt 内容里的 `"Language"` 字段决定，无需额外设置。

### 从源码构建

```
pip install pyinstaller
pyinstaller --onefile --noconsole l4d2_caption_converter.py
```

### 测试

```
python test_l4d2_caption_converter.py
```

36 项检查，覆盖编码检测、暂存复制、`.bat` 回退、原地编译与备份恢复——
不需要装游戏即可运行。

### 许可证

[MIT](LICENSE)。与 Valve 无关联。Left 4 Dead 2 是 Valve Corporation 的商标。
