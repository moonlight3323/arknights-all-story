#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""arknights-all-story 安装器。

把本 skill 安装到各类 agent harness 的技能目录，并（可选）自动定位语料、构建索引。

用法：
    python install.py                       # 交互式选择目标
    python install.py --target dsh          # 安装到 DSH 全局技能目录  ~/.agents/skills/
    python install.py --target claude       # 安装到 Claude Code      ~/.claude/skills/
    python install.py --target project      # 安装到当前项目          ./.agents/skills/ 与 ./.claude/skills/
    python install.py --target <目录>        # 安装到任意自定义技能根目录
    python install.py --auto-build          # 安装后自动探测语料并构建索引
    python install.py --with-data           # 连同 data/（预构建索引）一起复制（仅限自带数据的分发包）

目标目录里已有同名 skill 时会先备份为 <name>.bak-<时间戳>。
仅依赖标准库。
"""
import argparse
import datetime
import json
import os
import shutil
import subprocess
import sys

NAME = "arknights-all-story"
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # install.py 在 scripts/ 内，仓库根是其上一级

# 语料目录候选根（与 ark_lookup.py 保持一致）
SCAN_BASES = [
    r"D:\xiaoshuo",
    r"C:\xiaoshuo",
    os.path.expanduser("~"),
    os.path.expanduser("~/Documents"),
    os.path.expanduser("~/Downloads"),
]
CORPORA = [
    ("剧情", "明日方舟剧情文本", "build_index.py", "--root"),
    ("干员档案", "干员档案", "build_operator_index.py", "--root"),
    ("泰拉大典", "泰拉大典", "build_terra_index.py", "--root"),
]

TARGETS = {
    "dsh": os.path.join(os.path.expanduser("~"), ".agents", "skills"),
    "claude": os.path.join(os.path.expanduser("~"), ".claude", "skills"),
    "codex": os.path.join(os.path.expanduser("~"), ".codex", "skills"),
}


def find_corpus(quiet=False):
    """扫描常见位置，返回 [(名称, 路径, 构建脚本, 参数名), ...]。"""
    found = []
    for label, prefix, script, argname in CORPORA:
        best, best_mtime = None, -1
        for base in SCAN_BASES:
            if not os.path.isdir(base):
                continue
            try:
                for d in os.listdir(base):
                    if not d.startswith(prefix):
                        continue
                    p = os.path.join(base, d)
                    if not os.path.isdir(p):
                        continue
                    mt = os.path.getmtime(p)
                    if mt > best_mtime:
                        best, best_mtime = p, mt
            except OSError:
                pass
        if best:
            found.append((label, best, script, argname))
        elif not quiet:
            print("  [缺] %s：未在常见位置找到以「%s」开头的目录" % (label, prefix))
    return found


def copy_tree(src, dst, exclude_dirs=(), exclude_files=()):
    if not os.path.isdir(dst):
        os.makedirs(dst, exist_ok=True)
    for root, dirs, files in os.walk(src):
        rel = os.path.relpath(root, src)
        if rel == ".":
            rel = ""
        dirs[:] = [d for d in dirs if d not in exclude_dirs]
        for d in dirs:
            os.makedirs(os.path.join(dst, rel, d) if rel else os.path.join(dst, d),
                        exist_ok=True)
        for f in files:
            if f in exclude_files or f.endswith(".pyc"):
                continue
            s = os.path.join(root, f)
            d = os.path.join(dst, rel, f) if rel else os.path.join(dst, f)
            shutil.copy2(s, d)


def install(target_dir, with_data=True):
    """默认完整复制（含 data/ 内置索引与 corpora.zip 语料包），装完即用。"""
    dst = os.path.join(target_dir, NAME)
    if os.path.isdir(dst):
        stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        bak = dst + ".bak-" + stamp
        shutil.move(dst, bak)
        print("已备份旧安装 -> %s" % bak)
    os.makedirs(dst, exist_ok=True)

    # docs/ 必须保留：SKILL.md 引用了 docs/DATA.md
    # corpora/ 是解压产物，不复制（保留 corpora.zip，首次调用自动解压）
    exclude_dirs = ["__pycache__", ".git", "corpora"]
    if not with_data:
        exclude_dirs = exclude_dirs + ["data"]
    copy_tree(HERE, dst, exclude_dirs=exclude_dirs,
              exclude_files=("install.py", ".gitignore"))
    if not with_data:
        for f in ("corpus.json", "operators.json", "terra.json"):
            p = os.path.join(dst, f)
            if os.path.isfile(p):
                os.remove(p)

    n = sum(len(fs) for _, _, fs in os.walk(dst))
    print("已安装到 %s（%d 个文件）" % (dst, n))
    return dst


def auto_build(skill_dir):
    """在【已安装的 skill 目录】里构建索引（不是仓库源目录）。"""
    corpora = find_corpus(quiet=False)
    if not corpora:
        print("\n未探测到语料。请手动构建（把 <目录> 换成你的语料位置）：")
        print_build_help(skill_dir)
        return 1
    print("\n探测到 %d 套语料，开始构建索引（目标：%s）：" % (len(corpora), skill_dir))
    rc = 0
    for label, path, script, argname in corpora:
        print("\n>>> %s：%s" % (label, path))
        p = subprocess.run(
            [sys.executable, os.path.join(skill_dir, "scripts", script),
             argname, path, "--skill", skill_dir],
            capture_output=True, text=True, encoding="utf-8", errors="replace")
        out = ((p.stdout or "") + (p.stderr or "")).strip()
        if out:
            print("\n".join("    " + ln for ln in out.splitlines()[-8:]))
        if p.returncode != 0:
            print("    [%s 构建失败 rc=%s]" % (script, p.returncode))
            rc = p.returncode
        else:
            print("    [%s 完成]" % script)
    print()
    v = subprocess.run([sys.executable, os.path.join(skill_dir, "scripts", "validate_skill.py")])
    return rc or v.returncode


def print_build_help(skill_dir):
    for label, prefix, script, argname in CORPORA:
        print("    python scripts/%s %s <你的%s目录> --skill \"%s\"" % (script, argname, label, skill_dir))
    print('    python scripts/validate_skill.py')


def main():
    ap = argparse.ArgumentParser(description="安装 arknights-all-story skill")
    ap.add_argument("--target", help="dsh / claude / codex / project / 自定义技能根目录")
    ap.add_argument("--minimal", action="store_true",
                    help="只装代码，不带内置索引与语料（需自行构建；默认是完整开箱即用安装）")
    ap.add_argument("--auto-build", action="store_true",
                    help="安装后按本机语料重建索引（更新语料用；默认安装已自带索引与语料）")
    args = ap.parse_args()

    target = args.target
    if not target:
        print("选择安装目标：")
        print("  1) dsh      ~/.agents/skills   （DeepSeek Harness 等，通用 agents 目录）")
        print("  2) claude   ~/.claude/skills   （Claude Code）")
        print("  3) codex    ~/.codex/skills    （Codex CLI）")
        print("  4) project  当前项目的 .agents/skills 与 .claude/skills")
        print("  5) 自定义目录")
        choice = input("序号 [1-5，回车=1]：").strip() or "1"
        target = {"1": "dsh", "2": "claude", "3": "codex", "4": "project"}.get(choice, choice)

    dirs = []
    if target == "project":
        for sub in (".agents/skills", ".claude/skills"):
            dirs.append(os.path.join(os.getcwd(), sub))
    elif target in TARGETS:
        dirs.append(TARGETS[target])
    else:
        dirs.append(os.path.abspath(os.path.expanduser(target)))

    installed = []
    for d in dirs:
        installed.append(install(d, with_data=not args.minimal))
        if args.minimal:
            print("\n提示：--minimal 模式不带索引与语料，需自行构建：")
            print_build_help(installed[-1])

    if args.auto_build:
        sys.exit(auto_build(installed[0]))

    if not args.minimal:
        print("\n装好即可用：直接问「塔露拉和拉普兰德什么关系」「霜星哪一章死的」等。")
        print("内置语料会在首次查询时自动解压（corpora.zip -> corpora/）。")
        print("没有纳入的额外语料更新时，可重跑本命令加 --auto-build。")
    sys.exit(0)


if __name__ == "__main__":
    main()
