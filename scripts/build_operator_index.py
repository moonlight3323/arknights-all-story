# -*- coding: utf-8 -*-
"""解析干员档案语料，生成 operators.json 与 references/06-干员档案索引.md。

用法：
    python build_operator_index.py --root "D:\\xiaoshuo\\干员档案" --skill "<skill目录>"
"""
import argparse
import collections
import datetime
import json
import os
import re
import sys

BASIC_KEYS = ["职业", "星级", "位置", "标签", "特性", "所属国家", "所属组织", "画师", "中文配音"]
ARCHIVE_KEYS = ["代号", "性别", "战斗经验", "出身地", "生日", "种族", "身高",
                "矿石病感染情况", "专精"]
SIX = ["物理强度", "战场机动", "生理耐受", "战术规划", "战斗技巧", "源石技艺适应性"]
BRACKET = re.compile(r"^【(.+?)】(.*)$")
SEC = re.compile(r"^(#{2,3})\s*(.+)$")
NUM = re.compile(r"^(\d+)\s*星?$")


def store_root(root, skill):
    """如果语料在 skill 目录内，则记录相对路径（便于整个 skill 文件夹搬迁）。"""
    try:
        rel = os.path.relpath(root, skill).replace("\\", "/")
        if not rel.startswith(".."):
            return rel
    except ValueError:
        pass
    return root


def norm_section(title):
    """去掉括号里的解锁条件，用于归并同一段落的不同措辞。"""
    return re.sub(r"（[^）]*）\s*$", "", title).strip()


def parse(path, root):
    raw = open(path, encoding="utf-8", errors="replace").read()
    lines = raw.split("\n")
    rel = os.path.relpath(path, root).replace("\\", "/")
    parts = rel.split("/")
    job_dir = parts[0] if len(parts) > 2 else ""
    star_dir = parts[1] if len(parts) > 2 else ""
    e = {"rel": rel, "jobDir": job_dir, "starDir": star_dir,
         "name": os.path.splitext(parts[-1])[0]}

    secs = collections.OrderedDict()
    cur = None
    for ln in lines:
        m = SEC.match(ln)
        if m:
            cur = norm_section(m.group(2))
            secs.setdefault(cur, [])
            continue
        if cur:
            secs[cur].append(ln)

    # ---- 基本信息 ----
    basic = {}
    for ln in secs.get("基本信息", []):
        s = ln.strip()
        if s.startswith("- ") and "：" in s:
            k, v = s[2:].split("：", 1)
            basic[k.strip()] = v.strip()
    e["basic"] = basic
    job_full = basic.get("职业", "")
    if "/" in job_full:
        e["job"], e["branch"] = [x.strip() for x in job_full.split("/", 1)]
    else:
        e["job"], e["branch"] = job_full.strip(), ""
    m = NUM.match(basic.get("星级", "").replace("星", "").strip())
    e["star"] = int(m.group(1)) if m else None
    e["position"] = basic.get("位置", "")
    e["tags"] = [t for t in re.split(r"[\s　]+", basic.get("标签", "")) if t]
    e["trait"] = basic.get("特性", "")
    e["nation"] = basic.get("所属国家", "")
    e["org"] = basic.get("所属组织", "")

    # ---- 基础档案 / 综合体检测试（【】字段，值可能换行）----
    def bracket_block(section_names):
        """在指定段落里抓 【键】值；值为空时吸收后续行直到下一个【】。"""
        out = collections.OrderedDict()
        for sn in section_names:
            for k, lines_ in secs.items():
                if k != sn and not k.startswith(sn):
                    continue
                cur = None
                for ln in lines_:
                    s = ln.strip()
                    if not s:
                        continue
                    m = BRACKET.match(s)
                    if m:
                        cur = m.group(1).strip()
                        out[cur] = m.group(2).strip()
                    elif cur:
                        out[cur] = (out[cur] + " " + s).strip() if out[cur] else s
        return out

    arch = bracket_block(["基础档案"])
    stats = bracket_block(["综合体检测试", "综合性能检测结果"])

    e["archive"] = {k: arch[k] for k in ARCHIVE_KEYS if k in arch}
    e["extra"] = {k: v for k, v in arch.items() if k not in ARCHIVE_KEYS}
    inf = arch.get("矿石病感染情况", "")
    e["infected"] = ("感染" in inf) and ("非感染" not in inf)

    e["stats"] = {k: stats[k] for k in SIX if k in stats}

    # ---- 文本段落 ----
    def block(name):
        for k in secs:
            if k == name or k.startswith(name):
                txt = "\n".join(x for x in secs[k] if x.strip())
                return txt.strip()
        return ""

    e["profile"] = block("客观履历")          # 客观履历（生平概要）
    e["clinical"] = block("临床诊断分析")
    docs = []
    for i in ("一", "二", "三", "四"):
        t = block("档案资料" + i)
        if t:
            docs.append({"title": "档案资料" + i, "text": t})
    e["docs"] = docs
    e["promo"] = block("晋升记录") or block("晋升资料")

    # ---- 语音 / 模组 / 密录（按行扫描，## 进入区块、### 分条）----
    def sub_sections(block_name):
        """返回 {子标题: [内容行]}，只取 ## block_name 下的 ### 条目。"""
        got = collections.OrderedDict()
        in_block = False
        cur = None
        for ln in lines:
            m = SEC.match(ln)
            if m:
                level, title = m.group(1), norm_section(m.group(2))
                if level == "##":
                    in_block = (title == block_name)
                    cur = None
                elif in_block and level == "###":
                    cur = title
                    got.setdefault(cur, [])
                continue
            if in_block and cur:
                s = ln.strip()
                if s:
                    got[cur].append(s)
        return got

    v = sub_sections("语音记录")
    e["voice"] = {k: " ".join(x).strip() for k, x in v.items() if x}
    e["hasVoice"] = bool(e["voice"])
    mods = sub_sections("模组")
    e["modules"] = list(mods.keys())
    e["hasModule"] = bool(mods)
    e["records"] = [k for k in secs if k.startswith("干员密录")]
    e["chars"] = len(re.sub(r"\s", "", raw))
    e["lines"] = len([x for x in lines if x.strip()])
    return e


def one_liner(profile, limit=52):
    if not profile:
        return ""
    first = re.split(r"[。！？\n]", profile.strip())[0]
    return (first[:limit] + "…") if len(first) > limit else first


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--skill", required=True)
    args = ap.parse_args()
    root = os.path.abspath(args.root)
    skill = os.path.abspath(args.skill)
    if not os.path.isdir(root):
        print("FAIL 干员档案目录不存在: %s" % root)
        return 1

    files = sorted(os.path.join(dp, f) for dp, _, fs in os.walk(root) for f in fs if f.endswith(".txt"))
    ops = [parse(p, root) for p in files]
    print("解析 %d 名干员，共 %d 字" % (len(ops), sum(o["chars"] for o in ops)))

    os.makedirs(os.path.join(skill, "data"), exist_ok=True)
    os.makedirs(os.path.join(skill, "references"), exist_ok=True)
    with open(os.path.join(skill, "data", "operators.json"), "w", encoding="utf-8") as f:
        json.dump(ops, f, ensure_ascii=False)
    with open(os.path.join(skill, "operators.json"), "w", encoding="utf-8") as f:
        json.dump({"root": store_root(root, skill), "count": len(ops),
                   "chars": sum(o["chars"] for o in ops),
                   "built": datetime.datetime.now().isoformat(timespec="seconds")},
                  f, ensure_ascii=False, indent=1)

    # ---------- 实体名词典（供 --exact 整词匹配）----------
    lex = set()
    for o in ops:
        if len(o["name"]) >= 2:
            lex.add(o["name"])
        for k in ("出身地", "种族"):
            v = o["archive"].get(k, "")
            if v and v != "未公开" and len(v) >= 2:
                lex.add(v)
        n = o["nation"] or o["org"]
        if n and len(n) >= 2:
            lex.add(n)
    with open(os.path.join(skill, "data", "lex_ops.json"), "w", encoding="utf-8") as f:
        json.dump(sorted(lex), f, ensure_ascii=False)
    print("实体词典（干员）：%d 个词条" % len(lex))

    # ---------- 06 干员档案索引 ----------
    by_job = collections.OrderedDict()
    for o in ops:
        by_job.setdefault(o["job"] or "未分类", []).append(o)
    out = ["# 干员档案索引（%d 名）\n" % len(ops),
           "> 按职业分组、星级降序。查询单个干员：`python scripts/ark_lookup.py op \"<代号>\"`。",
           "> 筛选：`ops --job 近卫 --star 6`、`ops --nation 乌萨斯`、`ops --race 德拉克`、`ops --infected 是`。\n"]
    for job, es in by_job.items():
        es.sort(key=lambda o: (-(o["star"] or 0), o["name"]))
        out.append("## %s（%d 名）\n" % (job, len(es)))
        out.append("| 星级 | 代号 | 分支 | 出身地 | 种族 | 生日 | 感染 | 履历首句 |")
        out.append("|---:|---|---|---|---|---|---|---|")
        for o in es:
            a = o["archive"]
            out.append("| %s | %s | %s | %s | %s | %s | %s | %s |" % (
                o["star"] or "-", o["name"], o["branch"] or "-",
                a.get("出身地", "-"), a.get("种族", "-"), a.get("生日", "-"),
                "感染" if o["infected"] else "非感染",
                one_liner(o["profile"]).replace("|", "／")))
        out.append("")
    open(os.path.join(skill, "references", "06-干员档案索引.md"), "w", encoding="utf-8").write("\n".join(out))

    # ---------- 07 干员统计速查 ----------
    c_star = collections.Counter(o["star"] for o in ops)
    c_nation = collections.Counter(o["nation"] for o in ops if o["nation"])
    c_race = collections.Counter(o["archive"].get("种族", "") for o in ops if o["archive"].get("种族"))
    c_tag = collections.Counter(t for o in ops for t in o["tags"])
    out = ["# 干员统计速查\n",
           "> 用于按条件反查（例如「我想找乌萨斯的 6 星近卫」）。\n",
           "## 星级分布\n"]
    for s, c in sorted(c_star.items(), key=lambda kv: -(kv[0] or 0)):
        out.append("- %s 星：%d 名" % (s, c))
    out.append("\n## 所属国家/组织（Top 40）\n")
    for k, c in c_nation.most_common(40):
        out.append("- %s：%d" % (k, c))
    out.append("\n## 种族（Top 40）\n")
    for k, c in c_race.most_common(40):
        out.append("- %s：%d" % (k, c))
    out.append("\n## 标签（Top 40）\n")
    for k, c in c_tag.most_common(40):
        out.append("- %s：%d" % (k, c))
    open(os.path.join(skill, "references", "07-干员统计速查.md"), "w", encoding="utf-8").write("\n".join(out))

    for fn in ("06-干员档案索引.md", "07-干员统计速查.md"):
        p = os.path.join(skill, "references", fn)
        print("  %-26s %6.1f KB" % (fn, os.path.getsize(p) / 1024))
    print("operators.json %.1f KB" % (os.path.getsize(os.path.join(skill, "data", "operators.json")) / 1024))
    return 0


if __name__ == "__main__":
    sys.exit(main())