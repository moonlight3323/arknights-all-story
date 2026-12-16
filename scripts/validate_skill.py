# -*- coding: utf-8 -*-
"""校验 arknights-all-story skill 的结构、两套索引一致性与查询器可用性。

用法：python validate_skill.py
语料更新后跑一次，可确认索引没有腐坏。
"""
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
PY = sys.executable

REQUIRED_REFS = [
    "01-主线时间线.md",
    "02-活动与支线索引.md",
    "03-角色索引.md",
    "04-全文件清单.md",
    "05-剧情脉络速览.md",
    "06-干员档案索引.md",
    "07-干员统计速查.md",
    "08-泰拉年表速览.md",
    "09-泰拉大典条目索引.md",
]
REQUIRED_SCRIPTS = ["ark_lookup.py", "build_index.py", "build_operator_index.py",
                    "build_terra_index.py", "skeleton.py"]
REQUIRED_DATA = ["data/catalog.json", "data/operators.json", "data/terra.json",
                 "data/chronology.json", "data/lex_story.json", "data/lex_ops.json",
                 "data/lex_terra.json", "corpus.json", "operators.json", "terra.json"]
NAME_RE = re.compile(r"^[a-z0-9-]{1,64}$")

errors, warnings = [], []


def check_structure():
    p = os.path.join(SKILL, "SKILL.md")
    if not os.path.isfile(p):
        errors.append("缺少 SKILL.md")
        return
    text = open(p, encoding="utf-8").read()
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    if not m:
        errors.append("SKILL.md frontmatter 边界不合法")
        return
    fm = m.group(1)
    name = (re.search(r"^name:\s*(.+)$", fm, re.M) or [None, ""])[1].strip()
    desc = (re.search(r"^description:\s*(.+)$", fm, re.M) or [None, ""])[1].strip()
    if not NAME_RE.fullmatch(name):
        errors.append("name 不合法（必须小写字母/数字/连字符）：%r" % name)
    if not desc:
        errors.append("description 为空")
    elif len(desc) > 1024:
        errors.append("description 过长 %d 字符" % len(desc))
    if "<" in desc or ">" in desc:
        errors.append("description 含尖括号")
    print("name: %s ｜ description %d 字符" % (name, len(desc)))

    for r in REQUIRED_REFS:
        if not os.path.isfile(os.path.join(SKILL, "references", r)):
            errors.append("缺少 references/%s" % r)
        elif r not in text:
            warnings.append("SKILL.md 未提到 references/%s" % r)
    for s in REQUIRED_SCRIPTS:
        if not os.path.isfile(os.path.join(HERE, s)):
            errors.append("缺少 scripts/%s" % s)
    for d in REQUIRED_DATA:
        if not os.path.isfile(os.path.join(SKILL, d)):
            errors.append("缺少 %s（先跑对应的 build 脚本）" % d)


def resolve_roots():
    """用与查询器相同的优先级解析语料目录（内置 > 记录 > 扫描）。"""
    sys.path.insert(0, HERE)
    try:
        import ark_lookup as A
        return (A.find_root(), A.find_op_root(), A.find_terra_root())
    except SystemExit:
        return (None, None, None)
    except Exception as e:  # noqa: BLE001
        errors.append("解析语料目录失败：%s" % e)
        return (None, None, None)


def count_txt(root):
    n = 0
    for dp, _, fs in os.walk(root):
        n += sum(1 for f in fs if f.endswith(".txt"))
    return n


def check_corpus():
    p = os.path.join(SKILL, "corpus.json")
    ok = True
    if not os.path.isfile(p):
        errors.append("缺少 corpus.json")
        return
    meta = json.load(open(p, encoding="utf-8"))
    sroot, oroot, troot = resolve_roots()
    root = sroot or meta.get("root", "")
    print("剧情版本: %s ｜ 记录 %d 文件 / %d 字" % (meta.get("version"), meta.get("files", 0), meta.get("chars", 0)))
    if not os.path.isdir(root):
        errors.append("剧情目录不存在：%s（换版本后重跑 build_index.py）" % root)
        ok = False
    else:
        actual = count_txt(root)
        if actual != meta.get("files"):
            errors.append("剧情索引过期：记 %d，实际 %d" % (meta.get("files"), actual))
            ok = False
        else:
            print("  剧情文件数一致 ✔ %d" % actual)
    cat = os.path.join(SKILL, "data", "catalog.json")
    if os.path.isfile(cat) and os.path.isdir(root):
        n = len(json.load(open(cat, encoding="utf-8")))
        if n != count_txt(root):
            errors.append("catalog.json 条目 %d ≠ 实际 %d" % (n, count_txt(root)))
        else:
            print("  catalog 条目一致 ✔ %d" % n)

    q = os.path.join(SKILL, "operators.json")
    if not os.path.isfile(q):
        errors.append("缺少 operators.json")
        return
    meta = json.load(open(q, encoding="utf-8"))
    oroot = oroot or meta.get("root", "")
    print("干员档案: 记录 %d 名 / %d 字" % (meta.get("count", 0), meta.get("chars", 0)))
    if not os.path.isdir(oroot):
        errors.append("干员档案目录不存在：%s" % oroot)
        return
    actual = count_txt(oroot)
    if actual != meta.get("count"):
        errors.append("干员索引过期：记 %d，实际 %d（重跑 build_operator_index.py）"
                      % (meta.get("count"), actual))
    else:
        print("  干员文件数一致 ✔ %d" % actual)
    ops = os.path.join(SKILL, "data", "operators.json")
    if os.path.isfile(ops):
        n = len(json.load(open(ops, encoding="utf-8")))
        if n != actual:
            errors.append("data/operators.json 条目 %d ≠ 实际 %d" % (n, actual))
        else:
            print("  operators 条目一致 ✔ %d" % n)

    # ---- 泰拉大典 ----
    t = os.path.join(SKILL, "terra.json")
    if not os.path.isfile(t):
        errors.append("缺少 terra.json")
        return
    meta = json.load(open(t, encoding="utf-8"))
    troot = troot or meta.get("root", "")
    print("泰拉大典: 记录 %d 条 / %d 事件 / %d 字" % (
        meta.get("count", 0), meta.get("events", 0), meta.get("chars", 0)))
    if not os.path.isdir(troot):
        errors.append("泰拉大典目录不存在：%s" % troot)
        return
    actual = count_txt(troot)
    if actual != meta.get("count"):
        errors.append("大典索引过期：记 %d，实际 %d（重跑 build_terra_index.py）"
                      % (meta.get("count"), actual))
    else:
        print("  大典文件数一致 ✔ %d" % actual)
    tp = os.path.join(SKILL, "data", "terra.json")
    cp = os.path.join(SKILL, "data", "chronology.json")
    if os.path.isfile(tp):
        n = len(json.load(open(tp, encoding="utf-8")))
        if n != actual:
            errors.append("data/terra.json 条目 %d ≠ 实际 %d" % (n, actual))
        else:
            print("  terra 条目一致 ✔ %d" % n)
    if os.path.isfile(cp):
        ev = len(json.load(open(cp, encoding="utf-8")))
        if ev != meta.get("events"):
            errors.append("chronology.json 事件 %d ≠ 记录 %d" % (ev, meta.get("events")))
        else:
            print("  chronology 事件一致 ✔ %d" % ev)


def run(args):
    p = subprocess.run([PY, os.path.join(HERE, "ark_lookup.py")] + args,
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def check_smoke():
    cases = [
        (["arcs"], "篇章"),
        (["toc", "怒号光明"], "文件"),
        (["show", "怒号光明 END8-1", "--max-lines", "3"], "END8-1"),
        (["search", "塔露拉", "--limit", "2"], "命中"),
        (["who", "特蕾西娅", "--quotes", "1"], "台词"),
        (["head", "局部坏死", "1"], "==="),
        (["op", "塔露拉"], "乌萨斯"),
        (["ops", "--job", "近卫", "--star", "6"], "符合条件"),
        (["opsearch", "巴别塔", "--limit-ops", "2"], "命中干员"),
        (["wikis", "--cat", "地理", "--limit", "3"], "匹配"),
        (["wiki", "乌萨斯", "--section", "历史", "--max-lines", "3"], "地理/乌萨斯"),
        (["wikisearch", "源石", "--limit-entries", "1"], "命中条目"),
        (["timeline", "巴别塔", "--limit", "2"], "泰拉年表命中"),
        (["timeline", "多利", "--limit", "3"], "泰拉年表命中"),
    ]
    for args, kw in cases:
        code, out = run(args)
        ok = code in (0,) and kw in out
        print("  %-40s %s" % (" ".join(args[:2])[:40], "OK" if ok else "FAIL"))
        if not ok:
            errors.append("命令失败: %s (code=%s)" % (" ".join(args), code))
            if out.strip():
                print("     " + out.strip().splitlines()[0][:150])


def check_exact_matching():
    """回归测试：整词匹配不得把「多利」误命中进「维多利亚」条目。"""
    code, out = run(["timeline", "多利", "--limit", "30"])
    if code != 0:
        errors.append("timeline 多利 失败 (code=%s)" % code)
        return
    if "维多利亚" in out:
        errors.append("整词匹配回归失败：timeline 多利 仍误命中「维多利亚」条目")
    else:
        print("  整词匹配回归 ✔ timeline 多利 无维多利亚误命中")


def main():
    print("== 结构 ==");          check_structure()
    print("== 语料一致性 ==");     check_corpus()
    print("== 查询器冒烟测试 ==");  check_smoke()
    print("== 整词匹配回归 ==");   check_exact_matching()
    print()
    for w in warnings:
        print("WARN: %s" % w)
    for e in errors:
        print("FAIL: %s" % e)
    if errors:
        print("\n校验未通过：%d 项错误" % len(errors))
        return 1
    print("校验通过 ✔（%d warning）" % len(warnings))
    return 0


if __name__ == "__main__":
    sys.exit(main())