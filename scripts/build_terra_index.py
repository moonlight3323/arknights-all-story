# -*- coding: utf-8 -*-
"""解析泰拉大典语料，生成 terra.json / chronology.json 与两份索引。

泰拉大典是 PRTS wiki 的抓取稿（表格被压平成 `|` 行），因此这里只做"可稳定解析"的字段抽取，
其余内容保留原文，交给 ark_lookup.py 的 wiki / wikisearch 按需检索。

用法：
    python build_terra_index.py --root "D:\\xiaoshuo\\泰拉大典" --skill "<skill目录>"
"""
import argparse
import collections
import datetime
import json
import os
import re
import sys

H2 = re.compile(r"^##\s+(.+)$")
H3 = re.compile(r"^###\s+(.+)$")
H4 = re.compile(r"^####\s+(.+)$")
STAR = re.compile(r"^[-*]\s+(.*)$")
SRC = re.compile(r"^出处[:：]\s*(.*)$")
CAT = re.compile(r"^(\d+)\s+(.+)$")


def store_root(root, skill):
    """如果语料在 skill 目录内，则记录相对路径（便于整个 skill 文件夹搬迁）。"""
    try:
        rel = os.path.relpath(root, skill).replace("\\", "/")
        if not rel.startswith(".."):
            return rel
    except ValueError:
        pass
    return root


def parse_operator(lines):
    """从角色条目抽取 真名/外文代号/简介/基础档案/六维。"""
    out = {}
    n = len(lines)
    for i, ln in enumerate(lines):
        s = ln.strip()
        if s in ("真名", "外文代号", "真名原文", "代号") and "真名" in s + "外文代号":
            # 取紧随其后第一个非空行
            for j in range(i + 1, min(i + 4, n)):
                v = lines[j].strip()
                if v:
                    if s == "真名":
                        out["realName"] = v
                    elif s == "外文代号":
                        out["foreignCode"] = v
                    elif s == "真名原文":
                        out["realNameRaw"] = v
                    break
        if s == "基础档案":
            for j in range(i + 1, min(i + 4, n)):
                row = lines[j].strip()
                if "|" in row:
                    keys = [x.strip() for x in row.split("|")]
                    vals = ""
                    if j + 1 < n:
                        vals = lines[j + 1].strip()
                    if "|" in vals:
                        vv = [x.strip() for x in vals.split("|")]
                        for k, v in zip(keys, vv):
                            if k:
                                out.setdefault("basic", {})[k] = v
                    break
    return out


def parse_chronology(path):
    """解析泰拉年表：## 纪元 / #### 时期 / - 事件 + 出处。"""
    lines = open(path, encoding="utf-8", errors="replace").read().split("\n")
    entries = []
    era = period = ""
    cur = None
    for ln in lines:
        s = ln.rstrip()
        if s.startswith("# ") and not s.startswith("## "):
            continue
        m2 = re.match(r"^##\s+(.+)$", s)
        m4 = re.match(r"^####\s+(.+)$", s)
        if m2:
            era = m2.group(1).strip()
            period = ""
            cur = None
            continue
        if m4:
            period = m4.group(1).strip()
            cur = None
            continue
        ms = SRC.match(s.strip())
        if ms and cur is not None:
            cur["sources"].append(ms.group(1).strip())
            continue
        mstar = STAR.match(s.strip())
        if mstar and cur is not None or (mstar and era):
            cur = {"era": era, "period": period, "text": mstar.group(1).strip(), "sources": []}
            entries.append(cur)
            continue
        if cur is not None and s.strip():
            cur["text"] += " " + s.strip()
    return entries


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--skill", required=True)
    args = ap.parse_args()
    root = os.path.abspath(args.root)
    skill = os.path.abspath(args.skill)
    if not os.path.isdir(root):
        print("FAIL 泰拉大典目录不存在: %s" % root)
        return 1

    files = sorted(os.path.join(dp, f) for dp, _, fs in os.walk(root) for f in fs if f.endswith(".txt"))
    items = []
    for p in files:
        rel = os.path.relpath(p, root).replace("\\", "/")
        parts = rel.split("/")
        cat = parts[0] if len(parts) > 1 else ""
        name = os.path.splitext(parts[-1])[0]
        raw = open(p, encoding="utf-8", errors="replace").read()
        lines = raw.split("\n")
        heads = []
        for ln in lines:
            m = H3.match(ln.strip()) or H2.match(ln.strip())
            if m:
                heads.append(m.group(1).strip())
        cm = CAT.match(cat)
        e = {
            "rel": rel, "cat": cm.group(2) if cm else cat, "catNo": int(cm.group(1)) if cm else 99,
            "name": name, "chars": len(re.sub(r"\s", "", raw)),
            "lines": len([x for x in lines if x.strip()]),
            "heads": heads[:40],
            "isTimeline": name.startswith("泰拉年表"),
        }
        if e["cat"] == "角色":
            e.update(parse_operator(lines))
        items.append(e)
    print("解析 %d 个条目，共 %d 字" % (len(items), sum(i["chars"] for i in items)))

    # ---------- 年表 ----------
    tl_path = os.path.join(root, "泰拉年表.txt")
    chrono = []
    if os.path.isfile(tl_path):
        chrono = parse_chronology(tl_path)
        for c in chrono:
            c["text"] = re.sub(r"\s+", " ", c["text"]).strip()
        print("年表：%d 个事件（%d 个时期）" % (
            len(chrono), len({(c["era"], c["period"]) for c in chrono})))

    os.makedirs(os.path.join(skill, "data"), exist_ok=True)
    os.makedirs(os.path.join(skill, "references"), exist_ok=True)
    with open(os.path.join(skill, "data", "terra.json"), "w", encoding="utf-8") as f:
        json.dump(items, f, ensure_ascii=False)
    with open(os.path.join(skill, "data", "chronology.json"), "w", encoding="utf-8") as f:
        json.dump(chrono, f, ensure_ascii=False)
    with open(os.path.join(skill, "terra.json"), "w", encoding="utf-8") as f:
        json.dump({"root": store_root(root, skill), "count": len(items),
                   "chars": sum(i["chars"] for i in items),
                   "events": len(chrono),
                   "built": datetime.datetime.now().isoformat(timespec="seconds")},
                  f, ensure_ascii=False, indent=1)

    # ---------- 实体名词典（供 --exact 整词匹配；大典含各国/组织/角色名）----------
    lex = set()
    for i in items:
        if len(i["name"]) >= 2 and i["name"] != "其他":
            lex.add(i["name"])
    # 年表出处里的冒号前段是活动/章节名，也纳入
    for c in chrono:
        for s in c["sources"]:
            head = re.split(r"[:：]", s)[0].strip()
            for part in re.split(r"[、，,]", head):
                part = part.strip()
                if 2 <= len(part) <= 12 and "第" not in part[:2]:
                    lex.add(part)
    with open(os.path.join(skill, "data", "lex_terra.json"), "w", encoding="utf-8") as f:
        json.dump(sorted(lex), f, ensure_ascii=False)
    print("实体词典（大典）：%d 个词条" % len(lex))

    # ---------- 08 年表速览 ----------
    out = ["# 泰拉年表速览（%d 个事件 / %d 个时期）\n" % (
        len(chrono), len({(c["era"], c["period"]) for c in chrono})),
        "> 这是**唯一带官方纪年的时间坐标**，每条都附出处（章节/干员档案/模组）。",
        "> 完整检索：`python scripts/ark_lookup.py timeline <关键词>`。\n"]
    cur_era = cur_period = None
    for c in chrono:
        if c["era"] != cur_era:
            cur_era = c["era"]
            out.append("\n## %s\n" % cur_era)
            cur_period = None
        if c["period"] != cur_period:
            cur_period = c["period"]
            out.append("\n### %s\n" % (cur_period or "（未标时期）"))
        txt = c["text"]
        if len(txt) > 110:
            txt = txt[:110] + "…"
        out.append("- %s%s" % (txt, "  〔出处×%d〕" % len(c["sources"]) if c["sources"] else ""))
    open(os.path.join(skill, "references", "08-泰拉年表速览.md"), "w", encoding="utf-8").write("\n".join(out))

    # ---------- 09 条目索引 ----------
    by_cat = collections.OrderedDict()
    for i in sorted(items, key=lambda x: (x["catNo"], x["name"])):
        by_cat.setdefault("%s %s" % (("%02d" % i["catNo"]), i["cat"]), []).append(i)
    out = ["# 泰拉大典条目索引（%d 条）\n" % len(items),
           "> 世界观设定层：地理、组织、角色、生物、道具、系统、百科。",
           "> 读取：`python scripts/ark_lookup.py wiki \"<条目>\"`；检索：`wikisearch <词>`。\n"]
    for cat, es in by_cat.items():
        out.append("\n## %s（%d 条）\n" % (cat, len(es)))
        out.append("| 条目 | 字数 | 主要小节 |")
        out.append("|---|---:|---|")
        for i in es:
            hs = "、".join(i["heads"][:6]) if i["heads"] else "-"
            out.append("| %s | %s | %s |" % (i["name"], format(i["chars"], ","), hs[:70]))
    open(os.path.join(skill, "references", "09-泰拉大典条目索引.md"), "w", encoding="utf-8").write("\n".join(out))

    for fn in ("08-泰拉年表速览.md", "09-泰拉大典条目索引.md"):
        p = os.path.join(skill, "references", fn)
        print("  %-28s %6.1f KB" % (fn, os.path.getsize(p) / 1024))
    print("terra.json %.1f KB ｜ chronology.json %.1f KB" % (
        os.path.getsize(os.path.join(skill, "data", "terra.json")) / 1024,
        os.path.getsize(os.path.join(skill, "data", "chronology.json")) / 1024))
    return 0


if __name__ == "__main__":
    sys.exit(main())