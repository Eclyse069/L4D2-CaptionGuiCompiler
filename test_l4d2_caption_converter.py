# -*- coding: utf-8 -*-
"""
l4d2_caption_converter 的冒烟测试（不需要真实游戏和 captioncompiler.exe，
通过 monkeypatch run_compiler 模拟编译器的成功/失败行为来验证流水线逻辑）。
运行：python test_l4d2_caption_converter.py
"""
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
import l4d2_caption_converter as m  # noqa: E402

PASSED = []
FAILED = []


def check(name, cond):
    if cond:
        PASSED.append(name)
        print("  [PASS] %s" % name)
    else:
        FAILED.append(name)
        print("  [  XX] %s" % name)


def log(msg):
    print("    " + msg)


def mk(path, text, enc):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode(enc))


def resolve(arg):
    return Path(arg)  # 现在传入的都是绝对路径


# ---- 伪造的 captioncompiler ----
def fake_ok(args, cwd):
    src = resolve(args[-1])
    src.with_suffix(".dat").write_text("DAT", encoding="utf-16")
    return 0, "Found 3 strings in '%s'" % src.name


def fake_txt_fails_bat_ok(args, cwd):
    src = resolve(args[-1])
    if src.suffix.lower() == ".txt":
        return 1, "file too large"
    src.with_suffix(".dat").write_text("DAT", encoding="utf-16")
    return 0, "ok via bat"


def fake_fail(args, cwd):
    return 2, "boom"


def main():
    tmp = Path(tempfile.mkdtemp(prefix="l4d2cc_test_"))
    try:
        root = tmp / "Left 4 Dead 2"
        (root / "bin").mkdir(parents=True)
        for d in m.GAME_DIRS[:2]:  # 只建 left4dead2 / left4dead2_dlc1
            (root / d).mkdir()
            (root / d / "gameinfo.txt").write_text("gameinfo", encoding="ascii")
        compiler = root / "bin" / "captioncompiler.exe"
        compiler.write_bytes(b"MOCK-EXE")

        # ---- 目录校验 ----
        c, usable, probs, found = m.validate_root(root)
        check("validate_root: 编译器与可用目录均有效",
              not probs and usable == found and len(usable) == 2)
        # 模拟一个目录缺 gameinfo.txt
        (root / m.GAME_DIRS[2]).mkdir()
        c2, usable2, probs2, found2 = m.validate_root(root)
        check("validate_root: 缺 gameinfo 的目录不算可用",
              len(found2) == 3 and len(usable2) == 2 and not probs2)
        c3, usable3, probs3, found3 = m.validate_root(tmp / "no_such_dir")
        check("validate_root: 错误目录报两处问题", len(probs3) == 2)

        # ---- 界面语言字典完整性 ----
        base = set(m.LANGUAGES["zh-CN"].keys())
        all_same = True
        for code in m.LANGUAGES:
            if set(m.LANGUAGES[code].keys()) != base:
                all_same = False
                print("    语言 %s 缺/多键: %s"
                      % (code, set(m.LANGUAGES[code].keys()) ^ base))
        check("i18n: 四种语言键完全一致", all_same)
        samples = []
        for code in ("zh-CN", "zh-TW", "en", "ru"):
            m.set_language(code)
            samples.append(m.L("BTN_SCAN"))
            fmt = m.L("BATCH_DONE", 2, 3)
            if "2" not in fmt or "3" not in fmt:
                check("i18n: %s 的 BATCH_DONE 格式化异常" % code, False)
            m.set_language("zh-CN")
        check("i18n: L() 能按语言取值并格式化", len(set(samples)) == 4)
        print("    " + " / ".join(samples))

        # ---- 编码检测 ----
        p = tmp / "enc_utf16le.txt"
        mk(p, "你好", "utf-16")            # Windows 上 'utf-16' = LE + BOM
        check("detect: UTF-16 LE (BOM) 合格", m.detect_encoding(p) == ("utf-16-le", True))
        p = tmp / "enc_utf8bom.txt"
        mk(p, "lang\n{}\n", "utf-8-sig")
        check("detect: UTF-8 BOM 不合格", m.detect_encoding(p) == ("utf-8-sig", False))
        p = tmp / "enc_gbk.txt"
        mk(p, "中文", "gbk")
        check("detect: GBK 不合格", m.detect_encoding(p)[0] == "gbk/ansi")
        p = tmp / "enc_utf16_nobom.txt"
        p.write_bytes("abc".encode("utf-16-le"))
        check("detect: 无BOM UTF-16LE 识别为需修复",
              m.detect_encoding(p) == ("utf-16-le (no BOM)", False))

        # ---- 编码转换 ----
        p = tmp / "conv.txt"
        mk(p, "中文内容", "utf-8")
        m.convert_to_utf16le(p, "utf-8")
        check("convert: 生成 FF FE BOM", p.read_bytes()[:2] == b"\xff\xfe")
        check("convert: 内容一致",
              p.read_bytes()[2:].decode("utf-16-le") == "中文内容")

        # ---- A: 外部 UTF-8 文件，正常编译，保留游戏目录 dat ----
        m.run_compiler = fake_ok
        ext = tmp / "mods" / "closecaption_test.txt"
        mk(ext, "lang\n{\n}", "utf-8")
        ok = m.compile_one(root, compiler, "left4dead2", ext,
                           auto_fix=True, bat_fallback=True,
                           keep_dat=True, log=log)
        check("A: 转换成功", ok)
        check("A: dat 复制回原位置", ext.with_suffix(".dat").is_file())
        check("A: 游戏目录保留 dat",
              (root / "left4dead2" / "closecaption_test.dat").is_file())
        check("A: 游戏目录临时 txt 已清理",
              not (root / "left4dead2" / "closecaption_test.txt").exists())
        check("A: 原文件未被改动编码",
              ext.read_bytes().startswith(b"lang"))

        # ---- B: keep_dat=False → 游戏目录 dat 被清掉 ----
        ext_b = tmp / "mods" / "cc_b.txt"
        mk(ext_b, "x", "utf-16")
        ok = m.compile_one(root, compiler, "left4dead2", ext_b,
                           keep_dat=False, log=log)
        check("B: 转换成功", ok)
        check("B: 原位置有 dat", ext_b.with_suffix(".dat").is_file())
        check("B: 游戏目录 dat 已清理",
              not (root / "left4dead2" / "cc_b.dat").exists())

        # ---- C: txt 编译失败 → .bat 回退成功 ----
        m.run_compiler = fake_txt_fails_bat_ok
        ext_c = tmp / "mods" / "bigfile.txt"
        mk(ext_c, "y", "utf-16")
        ok = m.compile_one(root, compiler, "left4dead2", ext_c,
                           auto_fix=True, bat_fallback=True,
                           keep_dat=True, log=log)
        check("C: .bat 回退成功", ok)
        check("C: dat 在原位置", ext_c.with_suffix(".dat").is_file())
        check("C: 游戏目录 .bat/.txt 临时文件已清理",
              not (root / "left4dead2" / "bigfile.bat").exists()
              and not (root / "left4dead2" / "bigfile.txt").exists())

        # ---- D: 完全失败 → 返回 False，无 dat ----
        m.run_compiler = fake_fail
        ext_d = tmp / "mods" / "broken.txt"
        mk(ext_d, "z", "utf-16")
        ok = m.compile_one(root, compiler, "left4dead2", ext_d, log=log)
        check("D: 失败返回 False", ok is False)
        check("D: 原位置没有 dat", not ext_d.with_suffix(".dat").exists())
        check("D: 临时文件已清理",
              not (root / "left4dead2" / "broken.txt").exists()
              and not (root / "left4dead2" / "broken.bat").exists())

        # ---- E: 游戏目录内文件原地编译（GBK → 原地转 UTF-16 LE，旧 dat 备份后替换）----
        m.run_compiler = fake_ok
        ing = root / "left4dead2" / "closecaption_zh.txt"
        mk(ing, "中文内容", "gbk")
        old_dat = ing.with_suffix(".dat")
        old_dat.write_bytes(b"OLD-DAT")
        ok = m.compile_one(root, compiler, "left4dead2", ing,
                           auto_fix=True, keep_dat=True, log=log)
        check("E: 原地编译成功", ok)
        check("E: 文件已原地转为 UTF-16 LE", ing.read_bytes()[:2] == b"\xff\xfe")
        check("E: dat 已更新", old_dat.is_file()
              and old_dat.read_bytes() != b"OLD-DAT")
        check("E: 无残留 .bak",
              not ing.with_name(ing.stem + ".dat.bak").exists())

        # ---- F: 原地编译失败 → 旧 dat 恢复 ----
        m.run_compiler = fake_fail
        ing2 = root / "left4dead2" / "closecaption_old.txt"
        mk(ing2, "q", "utf-16")
        old_dat2 = ing2.with_suffix(".dat")
        old_dat2.write_bytes(b"OLD-DAT-2")
        ok = m.compile_one(root, compiler, "left4dead2", ing2,
                           auto_fix=True, bat_fallback=True, log=log)
        check("F: 失败返回 False", ok is False)
        check("F: 旧 dat 已恢复", old_dat2.read_bytes() == b"OLD-DAT-2")
        check("F: txt 名字未变（.bat 已换回）", ing2.is_file())

        # ---- G: 不允许自动转码时，非 UTF-16 LE 直接跳过 ----
        m.run_compiler = fake_ok
        ext_g = tmp / "mods" / "wrongenc.txt"
        mk(ext_g, "w", "gbk")
        ok = m.compile_one(root, compiler, "left4dead2", ext_g,
                           auto_fix=False, log=log)
        check("G: 未开启自动转码时跳过", ok is False)
        check("G: 原位置无 dat", not ext_g.with_suffix(".dat").exists())

        # ---- H: 暂存目录同名冲突 → 自动换到 dlc1 ----
        collide = root / "left4dead2" / "collide.txt"
        mk(collide, "keep me", "utf-16")
        ext_h = tmp / "mods2" / "collide.txt"
        mk(ext_h, "h", "utf-16")
        ok = m.compile_one(root, compiler, "left4dead2", ext_h, log=log)
        check("H: 冲突时换目录仍成功", ok)
        check("H: 游戏目录里原有同名文件未被删除",
              collide.read_bytes().decode("utf-16") == "keep me")

        print()
        print("通过 %d 项，失败 %d 项" % (len(PASSED), len(FAILED)))
        return 1 if FAILED else 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
