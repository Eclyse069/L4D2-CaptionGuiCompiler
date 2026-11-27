#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
L4D2 字幕编译工具
================
批量把求生之路2 (Left 4 Dead 2) 的字幕 txt 编译成 .dat，
借助 Left 4 Dead 2 Authoring Tools 自带的 captioncompiler.exe。

自动完成原版手动流程：
  1. 检查 txt 编码，必要时自动转换为 UTF-16 LE；
  2. 把 txt 复制进游戏目录（left4dead2 / left4dead2_dlc1 / left4dead2_dlc2 /
     left4dead2_dlc3 / update 之一）——captioncompiler 的搜索路径只认这几个目录；
  3. 调用 bin 里的 captioncompiler.exe 编译，自动带上 -game 参数指向 txt 所在的
     游戏子目录（2024 版工具不会自己定位 gameinfo.txt，缺少 -game 会静默失败）；
  4. 大文件编译失败时自动把扩展名改成 .bat 重试（社区通用解法）；
  5. 把生成的 .dat 复制回 txt 原位置，并清理游戏目录里的临时文件。

界面语言：简体中文 / 繁體中文 / English / Русский。
仅依赖 Python 标准库（tkinter 画界面），Windows 下运行，Python 3.8+。
"""

import json
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import traceback
from pathlib import Path

try:
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox
    HAS_TK = True
except Exception:  # 无界面环境（例如被测试脚本 import）也能使用核心逻辑
    HAS_TK = False

GAME_DIRS = ("left4dead2", "left4dead2_dlc1", "left4dead2_dlc2",
             "left4dead2_dlc3", "update")
CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0
COMPILE_TIMEOUT = 300  # 单次编译超时（秒）

# ---------------------------------------------------------------- 界面语言

# 四种语言共用的文案键。所有面向用户的文字都必须走 L()。
LANGUAGES = {
    "zh-CN": {
        "APP_TITLE": "L4D2 字幕编译工具 · txt → dat 批量转换",
        "ROOT_LABEL": "游戏根目录：",
        "BROWSE": "浏览…",
        "STATUS_EMPTY_ROOT": "请选择 Left 4 Dead 2 游戏根目录"
                            "（通常是 Steam\\steamapps\\common\\Left 4 Dead 2）",
        "STATUS_OK": "✓ 已找到 bin\\captioncompiler.exe",
        "DIR_LEGEND": "（✓ 可编译  △ 缺 gameinfo.txt  ✗ 不存在）",
        "STAGING_LABEL": "编译暂存目录：",
        "LANG_UI_LABEL": "语言 / Language:",
        "FILES_FRAME": "待转换文件（txt，可多选 / 可扫描）",
        "BTN_ADD_FILES": "添加文件…",
        "BTN_ADD_FOLDER": "添加文件夹…",
        "BTN_SCAN": "扫描游戏目录",
        "BTN_REMOVE": "移除所选",
        "BTN_CLEAR": "清空列表",
        "COUNT_FMT": "共 %d 个文件",
        "OPTS_FRAME": "选项",
        "OPT_AUTOFIX": "自动把非 UTF-16 LE 编码转换为 UTF-16 LE"
                       "（外部文件只转游戏目录里的临时副本，不动原文件）",
        "OPT_BAT": "编译失败时把扩展名改成 .bat 重试（大文件通用解法）",
        "OPT_KEEP": "编译后在游戏目录里同时保留一份 .dat（放进游戏即可生效）",
        "START": "开始转换",
        "RUNNING": "转换中…",
        "LOG_FRAME": "日志",
        "DLG_DONE_TITLE": "完成",
        "DLG_DONE_ALL_OK": "全部转换成功：%d / %d",
        "DLG_DONE_PARTIAL": "转换结束：成功 %d / %d。\n失败详情见日志。",
        "DLG_INVALID_ROOT_TITLE": "目录无效",
        "DLG_NO_FILES_TITLE": "提示",
        "DLG_NO_FILES": "请先添加要转换的 txt 文件。",
        "DLG_SCAN_TITLE": "扫描结果",
        "DLG_SCAN_EMPTY": "游戏目录里没有找到 txt 文件。",
        "DLG_PICK_TXT_TITLE": "选择字幕 txt（可按 Ctrl/A 多选）",
        "DLG_FT_TXT": "字幕文件",
        "DLG_FT_ALL": "所有文件",
        "DLG_PICK_DIR_TITLE": "选择包含字幕 txt 的文件夹（含子目录）",
        "DLG_PICK_ROOT_TITLE": "选择 Left 4 Dead 2 游戏根目录",
        "PROB_COMPILER": "未找到 bin\\captioncompiler.exe。请确认：\n"
                         "  1) 选的目录是 Steam\\steamapps\\common\\Left 4 Dead 2；\n"
                         "  2) 已在 Steam 安装 Left 4 Dead 2 Authoring Tools。",
        "PROB_NO_DIRS": "未找到任何游戏目录（left4dead2 / *_dlc1~3 / update）。",
        "PROB_NO_GAMEINFO": "游戏目录里找不到 gameinfo.txt，"
                            "captioncompiler 无法定位游戏。",
        "FILE_MISSING": "  × 文件不存在",
        "NONASCII_HINT": "  · 提示：文件名含非英文字符，"
                         "captioncompiler 可能不支持；失败时请改成英文文件名",
        "COPY_FAIL": "  × 无法复制到 %s：%s",
        "COLLIDE_WARN": "  · 注意：各游戏目录里已有同名文件，将临时覆盖它",
        "COPIED_FMT": "  · 已复制到 %s\\"
                      "（captioncompiler 的搜索路径只认这几个目录）",
        "BAD_ENC_SKIP": "  × 编码是 %s，不是 UTF-16 LE；"
                        "勾选“自动转换编码”后重试",
        "ENC_CONVERTED": "  · 编码 %s → UTF-16 LE 已自动转换",
        "ENC_FAIL": "  × 编码转换失败：%s",
        "BAT_RETRY": "  · 直接编译失败，改用 .bat 扩展名重试（大文件方案）",
        "DONE_INPLACE": "  ✓ 已生成 %s%s",
        "DONE_KEEP": "  ✓ 已生成 %s%s（游戏目录 %s 里同时保留了一份）",
        "STAT_STRINGS": "，共 %s 条字幕",
        "COMPILE_FAIL": "  × 编译失败。captioncompiler 输出：%s",
        "BATCH_LINE": "[%d/%d] %s",
        "BATCH_DONE": "全部完成：成功 %d/%d",
        "UNEXPECTED": "  × 未预料的错误：%s",
        "RC_FMT": "返回码 %s",
        "TIMEOUT": "captioncompiler.exe 运行超时",
        "CANT_RUN": "无法运行 captioncompiler.exe：%s",
    },
    "zh-TW": {
        "APP_TITLE": "L4D2 字幕編譯工具 · txt → dat 批次轉換",
        "ROOT_LABEL": "遊戲根目錄：",
        "BROWSE": "瀏覽…",
        "STATUS_EMPTY_ROOT": "請選擇 Left 4 Dead 2 遊戲根目錄"
                            "（通常是 Steam\\steamapps\\common\\Left 4 Dead 2）",
        "STATUS_OK": "✓ 已找到 bin\\captioncompiler.exe",
        "DIR_LEGEND": "（✓ 可編譯  △ 缺 gameinfo.txt  ✗ 不存在）",
        "STAGING_LABEL": "編譯暫存目錄：",
        "LANG_UI_LABEL": "語言 / Language:",
        "FILES_FRAME": "待轉換檔案（txt，可多選 / 可掃描）",
        "BTN_ADD_FILES": "加入檔案…",
        "BTN_ADD_FOLDER": "加入資料夾…",
        "BTN_SCAN": "掃描遊戲目錄",
        "BTN_REMOVE": "移除所選",
        "BTN_CLEAR": "清空列表",
        "COUNT_FMT": "共 %d 個檔案",
        "OPTS_FRAME": "選項",
        "OPT_AUTOFIX": "自動把非 UTF-16 LE 編碼轉換為 UTF-16 LE"
                       "（外部檔案只轉遊戲目錄裡的暫存副本，不動原始檔案）",
        "OPT_BAT": "編譯失敗時把副檔名改成 .bat 重試（大檔案通用解法）",
        "OPT_KEEP": "編譯後在遊戲目錄裡同時保留一份 .dat（放進遊戲即可生效）",
        "START": "開始轉換",
        "RUNNING": "轉換中…",
        "LOG_FRAME": "日誌",
        "DLG_DONE_TITLE": "完成",
        "DLG_DONE_ALL_OK": "全部轉換成功：%d / %d",
        "DLG_DONE_PARTIAL": "轉換結束：成功 %d / %d。\n失敗詳情見日誌。",
        "DLG_INVALID_ROOT_TITLE": "目錄無效",
        "DLG_NO_FILES_TITLE": "提示",
        "DLG_NO_FILES": "請先加入要轉換的 txt 檔案。",
        "DLG_SCAN_TITLE": "掃描結果",
        "DLG_SCAN_EMPTY": "遊戲目錄裡沒有找到 txt 檔案。",
        "DLG_PICK_TXT_TITLE": "選擇字幕 txt（可按 Ctrl/A 多選）",
        "DLG_FT_TXT": "字幕檔案",
        "DLG_FT_ALL": "所有檔案",
        "DLG_PICK_DIR_TITLE": "選擇包含字幕 txt 的資料夾（含子目錄）",
        "DLG_PICK_ROOT_TITLE": "選擇 Left 4 Dead 2 遊戲根目錄",
        "PROB_COMPILER": "找不到 bin\\captioncompiler.exe。請確認：\n"
                         "  1) 選的目錄是 Steam\\steamapps\\common\\Left 4 Dead 2；\n"
                         "  2) 已在 Steam 安裝 Left 4 Dead 2 Authoring Tools。",
        "PROB_NO_DIRS": "找不到任何遊戲目錄（left4dead2 / *_dlc1~3 / update）。",
        "PROB_NO_GAMEINFO": "遊戲目錄裡找不到 gameinfo.txt，"
                            "captioncompiler 無法定位遊戲。",
        "FILE_MISSING": "  × 檔案不存在",
        "NONASCII_HINT": "  · 提示：檔名含非英文字元，"
                         "captioncompiler 可能不支援；失敗時請改成英文檔名",
        "COPY_FAIL": "  × 無法複製到 %s：%s",
        "COLLIDE_WARN": "  · 注意：各遊戲目錄裡已有同名檔案，將暫時覆蓋它",
        "COPIED_FMT": "  · 已複製到 %s\\"
                      "（captioncompiler 的搜尋路徑只認這幾個目錄）",
        "BAD_ENC_SKIP": "  × 編碼是 %s，不是 UTF-16 LE；"
                        "勾選「自動轉換編碼」後重試",
        "ENC_CONVERTED": "  · 編碼 %s → UTF-16 LE 已自動轉換",
        "ENC_FAIL": "  × 編碼轉換失敗：%s",
        "BAT_RETRY": "  · 直接編譯失敗，改用 .bat 副檔名重試（大檔案方案）",
        "DONE_INPLACE": "  ✓ 已產生 %s%s",
        "DONE_KEEP": "  ✓ 已產生 %s%s（遊戲目錄 %s 裡同時保留了一份）",
        "STAT_STRINGS": "，共 %s 條字幕",
        "COMPILE_FAIL": "  × 編譯失敗。captioncompiler 輸出：%s",
        "BATCH_LINE": "[%d/%d] %s",
        "BATCH_DONE": "全部完成：成功 %d/%d",
        "UNEXPECTED": "  × 未預期的錯誤：%s",
        "RC_FMT": "回傳碼 %s",
        "TIMEOUT": "captioncompiler.exe 執行逾時",
        "CANT_RUN": "無法執行 captioncompiler.exe：%s",
    },
    "en": {
        "APP_TITLE": "L4D2 Caption Tool · txt → dat batch converter",
        "ROOT_LABEL": "Game root folder:",
        "BROWSE": "Browse…",
        "STATUS_EMPTY_ROOT": "Select the Left 4 Dead 2 game root folder "
                             "(usually Steam\\steamapps\\common\\Left 4 Dead 2)",
        "STATUS_OK": "✓ Found bin\\captioncompiler.exe",
        "DIR_LEGEND": "(✓ usable  △ missing gameinfo.txt  ✗ not found)",
        "STAGING_LABEL": "Staging folder:",
        "LANG_UI_LABEL": "Language / 语言:",
        "FILES_FRAME": "Files to convert (txt, multi-select / scan)",
        "BTN_ADD_FILES": "Add files…",
        "BTN_ADD_FOLDER": "Add folder…",
        "BTN_SCAN": "Scan game folders",
        "BTN_REMOVE": "Remove selected",
        "BTN_CLEAR": "Clear list",
        "COUNT_FMT": "%d file(s)",
        "OPTS_FRAME": "Options",
        "OPT_AUTOFIX": "Auto-convert non UTF-16 LE files to UTF-16 LE "
                       "(external files: only the temp copy inside the game "
                       "folder is converted, the original is untouched)",
        "OPT_BAT": "Retry with .bat extension on compile failure "
                   "(common fix for large files)",
        "OPT_KEEP": "Also keep a .dat copy in the game folder "
                    "(works in-game immediately)",
        "START": "Start",
        "RUNNING": "Converting…",
        "LOG_FRAME": "Log",
        "DLG_DONE_TITLE": "Done",
        "DLG_DONE_ALL_OK": "All converted successfully: %d / %d",
        "DLG_DONE_PARTIAL": "Finished: %d / %d succeeded.\nSee log for failures.",
        "DLG_INVALID_ROOT_TITLE": "Invalid folder",
        "DLG_NO_FILES_TITLE": "Notice",
        "DLG_NO_FILES": "Add txt files first.",
        "DLG_SCAN_TITLE": "Scan result",
        "DLG_SCAN_EMPTY": "No txt files found in the game folders.",
        "DLG_PICK_TXT_TITLE": "Select caption txt files (Ctrl/A to select all)",
        "DLG_FT_TXT": "Caption files",
        "DLG_FT_ALL": "All files",
        "DLG_PICK_DIR_TITLE": "Choose a folder containing caption txt files "
                              "(subfolders included)",
        "DLG_PICK_ROOT_TITLE": "Choose the Left 4 Dead 2 game root folder",
        "PROB_COMPILER": "bin\\captioncompiler.exe not found. Check:\n"
                         "  1) the selected folder is "
                         "Steam\\steamapps\\common\\Left 4 Dead 2;\n"
                         "  2) Left 4 Dead 2 Authoring Tools is installed "
                         "in Steam.",
        "PROB_NO_DIRS": "No game folders found (left4dead2 / *_dlc1~3 / update).",
        "PROB_NO_GAMEINFO": "gameinfo.txt not found in the game folders; "
                            "captioncompiler cannot locate the game.",
        "FILE_MISSING": "  × File not found",
        "NONASCII_HINT": "  · Note: the file name contains non-ASCII "
                         "characters which captioncompiler may not support; "
                         "rename it to ASCII letters if it fails",
        "COPY_FAIL": "  × Cannot copy to %s: %s",
        "COLLIDE_WARN": "  · Note: a file with the same name already exists "
                        "in every game folder; it will be overwritten "
                        "temporarily",
        "COPIED_FMT": "  · Copied to %s\\ (captioncompiler only accepts "
                      "files inside these folders)",
        "BAD_ENC_SKIP": "  × Encoding is %s, not UTF-16 LE; enable "
                        "“Auto-convert encoding” and retry",
        "ENC_CONVERTED": "  · Encoding %s → UTF-16 LE converted",
        "ENC_FAIL": "  × Encoding conversion failed: %s",
        "BAT_RETRY": "  · Direct compile failed, retrying with .bat "
                     "extension (large-file workaround)",
        "DONE_INPLACE": "  ✓ Created %s%s",
        "DONE_KEEP": "  ✓ Created %s%s (a copy is kept in game folder %s)",
        "STAT_STRINGS": ", %s caption strings",
        "COMPILE_FAIL": "  × Compile failed. captioncompiler output: %s",
        "BATCH_LINE": "[%d/%d] %s",
        "BATCH_DONE": "All done: %d / %d succeeded",
        "UNEXPECTED": "  × Unexpected error: %s",
        "RC_FMT": "exit code %s",
        "TIMEOUT": "captioncompiler.exe timed out",
        "CANT_RUN": "Failed to run captioncompiler.exe: %s",
    },
    "ru": {
        "APP_TITLE": "Инструмент субтитров L4D2 · txt → dat (пакетно)",
        "ROOT_LABEL": "Корневая папка игры:",
        "BROWSE": "Обзор…",
        "STATUS_EMPTY_ROOT": "Укажите корневую папку Left 4 Dead 2 "
                             "(обычно Steam\\steamapps\\common\\Left 4 Dead 2)",
        "STATUS_OK": "✓ Найден bin\\captioncompiler.exe",
        "DIR_LEGEND": "(✓ готово  △ нет gameinfo.txt  ✗ отсутствует)",
        "STAGING_LABEL": "Промежуточная папка:",
        "LANG_UI_LABEL": "Язык / 语言:",
        "FILES_FRAME": "Файлы для конвертации (txt, можно выбрать несколько)",
        "BTN_ADD_FILES": "Добавить файлы…",
        "BTN_ADD_FOLDER": "Добавить папку…",
        "BTN_SCAN": "Сканировать папки игры",
        "BTN_REMOVE": "Убрать выбранные",
        "BTN_CLEAR": "Очистить список",
        "COUNT_FMT": "Всего файлов: %d",
        "OPTS_FRAME": "Настройки",
        "OPT_AUTOFIX": "Автоматически переводить файлы не в UTF-16 LE "
                       "в UTF-16 LE (для внешних файлов меняется только "
                       "временная копия, оригинал не затрагивается)",
        "OPT_BAT": "При неудаче повторить с расширением .bat "
                   "(известное решение для больших файлов)",
        "OPT_KEEP": "Также оставить копию .dat в папке игры "
                    "(заработает сразу)",
        "START": "Начать конвертацию",
        "RUNNING": "Конвертация…",
        "LOG_FRAME": "Журнал",
        "DLG_DONE_TITLE": "Готово",
        "DLG_DONE_ALL_OK": "Все сконвертированы: %d / %d",
        "DLG_DONE_PARTIAL": "Завершено: успешно %d / %d.\n"
                            "Подробности ошибок — в журнале.",
        "DLG_INVALID_ROOT_TITLE": "Недопустимая папка",
        "DLG_NO_FILES_TITLE": "Внимание",
        "DLG_NO_FILES": "Сначала добавьте txt-файлы.",
        "DLG_SCAN_TITLE": "Результат сканирования",
        "DLG_SCAN_EMPTY": "В папках игры не найдено txt-файлов.",
        "DLG_PICK_TXT_TITLE": "Выберите txt-файлы субтитров "
                              "(Ctrl/A — выбрать все)",
        "DLG_FT_TXT": "Файлы субтитров",
        "DLG_FT_ALL": "Все файлы",
        "DLG_PICK_DIR_TITLE": "Выберите папку с txt-файлами субтитров "
                              "(включая подпапки)",
        "DLG_PICK_ROOT_TITLE": "Выберите корневую папку Left 4 Dead 2",
        "PROB_COMPILER": "Не найден bin\\captioncompiler.exe. Проверьте:\n"
                         "  1) выбранная папка — "
                         "Steam\\steamapps\\common\\Left 4 Dead 2;\n"
                         "  2) в Steam установлены Left 4 Dead 2 "
                         "Authoring Tools.",
        "PROB_NO_DIRS": "Не найдено ни одной папки игры "
                        "(left4dead2 / *_dlc1~3 / update).",
        "PROB_NO_GAMEINFO": "В папках игры не найден gameinfo.txt, "
                            "captioncompiler не сможет найти игру.",
        "FILE_MISSING": "  × Файл не найден",
        "NONASCII_HINT": "  · Внимание: имя файла содержит не-ASCII символы, "
                         "captioncompiler может их не принять; "
                         "при ошибке переименуйте файл",
        "COPY_FAIL": "  × Не удалось скопировать в %s: %s",
        "COLLIDE_WARN": "  · Внимание: файлы с таким именем уже есть во всех "
                        "папках игры; будет временно перезаписан",
        "COPIED_FMT": "  · Скопировано в %s\\ (captioncompiler принимает "
                      "файлы только из этих папок)",
        "BAD_ENC_SKIP": "  × Кодировка %s, а не UTF-16 LE; включите "
                        "«Автоперевод кодировки» и повторите",
        "ENC_CONVERTED": "  · Кодировка %s → UTF-16 LE: сконвертировано",
        "ENC_FAIL": "  × Не удалось сменить кодировку: %s",
        "BAT_RETRY": "  · Прямая компиляция не удалась, повтор с расширением "
                     ".bat (для больших файлов)",
        "DONE_INPLACE": "  ✓ Создан %s%s",
        "DONE_KEEP": "  ✓ Создан %s%s (копия оставлена в папке игры %s)",
        "STAT_STRINGS": ", строк субтитров: %s",
        "COMPILE_FAIL": "  × Компиляция не удалась. Вывод captioncompiler: %s",
        "BATCH_LINE": "[%d/%d] %s",
        "BATCH_DONE": "Готово: успешно %d из %d",
        "UNEXPECTED": "  × Непредвиденная ошибка: %s",
        "RC_FMT": "код возврата %s",
        "TIMEOUT": "captioncompiler.exe не ответил (таймаут)",
        "CANT_RUN": "Не удалось запустить captioncompiler.exe: %s",
    },
}

LANG_NAMES = {"简体中文": "zh-CN", "繁體中文": "zh-TW",
              "English": "en", "Русский": "ru"}
DEFAULT_LANG = "zh-CN"
CURRENT_LANG = DEFAULT_LANG


def set_language(code):
    global CURRENT_LANG
    CURRENT_LANG = code if code in LANGUAGES else DEFAULT_LANG


def L(key, *args):
    """按当前界面语言取文案；缺键回落简体中文。"""
    table = LANGUAGES.get(CURRENT_LANG, LANGUAGES[DEFAULT_LANG])
    s = table.get(key) or LANGUAGES[DEFAULT_LANG].get(key, key)
    return s % args if args else s


# ---------------------------------------------------------------- 配置文件

def _config_path():
    if getattr(sys, "frozen", False):  # PyInstaller 打包后放在 exe 旁边
        return Path(sys.executable).with_name("l4d2_caption_config.json")
    return Path(__file__).with_name("l4d2_caption_config.json")


def load_config():
    try:
        return json.loads(_config_path().read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_config(cfg):
    try:
        _config_path().write_text(
            json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass


# ---------------------------------------------------------------- 目录与编码

def validate_root(root):
    """检查 L4D2 根目录。
    返回 (compiler路径, 可用目录列表[含gameinfo.txt], 错误列表, 全部存在目录列表)。"""
    root = Path(root)
    problems = []
    compiler = root / "bin" / "captioncompiler.exe"
    if not compiler.is_file():
        problems.append(L("PROB_COMPILER"))
    found = [d for d in GAME_DIRS if (root / d).is_dir()]
    usable = [d for d in found if (root / d / "gameinfo.txt").is_file()]
    if not found:
        problems.append(L("PROB_NO_DIRS"))
    elif not usable:
        problems.append(L("PROB_NO_GAMEINFO"))
    return compiler, usable, problems, found


def detect_encoding(path):
    """返回 (编码描述, 是否合格的UTF-16LE)。描述为各语言通用的技术标识。"""
    data = Path(path).read_bytes()
    if data[:2] == b"\xff\xfe":
        return "utf-16-le", True
    if data[:2] == b"\xfe\xff":
        return "utf-16-be", False
    if data[:3] == b"\xef\xbb\xbf":
        return "utf-8-sig", False
    if not data:
        return "empty-file", False
    # 无 BOM 的 UTF-16 LE：偶数长度，且大量零字节落在奇数位
    if len(data) % 2 == 0:
        odd = data[1::2]
        zeros = sum(1 for b in odd if b == 0)
        if zeros / len(odd) >= 0.2:
            return "utf-16-le (no BOM)", False
    try:
        data.decode("utf-8")
        return "utf-8", False
    except UnicodeDecodeError:
        pass
    try:
        data.decode("gbk")
        return "gbk/ansi", False
    except UnicodeDecodeError:
        return "unknown", False


def convert_to_utf16le(path, enc_label):
    """把文件原地转存为带 BOM 的 UTF-16 LE。"""
    p = Path(path)
    if enc_label.startswith("utf-16-le"):          # 无 BOM 的 UTF-16 LE，补 BOM
        text = p.read_bytes().decode("utf-16-le")
    else:
        enc = {"utf-16-be": "utf-16", "utf-8-sig": "utf-8-sig",
               "utf-8": "utf-8", "gbk/ansi": "gbk"}.get(enc_label, "gbk")
        text = p.read_text(encoding=enc, errors="replace").lstrip("\ufeff")
    tmp = p.with_name(p.name + ".__cc_tmp__")
    tmp.write_bytes(b"\xff\xfe" + text.encode("utf-16-le"))
    os.replace(tmp, p)


# ---------------------------------------------------------------- 编译

def run_compiler(args, cwd):
    """运行 captioncompiler.exe。args 为完整参数列表。返回 (返回码, 输出文本)。"""
    try:
        proc = subprocess.run(
            args,
            cwd=str(cwd),
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            timeout=COMPILE_TIMEOUT,
            creationflags=CREATE_NO_WINDOW)
        out = proc.stdout.decode("utf-8", "replace").strip() if proc.stdout else ""
        return proc.returncode, out
    except subprocess.TimeoutExpired:
        return -1, L("TIMEOUT")
    except Exception as e:
        return -1, L("CANT_RUN", e)


def _compile_once(compiler, gamedir, target, with_game=True):
    """编译一次。gamedir = txt 所在目录（需含 gameinfo.txt）。
    2024 版 captioncompiler 不会自己找 gameinfo.txt，必须用 -game 显式指定，
    否则会静默失败（返回码 1、无任何输出）。
    返回 (是否成功, 返回码, 输出, dat路径)。"""
    if with_game:
        args = [str(compiler), "-game", str(gamedir), str(target)]
    else:
        args = [str(compiler), str(target)]  # 拖拽等价调用，留作兜底
    rc, out = run_compiler(args, str(gamedir.parent))
    dat = target.parent / (target.stem + ".dat")
    ok = (rc == 0) and dat.is_file() and dat.stat().st_size > 0
    return ok, rc, out, dat


def _trim_output(out):
    """去掉 tier0 的 CDynamicFunction 调试噪音，留给人看的部分。"""
    lines = [ln.strip() for ln in out.splitlines()
             if ln.strip() and "CDynamicFunction" not in ln]
    return " / ".join(lines)


def _pick_staging(root, staging, src):
    """为外部文件挑一个不会覆盖游戏目录里同名文件的暂存目录。
    只在有 gameinfo.txt 的目录里挑（captioncompiler 需要 -game 指向它们）。"""
    usable = [d for d in GAME_DIRS if (root / d / "gameinfo.txt").is_file()]
    preferred = [d for d in usable if d == staging] + \
                [d for d in usable if d != staging]
    if not preferred:
        preferred = list(GAME_DIRS)  # 兜底
    for d in preferred:
        target = root / d / src.name
        if (not target.exists()) or (target == src):
            return d
    return None  # 所有目录都有同名冲突


def compile_one(root, compiler, staging, src,
                auto_fix=True, bat_fallback=True, keep_dat=True, log=print):
    """
    编译单个 txt。
    - txt 已在五个游戏目录里 → 原地编译，dat 出现在 txt 旁边；
    - txt 在别处 → 复制到暂存游戏目录编译，dat 复制回 txt 原位置。
    返回 True/False。
    """
    root, src = Path(root), Path(src)
    if not src.is_file():
        log(L("FILE_MISSING"))
        return False
    if not src.name.isascii():
        log(L("NONASCII_HINT"))

    in_place = False
    for d in GAME_DIRS:
        if src.parent == root / d:
            staging_dir, target, in_place = d, src, True
            break
    if not in_place:
        staging_dir = _pick_staging(root, staging, src)
        if staging_dir is None:
            staging_dir = staging
            log(L("COLLIDE_WARN"))
        target = root / staging_dir / src.name
        try:
            shutil.copyfile(src, target)
        except Exception as e:
            log(L("COPY_FAIL", target.parent, e))
            return False
        log(L("COPIED_FMT", staging_dir))

    success = False
    used_bat = False
    had_old = False
    bak = None
    dat_path = None
    last_out = ""
    try:
        # 1) 编码检查 / 转换
        enc, ok_enc = detect_encoding(target)
        if not ok_enc:
            if not auto_fix:
                log(L("BAD_ENC_SKIP", enc))
                return False
            try:
                convert_to_utf16le(target, enc)
                log(L("ENC_CONVERTED", enc))
            except Exception as e:
                log(L("ENC_FAIL", e))
                return False

        # 2) 先备份/清掉旧 dat，避免把旧文件误判成编译成功
        dat_path = target.parent / (target.stem + ".dat")
        bak = dat_path.with_name(dat_path.name + ".bak")
        if dat_path.exists():
            had_old = True
            try:
                os.replace(dat_path, bak)
            except OSError:
                bak = None
                try:
                    dat_path.unlink()
                except OSError:
                    pass

        # 3) 编译：先带 -game（2024 版工具必需），再试一次拖拽等价调用兜底
        gamedir = target.parent
        for with_game in (True, False):
            ok, rc, out, dat_path = _compile_once(
                compiler, gamedir, target, with_game)
            last_out = out or L("RC_FMT", rc)
            if ok:
                break

        # 4) 大文件失败 → 改名 .bat 重试（社区通用做法）
        if not ok and bat_fallback:
            bat = target.with_suffix(".bat")
            os.replace(target, bat)
            used_bat = True
            log(L("BAT_RETRY"))
            try:
                for with_game in (True, False):
                    ok, rc, out, dat2 = _compile_once(
                        compiler, gamedir, bat, with_game)
                    last_out = out or L("RC_FMT", rc)
                    if ok:
                        dat_path = dat2
                        break
            finally:
                if in_place:  # 原地模式把 txt 的名字换回来
                    try:
                        os.replace(bat, target)
                    except OSError:
                        pass

        success = ok
        if success:
            stat = ""
            m = re.search(r"Found (\d+) strings", last_out)
            if m:
                stat = L("STAT_STRINGS", m.group(1))
            if in_place:
                log(L("DONE_INPLACE", dat_path, stat))
            else:
                dest = src.parent / dat_path.name
                shutil.copyfile(dat_path, dest)
                if keep_dat:
                    log(L("DONE_KEEP", dest, stat, staging_dir))
                else:
                    dat_path.unlink(missing_ok=True)
                    log(L("DONE_INPLACE", dest, stat))
        else:
            log(L("COMPILE_FAIL", _trim_output(last_out)[:300]))
        return success

    finally:
        # 清理临时文件 / 恢复备份
        if not in_place:
            tmp = target.with_suffix(".bat") if used_bat else target
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass
        if had_old:
            if success:
                bak.unlink(missing_ok=True)          # 新 dat 生效，删掉备份
            else:
                try:
                    os.replace(bak, dat_path)        # 失败则恢复旧 dat
                except OSError:
                    pass


def run_batch(files, root, compiler, staging, opts,
              log, progress=None, done=None):
    """批量编译。files 为路径列表；opts 传给 compile_one。"""
    total, success = len(files), 0
    for i, f in enumerate(files, 1):
        log(L("BATCH_LINE", i, total, Path(f).name))
        try:
            if compile_one(root, compiler, staging, Path(f), log=log, **opts):
                success += 1
        except Exception as e:
            log(L("UNEXPECTED", e))
            log(traceback.format_exc(limit=3))
        if progress:
            progress(i, total)
    log(L("BATCH_DONE", success, total))
    if done:
        done(success, total)


# ---------------------------------------------------------------- GUI

if HAS_TK:

    class App(tk.Tk):

        def __init__(self):
            super().__init__()
            self.items = []        # list[Path]
            self.running = False
            self.q = queue.Queue()

            cfg = load_config()
            set_language(cfg.get("lang", DEFAULT_LANG))
            self.root_var = tk.StringVar(value=cfg.get("root", ""))
            self.staging_var = tk.StringVar(value=cfg.get("staging", GAME_DIRS[0]))
            self.autofix_var = tk.BooleanVar(value=cfg.get("auto_fix", True))
            self.bat_var = tk.BooleanVar(value=cfg.get("bat_fallback", True))
            self.keep_var = tk.BooleanVar(value=cfg.get("keep_dat", True))
            self.lang_var = tk.StringVar(
                value=[n for n, c in LANG_NAMES.items()
                       if c == CURRENT_LANG][0])

            if not self.root_var.get():
                guess = Path(os.environ.get("ProgramFiles(x86)",
                                            r"C:\Program Files (x86)")) \
                    / "Steam" / "steamapps" / "common" / "Left 4 Dead 2"
                if guess.is_dir():
                    self.root_var.set(str(guess))

            self._build()
            self.refresh_status()
            self.protocol("WM_DELETE_WINDOW", self._on_close)
            self.after(100, self._poll)

        # ---------- 界面搭建 ----------

        def _build(self):
            for w in self.winfo_children():
                w.destroy()
            self.title(L("APP_TITLE"))
            pad = {"padx": 8, "pady": 4}

            top = ttk.Frame(self)
            top.pack(fill="x", **pad)
            ttk.Label(top, text=L("ROOT_LABEL")).pack(side="left")
            ttk.Entry(top, textvariable=self.root_var).pack(
                side="left", fill="x", expand=True, padx=4)
            ttk.Button(top, text=L("BROWSE"),
                       command=self.browse_root).pack(side="left")

            status = ttk.Frame(self)
            status.pack(fill="x", **pad)
            self.compiler_lbl = ttk.Label(status, text="", wraplength=860)
            self.compiler_lbl.pack(anchor="w")
            self.dir_lbl = ttk.Label(status, text="", foreground="#555")
            self.dir_lbl.pack(anchor="w")
            row = ttk.Frame(status)
            row.pack(anchor="w")
            ttk.Label(row, text=L("STAGING_LABEL")).pack(side="left")
            self.staging_cb = ttk.Combobox(
                row, textvariable=self.staging_var, state="readonly",
                width=18, values=list(GAME_DIRS))
            self.staging_cb.pack(side="left")
            ttk.Label(row, text=L("LANG_UI_LABEL")).pack(
                side="left", padx=(18, 0))
            self.lang_cb = ttk.Combobox(
                row, textvariable=self.lang_var, state="readonly",
                width=10, values=list(LANG_NAMES))
            self.lang_cb.pack(side="left")
            self.lang_cb.bind("<<ComboboxSelected>>", self._switch_language)

            files = ttk.LabelFrame(self, text=L("FILES_FRAME"))
            files.pack(fill="both", expand=True, **pad)
            inner = ttk.Frame(files)
            inner.pack(fill="both", expand=True, padx=4, pady=4)
            self.lb = tk.Listbox(inner, selectmode="extended",
                                 activestyle="dotbox")
            sb = ttk.Scrollbar(inner, orient="vertical", command=self.lb.yview)
            self.lb.config(yscrollcommand=sb.set)
            self.lb.pack(side="left", fill="both", expand=True)
            sb.pack(side="left", fill="y")
            btns = ttk.Frame(inner)
            btns.pack(side="left", fill="y", padx=6)
            for key, cmd in (("BTN_ADD_FILES", self.add_files),
                             ("BTN_ADD_FOLDER", self.add_folder),
                             ("BTN_SCAN", self.scan_game),
                             ("BTN_REMOVE", self.remove_sel),
                             ("BTN_CLEAR", self.clear_items)):
                ttk.Button(btns, text=L(key), command=cmd).pack(
                    fill="x", pady=2)
            self.count_lbl = ttk.Label(files, text=L("COUNT_FMT", 0))
            self.count_lbl.pack(anchor="e", padx=6, pady=(0, 4))

            opts = ttk.LabelFrame(self, text=L("OPTS_FRAME"))
            opts.pack(fill="x", **pad)
            ttk.Checkbutton(opts, variable=self.autofix_var,
                            text=L("OPT_AUTOFIX")).pack(
                anchor="w", padx=6, pady=(2, 0))
            ttk.Checkbutton(opts, variable=self.bat_var,
                            text=L("OPT_BAT")).pack(anchor="w", padx=6)
            ttk.Checkbutton(opts, variable=self.keep_var,
                            text=L("OPT_KEEP")).pack(
                anchor="w", padx=6, pady=(0, 2))

            act = ttk.Frame(self)
            act.pack(fill="x", **pad)
            self.start_btn = ttk.Button(act, text=L("START"), command=self.start)
            self.start_btn.pack(side="left")
            if self.running:
                self.start_btn.config(state="disabled", text=L("RUNNING"))
            self.pb = ttk.Progressbar(act, mode="determinate")
            self.pb.pack(side="left", fill="x", expand=True, padx=8)

            logf = ttk.LabelFrame(self, text=L("LOG_FRAME"))
            logf.pack(fill="both", expand=True, **pad)
            self.log_text = tk.Text(logf, height=9, state="disabled",
                                    wrap="none", font=("Consolas", 9))
            lsb = ttk.Scrollbar(logf, orient="vertical",
                                command=self.log_text.yview)
            self.log_text.config(yscrollcommand=lsb.set)
            self.log_text.pack(side="left", fill="both", expand=True,
                               padx=4, pady=4)
            lsb.pack(side="left", fill="y", pady=4)
            self.log_text.tag_configure("err", foreground="#c62828")
            self.log_text.tag_configure("ok", foreground="#2e7d32")

        # ---------- 语言切换 ----------

        def _switch_language(self, event=None):
            code = LANG_NAMES.get(self.lang_var.get(), DEFAULT_LANG)
            if code == CURRENT_LANG:
                return
            set_language(code)
            self._save()
            self._build()
            self.refresh_status()
            self._refresh_list()

        # ---------- 后台线程 → 界面 ----------

        def _poll(self):
            if not hasattr(self, "log_text"):   # 语言切换重建界面时跳过一拍
                self.after(100, self._poll)
                return
            try:
                while True:
                    msg = self.q.get_nowait()
                    if msg[0] == "log":
                        self._append_log(msg[1])
                    elif msg[0] == "prog":
                        self.pb["maximum"] = msg[2]
                        self.pb["value"] = msg[1]
                    elif msg[0] == "done":
                        self.running = False
                        self.start_btn.config(state="normal", text=L("START"))
                        s, t = msg[1], msg[2]
                        if s == t:
                            messagebox.showinfo(
                                L("DLG_DONE_TITLE"), L("DLG_DONE_ALL_OK", s, t))
                        else:
                            messagebox.showwarning(
                                L("DLG_DONE_TITLE"),
                                L("DLG_DONE_PARTIAL", s, t))
            except queue.Empty:
                pass
            self.after(100, self._poll)

        def _append_log(self, text):
            self.log_text.config(state="normal")
            tag = None
            if "×" in text[:3]:
                tag = "err"
            elif "✓" in text[:3]:
                tag = "ok"
            self.log_text.insert("end", text + "\n", tag)
            self.log_text.see("end")
            self.log_text.config(state="disabled")

        # ---------- 状态检查 ----------

        def refresh_status(self, event=None):
            root = self.root_var.get().strip().strip('"')
            compiler, usable, problems, found = validate_root(root)
            if not root:
                self.compiler_lbl.config(
                    text=L("STATUS_EMPTY_ROOT"), foreground="#666")
            elif not problems:
                self.compiler_lbl.config(
                    text=L("STATUS_OK"), foreground="#2e7d32")
            else:
                self.compiler_lbl.config(text="✗ " + problems[0],
                                         foreground="#c62828")
            parts = []
            for d in GAME_DIRS:
                if d in usable:
                    parts.append(d + "  ✓")
                elif d in found:
                    parts.append(d + "  △")
                else:
                    parts.append(d + "  ✗")
            self.dir_lbl.config(
                text="  |  ".join(parts) + "    " + L("DIR_LEGEND"))
            values = usable or found or list(GAME_DIRS)
            self.staging_cb["values"] = values
            if self.staging_var.get() not in values:
                self.staging_var.set(values[0])

        def browse_root(self):
            init = self.root_var.get().strip() or None
            d = filedialog.askdirectory(title=L("DLG_PICK_ROOT_TITLE"),
                                        initialdir=init)
            if d:
                self.root_var.set(d)
                self.refresh_status()
                self._save()

        def _save(self):
            save_config({"root": self.root_var.get().strip(),
                         "staging": self.staging_var.get(),
                         "auto_fix": self.autofix_var.get(),
                         "bat_fallback": self.bat_var.get(),
                         "keep_dat": self.keep_var.get(),
                         "lang": CURRENT_LANG})

        # ---------- 文件列表 ----------

        def _add(self, paths):
            known = {str(p) for p in self.items}
            for p in paths:
                if str(p) not in known:
                    self.items.append(Path(p))
                    known.add(str(p))
            self._refresh_list()

        def _refresh_list(self):
            self.lb.delete(0, "end")
            for p in self.items:
                loc = str(p.parent)
                if len(loc) > 60:
                    loc = "…" + loc[-59:]
                self.lb.insert("end", "%s    ←    %s" % (p.name, loc))
            self.count_lbl.config(text=L("COUNT_FMT", len(self.items)))

        def add_files(self):
            paths = filedialog.askopenfilenames(
                title=L("DLG_PICK_TXT_TITLE"),
                filetypes=[(L("DLG_FT_TXT"), "*.txt"),
                           (L("DLG_FT_ALL"), "*.*")])
            if paths:
                self._add(paths)

        def add_folder(self):
            d = filedialog.askdirectory(title=L("DLG_PICK_DIR_TITLE"))
            if d:
                self._add(sorted(Path(d).rglob("*.txt")))

        def scan_game(self):
            root = self.root_var.get().strip()
            compiler, usable, problems, found = validate_root(root)
            if problems:
                messagebox.showerror(L("DLG_INVALID_ROOT_TITLE"),
                                     "\n".join(problems))
                return
            found_txt = []
            for d in usable or found:
                found_txt += sorted((Path(root) / d).glob("*.txt"))
            if not found_txt:
                messagebox.showinfo(L("DLG_SCAN_TITLE"), L("DLG_SCAN_EMPTY"))
                return
            self._add(found_txt)

        def remove_sel(self):
            for i in sorted(self.lb.curselection(), reverse=True):
                del self.items[i]
            self._refresh_list()

        def clear_items(self):
            self.items = []
            self._refresh_list()

        # ---------- 开始转换 ----------

        def start(self):
            if self.running:
                return
            root = self.root_var.get().strip().strip('"')
            compiler, usable, problems, found = validate_root(root)
            if problems:
                messagebox.showerror(L("DLG_INVALID_ROOT_TITLE"),
                                     "\n".join(problems))
                return
            if not self.items:
                messagebox.showwarning(L("DLG_NO_FILES_TITLE"),
                                       L("DLG_NO_FILES"))
                return
            self._save()

            opts = {"auto_fix": self.autofix_var.get(),
                    "bat_fallback": self.bat_var.get(),
                    "keep_dat": self.keep_var.get()}
            files = list(self.items)
            staging = self.staging_var.get()

            self.running = True
            self.start_btn.config(state="disabled", text=L("RUNNING"))
            self.pb["maximum"] = len(files)
            self.pb["value"] = 0

            def log(msg):
                self.q.put(("log", msg))

            def progress(cur, total):
                self.q.put(("prog", cur, total))

            def done(s, t):
                self.q.put(("done", s, t))

            threading.Thread(
                target=run_batch,
                args=(files, Path(root), compiler, staging, opts,
                      log, progress, done),
                daemon=True).start()

        def _on_close(self):
            self._save()
            self.destroy()


def main():
    if not HAS_TK:
        print("此工具需要 tkinter（Windows 官方 Python 安装包默认自带）。")
        sys.exit(1)
    App().mainloop()


if __name__ == "__main__":
    main()
