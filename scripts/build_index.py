# -*- coding: utf-8 -*-
"""扫描明日方舟剧情文本语料，生成 catalog.json 与 references/ 下的索引文档。

用法：
    python build_index.py --root "D:\\xiaoshuo\\明日方舟剧情文本-更新至昨日海" --skill "<skill目录>"

语料更新后重跑一次即可刷新全部索引。
"""
import argparse
import json
import os
import re
import sys
import collections

HDR = re.compile(r"^#\s*(来源|抓取)\s*(.*)$")
HDR_PATH = re.compile(r"^#\s*(\S+?)\s*/\s*(.+)$")
# 兼容两种语料台词格式：
#   新：阿米娅：台词      （全角冒号）
#   旧："阿米娅"：台词     （半角冒号 + 引号）
SPEECH = re.compile(
    r'^(?:"([^"\n]{1,26})"|“([^”\n]{1,26})”|([^：:【】"“\n]{1,26}))\s*[：:]\s*(.*)$')
META_NAME = re.compile(r"^(【.*?】|\[.*?\]|—+$|…+$|·+$)")
META = re.compile(r"^(【选项】|【分支】|【.*?】)")
SCENE = re.compile(r"^—\s*(.+?)\s*—$")
LOC = re.compile(r"^(.{2,30}?(?:地区|城内|号|站|塔|舰|村|谷|城|区|带|原|海|林|山)[，,].*)$")


def store_root(root, skill):
    """如果语料在 skill 目录内，则记录相对路径（便于整个 skill 文件夹搬迁）。"""
    try:
        rel = os.path.relpath(root, skill).replace("\\", "/")
        if not rel.startswith(".."):
            return rel
    except ValueError:
        pass
    return root


def parse_speech(line):
    """返回 (说话人, 台词)；非台词行或元信息行返回 None。"""
    s = line.strip()
    if not s or s.startswith("#"):
        return None
    m = SPEECH.match(s)
    if not m:
        return None
    name = (m.group(1) or m.group(2) or m.group(3) or "").strip()
    text = (m.group(4) or "").strip()
    if not name or META_NAME.match(name):
        return None
    return name, text


def code_of(base, disp):
    """关卡代号：优先文件名括号；旧语料无括号时从标题推断。"""
    m = re.search(r"\(([^()]+)\)", base)
    if m:
        return m.group(1).replace("_", "/")
    m = re.match(r"^([A-Za-z0-9]+(?:[-–][A-Za-z0-9]+)*(?:·[A-Za-z0-9]+)?)", disp)
    return m.group(1) if m else ""

# 主线/活动的自然顺序由目录名前缀编号决定
NUM = re.compile(r"^(\d+)\s+(.*)$")


def split_num(name):
    m = NUM.match(name)
    return (int(m.group(1)), m.group(2)) if m else (9999, name)


def parse_file(path, root):
    raw = open(path, encoding="utf-8", errors="replace").read()
    lines = raw.split("\n")
    rel = os.path.relpath(path, root).replace("\\", "/")
    parts = rel.split("/")
    group = parts[0] if len(parts) > 1 else "根目录"          # 主线 / 活动
    sub = parts[1] if len(parts) > 2 else ""                   # 01 黑暗时代·上 / 05 支线
    leaf = parts[2] if len(parts) > 3 else sub                  # 26 孤星
    title = os.path.splitext(os.path.basename(path))[0]
    # 去掉 001 前缀
    m = re.match(r"^\d+\s+(.*)$", title)
    disp = m.group(1) if m else title
    code = code_of(os.path.splitext(os.path.basename(path))[0], disp)
    src = grab = ""
    speakers = collections.Counter()
    scenes = []
    nlines = 0
    for ln in lines:
        s = ln.strip()
        if not s:
            continue
        if s.startswith("#"):
            hm = HDR.match(s)
            if hm:
                if hm.group(1) == "来源":
                    src = hm.group(2).strip()
                else:
                    grab = hm.group(2).strip()
            continue
        nlines += 1
        sp = parse_speech(s)
        if sp:
            speakers[sp[0]] += 1
            continue
        sc = SCENE.match(s)
        if sc:
            scenes.append(sc.group(1))
    chars = len(re.sub(r"\s", "", "\n".join(l for l in lines if not l.startswith("#"))))
    return {
        "rel": rel, "group": group, "chapter": sub, "arc": leaf, "file": disp,
        "code": code, "src": src, "grab": grab, "chars": chars, "lines": nlines,
        "speakers": speakers.most_common(12), "nspeaker": len(speakers),
        "scenes": scenes[:20],
    }


def arc_sort_key(a):
    return (a["group"] != "主线", a["group"], a["chapter"], a["arc"], a["file"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--skill", required=True)
    args = ap.parse_args()
    root = os.path.abspath(args.root)
    skill = os.path.abspath(args.skill)
    if not os.path.isdir(root):
        print("FAIL 语料目录不存在: %s" % root)
        return 1

    files = sorted(
        os.path.join(dp, f) for dp, _, fs in os.walk(root) for f in fs if f.endswith(".txt")
    )
    entries = [parse_file(p, root) for p in files]
    print("解析 %d 个文本，共 %d 字" % (len(entries), sum(e["chars"] for e in entries)))

    os.makedirs(os.path.join(skill, "data"), exist_ok=True)
    os.makedirs(os.path.join(skill, "references"), exist_ok=True)    # 从目录名解析版本，如 "明日方舟剧情文本-更新至星星不愿入睡" -> "星星不愿入睡"
    base = os.path.basename(root.rstrip("\\/"))
    m = re.search(r"[—-]更新至(.+)$", base)
    version = m.group(1) if m else base
    with open(os.path.join(skill, "corpus.json"), "w", encoding="utf-8") as f:
        json.dump({"root": store_root(root, skill), "version": version, "files": len(entries),
                   "chars": sum(e["chars"] for e in entries),
                   "built": __import__("datetime").datetime.now().isoformat(timespec="seconds")},
                  f, ensure_ascii=False, indent=1)
    print("版本：%s ｜ %d 文件 ｜ %d 字" % (version, len(entries), sum(e["chars"] for e in entries)))
    with open(os.path.join(skill, "data", "catalog.json"), "w", encoding="utf-8") as f:
        json.dump(entries, f, ensure_ascii=False)

    # ---------- 实体名词典（供 --exact 整词匹配排除误命中）----------
    lex = set()
    for e in entries:
        for s, _ in e.get("speakers", []):
            s = s.strip().strip("“”\"'？?!")
            if len(s) >= 2 and not s.startswith("？"):
                lex.add(s)
        lex.add(e.get("arc", "").strip())
        lex.add(e.get("chapter", "").strip())
    lex.discard("")
    with open(os.path.join(skill, "data", "lex_story.json"), "w", encoding="utf-8") as f:
        json.dump(sorted(lex), f, ensure_ascii=False)
    print("实体词典（剧情）：%d 个词条" % len(lex))

    # ---------- 章节聚合 ----------
    arcs = collections.OrderedDict()
    for e in sorted(entries, key=arc_sort_key):
        key = (e["group"], e["chapter"], e["arc"])
        arcs.setdefault(key, []).append(e)

    # ---------- 01 主线时间线 ----------
    out = ["# 主线时间线（18 章，按剧情推进顺序）\n",
           "> 每章给出：文件数 / 总字数 / 关卡代号区间 / 主要出场角色 / 首末文件。",
           "> 定位到某章后，用 `python scripts/ark_lookup.py toc \"<章名>\"` 拿完整文件清单。\n"]
    for (g, ch, leaf), es in arcs.items():
        if g != "主线":
            continue
        sp = collections.Counter()
        for e in es:
            for s, c in e["speakers"]:
                sp[s] += c
        codes = [e["code"] for e in es if e["code"]]
        out.append("## %s" % leaf)
        out.append("")
        out.append("- 文件 %d 个，约 %s 字" % (len(es), format(sum(e["chars"] for e in es), ",")))
        out.append("- 路径 `主线/%s/`" % leaf)
        out.append("- 关卡代号：%s … %s（共 %d 段）" % (codes[0] if codes else "-", codes[-1] if codes else "-", len(codes)))
        out.append("- 主要出场：%s" % "、".join("%s(%d)" % (s, c) for s, c in sp.most_common(14)))
        out.append("- 起：`%s`" % es[0]["file"])
        out.append("- 结：`%s`" % es[-1]["file"])
        out.append("")
    open(os.path.join(skill, "references", "01-主线时间线.md"), "w", encoding="utf-8").write("\n".join(out))

    # ---------- 02 活动与支线索引 ----------
    out = ["# 活动 / 支线 / 集成战略 索引\n",
           "> 目录编号≈实装先后顺序。`活动/05 支线` 是绝大多数独立大活动的正文所在，",
           "> 每个支线活动通常 17~24 个文件、15~50 万字级剧情量。\n"]
    cur = None
    for (g, ch, leaf), es in arcs.items():
        if g == "主线":
            continue
        if ch != cur:
            cur = ch
            out.append("\n## %s/%s\n" % (g, ch))
        sp = collections.Counter()
        for e in es:
            for s, c in e["speakers"]:
                sp[s] += c
        codes = sorted({re.match(r"^([A-Za-z0-9]+)", e["code"]).group(1)
                        for e in es if e["code"] and re.match(r"^([A-Za-z0-9]+)", e["code"])})
        out.append("### %s" % leaf)
        out.append("")
        out.append("| 项 | 值 |")
        out.append("|---|---|")
        out.append("| 路径 | `活动/%s/%s` |" % (ch, leaf))
        out.append("| 文件/字数 | %d 个 / %s 字 |" % (len(es), format(sum(e["chars"] for e in es), ",")))
        out.append("| 代号前缀 | %s |" % (" ".join("`%s-`" % c for c in codes[:10]) or "-"))
        out.append("| 主要出场 | %s |" % ("、".join("%s(%d)" % (s, c) for s, c in sp.most_common(12)) or "-"))
        out.append("| 首文件 | `%s` |" % es[0]["file"])
        out.append("")
    open(os.path.join(skill, "references", "02-活动与支线索引.md"), "w", encoding="utf-8").write("\n".join(out))

    # ---------- 03 角色索引 ----------
    who = collections.defaultdict(lambda: {"n": 0, "arcs": collections.Counter(), "files": []})
    for e in entries:
        for s, c in e["speakers"]:
            w = who[s]
            w["n"] += c
            w["arcs"]["%s/%s" % (e["group"], e["arc"] or e["chapter"])] += c
            if len(w["files"]) < 6:
                w["files"].append(e["rel"])
    out = ["# 角色出场索引（台词行数 Top 200）\n",
           "> 说明：统计的是**台词行数**，且只取每个文件的前 12 名说话人，属粗粒度定位用。",
           "> 精确查某角色全部台词：`python scripts/ark_lookup.py who \"<角色名>\"`。\n",
           "| 角色 | 台词行数 | 主要登场（前 8 个篇章） |",
           "|---|---:|---|"]
    for name, w in sorted(who.items(), key=lambda kv: -kv[1]["n"])[:200]:
        arcs_s = "、".join(a for a, _ in w["arcs"].most_common(8))
        out.append("| %s | %d | %s |" % (name, w["n"], arcs_s))
    open(os.path.join(skill, "references", "03-角色索引.md"), "w", encoding="utf-8").write("\n".join(out))

    # ---------- 04 全文件清单 ----------
    out = ["# 全文件清单（%d 个文本）\n" % len(entries),
           "> 按 主线 → 活动 分组、目录编号排序。路径可直接喂给 `ark_lookup.py show`。\n",
           "| # | 篇章 | 文件 | 代号 | 字数 |",
           "|---:|---|---|---|---:|"]
    for i, e in enumerate(sorted(entries, key=arc_sort_key), 1):
        out.append("| %d | %s | %s | %s | %s |" % (
            i, (e["arc"] or e["chapter"]), e["file"], e["code"], format(e["chars"], ",")))
    open(os.path.join(skill, "references", "04-全文件清单.md"), "w", encoding="utf-8").write("\n".join(out))

    for fn in ("01-主线时间线.md", "02-活动与支线索引.md", "03-角色索引.md", "04-全文件清单.md"):
        p = os.path.join(skill, "references", fn)
        print("  %-26s %6.1f KB" % (fn, os.path.getsize(p) / 1024))
    print("catalog.json %.1f KB" % (os.path.getsize(os.path.join(skill, "data", "catalog.json")) / 1024))
    return 0


if __name__ == "__main__":
    sys.exit(main())
