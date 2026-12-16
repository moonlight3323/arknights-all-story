# -*- coding: utf-8 -*-
"""明日方舟资料查询器（剧情文本 + 干员档案）。

两类语料，各自自动发现目录：
  剧情：<base>/明日方舟剧情文本-更新至<版本>     环境变量 ARK_LORE_ROOT
  档案：<base>/干员档案                       环境变量 ARK_OP_ROOT

所有输出都是**有界**的：默认最多 40 条命中 / 单次 show 最多 400 行，避免把整段文本灌进上下文。

剧情子命令：
  arcs                          列出全部篇章（含文件数、字数）
  toc   <篇章关键词>             列出某篇章的文件清单（含代号）
  show  <文件> [--range 1-80]   打印剧情文本
  search <关键词...> [--arc X]  全文检索，返回带行号的命中
  who   <角色名>                 该角色的台词分布、首末登场
  grep  <文件> <关键词>          在单个文件内检索
  head  <篇章> [N]              某篇章开头 N 个文件（用于快速了解起点）

干员子命令：
  op      <代号> [--full]       打印某干员的基本信息/六维/客观履历/档案资料
  ops     [筛选条件]            按职业/星级/国家/种族/感染/标签筛选干员
  opsearch <关键词...>          在干员档案正文里检索（生平、档案、语音）
"""
import argparse
import json
import os
import re
import sys
import collections

SPEECH = re.compile(
    r'^(?:"([^"\n]{1,26})"|“([^”\n]{1,26})”|([^：:【】"“\n]{1,26}))\s*[：:]\s*(.*)$')
# 【选项】/【分支】/【...】、纯符号行不是说话人
META_NAME = re.compile(r"^(【.*?】|\[.*?\]|—+$|…+$|·+$)")
SCENE = re.compile(r"^—\s*(.+?)\s*—$")


def parse_speech(line):
    """解析台词行，兼容两种语料格式：
        新：阿米娅：台词          （全角冒号）
        旧："阿米娅"：台词         （半角冒号 + 引号）
    返回 (说话人, 台词)；不是台词行返回 None。
    """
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
    """关卡代号：优先取文件名括号内容；旧语料无括号时从标题推断，避免整列空白。"""
    m = re.search(r"\(([^()]+)\)", base)
    if m:
        return m.group(1).replace("_", "/")
    # 旧语料文件名无括号：取标题首个 token 当代号（IS-1 / CW-ST-1 / 0-1 / 17-18 …）
    m = re.match(r"^([A-Za-z0-9]+(?:[-–][A-Za-z0-9]+)*(?:·[A-Za-z0-9]+)?)", disp)
    return m.group(1) if m else ""
NUM = re.compile(r"^(\d+)\s+(.*)$")
# 语料目录名带"更新至XXX"版本号，每次游戏更新都会改名，因此按前缀自动发现
CORPUS_GLOBS = [
    r"D:\xiaoshuo",
    r"C:\xiaoshuo",
    os.path.expanduser("~"),
    os.path.expanduser("~/Documents"),
]
CORPUS_PREFIX = "明日方舟剧情文本"
OP_PREFIX = "干员档案"
TERRA_PREFIX = "泰拉大典"


def here():
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _discover(prefix, env_key):
    found = []
    bases = ([os.environ[env_key]] if os.environ.get(env_key) else []) + CORPUS_GLOBS
    for base in bases:
        if not os.path.isdir(base):
            continue
        try:
            for d in os.listdir(base):
                p = os.path.join(base, d)
                if d.startswith(prefix) and os.path.isdir(p):
                    found.append(p)
        except OSError:
            pass

    def mtime(p):
        try:
            return os.path.getmtime(p)
        except OSError:
            return 0

    return sorted(set(found), key=mtime, reverse=True)


# ---------------- 内置语料（开箱即用）----------------
# 发布包把三套语料打进 corpora.zip，首次调用自动解压，使用者无需任何额外操作。
BUNDLE_DIR = "corpora"
BUNDLE_ZIP = "corpora.zip"
CACHE_NAME = "arknights-all-story"
_bundle = {"tried": False, "root": None}


def _bundle_root():
    """返回内置 corpora/ 目录；只有 corpora.zip 时先解压（skill 目录不可写则落到用户缓存）。"""
    if _bundle["tried"]:
        return _bundle["root"]
    _bundle["tried"] = True

    cand = os.path.join(here(), BUNDLE_DIR)
    if not os.path.isdir(cand):
        z = os.path.join(here(), BUNDLE_ZIP)
        if os.path.isfile(z):
            import zipfile
            for base in (here(), os.path.join(os.path.expanduser("~"), ".cache", CACHE_NAME)):
                try:
                    os.makedirs(base, exist_ok=True)
                    with zipfile.ZipFile(z) as zf:
                        zf.extractall(base)
                except Exception:
                    continue
                for probe in (os.path.join(base, BUNDLE_DIR), base):
                    if os.path.isdir(probe) and any(
                            d.startswith(CORPUS_PREFIX) or d.startswith(OP_PREFIX)
                            or d.startswith(TERRA_PREFIX) for d in os.listdir(probe)):
                        cand = probe
                        print("首次使用：已解压内置语料 -> %s" % probe)
                        break
                if os.path.isdir(cand):
                    break
    _bundle["root"] = cand if os.path.isdir(cand) else None
    return _bundle["root"]


def _bundled_dir(prefix):
    """内置语料里匹配前缀的子目录（可能多个，取最新）。"""
    b = _bundle_root()
    if not b:
        return []
    try:
        subs = [os.path.join(b, d) for d in os.listdir(b) if d.startswith(prefix)]
    except OSError:
        return []
    subs = [p for p in subs if os.path.isdir(p) and not p.endswith("__MACOSX")]

    def mtime(p):
        try:
            return os.path.getmtime(p)
        except OSError:
            return 0

    return sorted(subs, key=mtime, reverse=True)


def _resolve_recorded(p):
    """build 脚本记录的 root：绝对路径，或相对 skill 目录的相对路径。"""
    if not p:
        return None
    if os.path.isabs(p):
        return p if os.path.isdir(p) else None
    cand = os.path.join(here(), p)
    return cand if os.path.isdir(cand) else None


def _pick_root(cli_root, record_file, prefix, env_key, label, opt):
    cands = []
    if cli_root:
        cands.append(cli_root)
    if os.environ.get(env_key):
        cands.append(os.environ[env_key])
    cands += _bundled_dir(prefix)                    # ① 内置语料优先
    rf = os.path.join(here(), record_file)
    if os.path.isfile(rf):
        try:
            cands.append(_resolve_recorded(json.load(open(rf, encoding="utf-8")).get("root", "")))
        except Exception:
            pass
    cands += _discover(prefix, env_key)              # ② 本机其它位置
    seen, ordered = set(), []
    for c in cands:
        if c and c not in seen:
            seen.add(c)
            ordered.append(c)
    for c in ordered:
        if c and os.path.isdir(c):
            return os.path.abspath(c)
    sys.stderr.write(
        "找不到%s。已尝试：\n  %s\n"
        "若用源码方式安装，把语料放进 <skill>/%s/ 即可（或用 %s 指定、或设环境变量 %s）。\n"
        % (label, "\n  ".join(str(c) for c in ordered) or "（无候选）", BUNDLE_DIR, opt, env_key))
    sys.exit(2)


def find_root(cli_root=None):
    return _pick_root(cli_root, "corpus.json", CORPUS_PREFIX, "ARK_LORE_ROOT",
                      "剧情语料目录", "--root")


def find_op_root(cli_root=None):
    """定位干员档案目录。"""
    return _pick_root(cli_root, "operators.json", OP_PREFIX, "ARK_OP_ROOT",
                      "干员档案目录", "--op-root")


def load_operators(root=None):
    """读 data/operators.json；缺失时现场解析（慢但可用）。"""
    p = os.path.join(here(), "data", "operators.json")
    if os.path.isfile(p):
        try:
            ops = json.load(open(p, encoding="utf-8"))
            if ops:
                return ops
        except Exception:
            pass
    sys.stderr.write("缺少 data/operators.json，请先运行 build_operator_index.py\n")
    sys.exit(2)


# ---------------- 整词匹配（--exact）----------------
# 中文没有词边界，靠"实体名词典覆盖"来判断：若检索词被某个更长的实体名完整包住，
# 且该实体名不以检索词开头，则判为误命中。
#   例：「多利」出现在「维多利亚」中 → 维多利亚 不以 多利 开头 → 拒绝
#       「德克萨斯」出现在「德克萨斯家族」中 → 以检索词开头 → 保留
_MAX_EXTRA = 6
_LEX = None


def load_lexicon():
    """合并三个 build 脚本产出的实体名词典。"""
    global _LEX
    if _LEX is not None:
        return _LEX
    words = set()
    for fn in ("lex_story.json", "lex_ops.json", "lex_terra.json"):
        p = os.path.join(here(), "data", fn)
        if os.path.isfile(p):
            try:
                words.update(w for w in json.load(open(p, encoding="utf-8")) if w)
            except Exception:
                pass
    _LEX = words
    return _LEX


def _ascii_hit(line, term):
    pat = re.compile(r"(?<![A-Za-z0-9_])" + re.escape(term) + r"(?![A-Za-z0-9_])")
    return pat.search(line) is not None


def _covered(line, i, L, term, lex):
    """位置 i 的长度 L 命中，是否被某个"不以检索词开头"的更长实体名包住。"""
    n = len(line)
    e = i + L
    for extra in range(1, _MAX_EXTRA + 1):
        wl = L + extra
        for start in range(max(0, i - extra), i + 1):
            if start > i or start + wl < e or start + wl > n:
                continue
            word = line[start:start + wl]
            if word in lex:
                # 前缀复合（德克萨斯家族）算命中；被埋在别的词里（维多利亚）算误命中
                return not word.startswith(term)
    return False


def _cjk_hit(line, term, lex):
    """line 中是否存在 term 的"非更长实体名内部"出现。"""
    L = len(term)
    i = line.find(term)
    while i >= 0:
        if not _covered(line, i, L, term, lex):
            return True
        i = line.find(term, i + 1)
    return False


def has_hit(line, term, exact=False):
    """判断一行是否命中某检索词。exact=True 时排除"埋在别的实体名里"的误命中。"""
    if not exact:
        return term in line
    if term.isascii():
        return _ascii_hit(line, term)
    return _cjk_hit(line, term, load_lexicon())


def line_hits(line, terms, exact=False):
    """多词 AND。"""
    return all(has_hit(line, t, exact) for t in terms)


def find_terra_root(cli_root=None):
    """定位泰拉大典目录。"""
    cands = []
    if cli_root:
        cands.append(cli_root)
    tj = os.path.join(here(), "terra.json")
    if os.path.isfile(tj):
        try:
            cands.append(json.load(open(tj, encoding="utf-8")).get("root", ""))
        except Exception:
            pass
    cands += _discover(TERRA_PREFIX, "ARK_TERRA_ROOT")
    seen, ordered = set(), []
    for c in cands:
        if c and c not in seen:
            seen.add(c)
            ordered.append(c)
    for c in ordered:
        if os.path.isdir(c):
            return os.path.abspath(c)
    sys.stderr.write(
        "找不到泰拉大典目录。请用 --terra-root 指定，或设置环境变量 ARK_TERRA_ROOT。\n尝试过：\n  "
        + "\n  ".join(ordered) + "\n")
    sys.exit(2)


def load_terra():
    p = os.path.join(here(), "data", "terra.json")
    if not os.path.isfile(p):
        sys.stderr.write("缺少 data/terra.json，请先运行 build_terra_index.py\n")
        sys.exit(2)
    return json.load(open(p, encoding="utf-8"))


def load_chrono():
    p = os.path.join(here(), "data", "chronology.json")
    if not os.path.isfile(p):
        return []
    return json.load(open(p, encoding="utf-8"))


def load_catalog(root):
    cj = os.path.join(here(), "data", "catalog.json")
    if os.path.isfile(cj):
        try:
            cat = json.load(open(cj, encoding="utf-8"))
            if cat and os.path.isdir(os.path.join(root, cat[0]["rel"].split("/")[0])):
                return cat
        except Exception:
            pass
    return None


def walk(root):
    out = []
    for dp, _, fs in os.walk(root):
        for f in fs:
            if f.endswith(".txt"):
                out.append(os.path.join(dp, f))
    return sorted(out)


def key_of(rel):
    parts = rel.split("/")
    def n(x):
        m = NUM.match(x)
        return (int(m.group(1)), m.group(2)) if m else (9999, x)
    g = 0 if len(parts) > 1 and parts[0] == "主线" else 1
    return (g,
            n(parts[1]) if len(parts) > 2 else ("",),
            n(parts[2]) if len(parts) > 3 else ("",),
            n(os.path.basename(parts[-1])))


def index(root):
    """rel -> dict 元信息（无缓存时现场扫描，只读头部）"""
    idx = {}
    for p in walk(root):
        rel = os.path.relpath(p, root).replace("\\", "/")
        parts = rel.split("/")
        group = parts[0] if len(parts) > 1 else "根目录"
        chapter = parts[1] if len(parts) > 2 else ""
        arc = parts[2] if len(parts) > 3 else chapter
        base = os.path.basename(p)[:-4]
        m = re.match(r"^\d+\s+(.*)$", base)
        disp = m.group(1) if m else base
        code = code_of(base, disp)
        idx[rel] = {"rel": rel, "path": p, "group": group, "chapter": chapter,
                    "arc": arc, "file": disp, "code": code, "key": key_of(rel)}
    return idx


def full_arc(e):
    """篇章的完整可读路径：主线/09 怒号光明 ｜ 活动/05 支线/34 巴别塔"""
    if e["group"] == "主线":
        return "主线/%s" % (e["arc"] or e["chapter"])
    if e["arc"] and e["arc"] != e["chapter"]:
        return "%s/%s/%s" % (e["group"], e["chapter"], e["arc"])
    return "%s/%s" % (e["group"], e["arc"] or e["chapter"])


def resolve(idx, pat, limit=12):
    """把用户给的模糊篇章/文件名解析成候选 rel 列表。
    空格分隔的多个词按 AND 处理，便于「巴别塔 尘埃落定」这种 篇章+文件 写法。"""
    toks = [t for t in re.split(r"[\s　]+", pat) if t]
    toks = [t.replace(" ", "").lower() for t in toks]

    def fields(rel):
        e = idx[rel]
        hay = (e["arc"] + "|" + e["file"] + "|" + e["chapter"] + "|" + e["code"]).replace(" ", "").lower()
        arc_n = e["arc"].replace(" ", "").lower()
        chap_n = e["chapter"].replace(" ", "").lower()
        file_n = e["file"].replace(" ", "").lower()
        return hay, arc_n, chap_n, file_n

    exact, strong, weak = [], [], []
    for rel in idx:
        hay, arc_n, chap_n, file_n = fields(rel)
        if not all(t in hay for t in toks):
            continue
        # 所有词都落在篇章名或"篇章+分组"里 → 篇章级精确命中
        if any(t == arc_n or t == file_n for t in toks) and len(toks) == 1:
            exact.append(rel)
        elif any(t in arc_n or t in chap_n or t in file_n for t in toks):
            strong.append(rel)
        else:
            weak.append(rel)
    for bucket in (exact, strong, weak):
        if bucket:
            return sorted(bucket, key=lambda r: idx[r]["key"])[:limit]
    return []


def read_lines(path):
    t = open(path, encoding="utf-8", errors="replace").read()
    return t.replace("\r\n", "\n").replace("\r", "\n").split("\n")


def strip_hdr(lines):
    return [l for l in lines if not l.startswith("#")]


def cmd_arcs(args):
    root = find_root(args.root)
    idx = index(root)
    arcs = collections.OrderedDict()
    for rel, e in sorted(idx.items(), key=lambda kv: kv[1]["key"]):
        k = (e["group"], e["chapter"], e["arc"])
        arcs.setdefault(k, []).append(e)
    print("语料：%s" % root)
    print("共 %d 个文本 / %d 个篇章\n" % (len(idx), len(arcs)))
    cur = None
    for (g, ch, leaf), es in arcs.items():
        if (g, ch) != cur:
            cur = (g, ch)
            print("## %s/%s" % (g, ch))
        chars = 0
        for e in es:
            try:
                chars += len(re.sub(r"\s", "", "\n".join(strip_hdr(read_lines(e["path"])))))
            except Exception:
                pass
        print("  %-34s %3d 文件  %8s 字" % (leaf, len(es), format(chars, ",")))
    return 0


def cmd_toc(args):
    root = find_root(args.root)
    idx = index(root)
    hits = resolve(idx, args.pattern, limit=400)
    if not hits:
        print("未匹配到篇章/文件：%s" % args.pattern)
        print("提示：先跑 `arcs` 看全部篇章名。")
        return 1
    arcs = collections.OrderedDict()
    for rel in hits:
        e = idx[rel]
        arcs.setdefault(full_arc(e), []).append(e)
    for (g_leaf), es in arcs.items():
        es.sort(key=lambda e: e["key"])
        print("## %s   （%d 个文件）" % (g_leaf, len(es)))
        print("```")
        for e in es:
            print("  %-46s %-26s" % (e["file"][:46], e["code"][:26]))
        print("```")
        print("读取：python scripts/ark_lookup.py show \"%s\" " % es[0]["rel"])
        print()
    return 0


def cmd_show(args):
    root = find_root(args.root)
    idx = index(root)
    allhits = resolve(idx, args.target, limit=40)
    hits = allhits[:1]
    # 跨篇章命中时先列候选，避免误读无关文件
    if len(allhits) > 1 and len({full_arc(idx[r]) for r in allhits}) > 1:
        arcs = collections.OrderedDict()
        for r in allhits:
            arcs.setdefault(full_arc(idx[r]), []).append(idx[r]["file"])
        print("「%s」跨多个篇章命中 %d 处，请指定更精确的目标（可加篇章名）：" % (args.target, len(allhits)))
        for a, fs in list(arcs.items())[:10]:
            print("  %s  （%d 个文件）" % (a, len(fs)))
            for f in fs[:4]:
                print("      %s" % f)
        print("\n请用「篇章名 + 文件名」再查一次，例如：show \"巴别塔 尘埃落定\"")
        return 3
    if not hits:
        p = args.target if os.path.isabs(args.target) else os.path.join(root, args.target)
        if not os.path.isfile(p):
            print("未找到：%s" % args.target)
            return 1
        path = p
    else:
        path = idx[hits[0]]["path"]
    lines = read_lines(path)
    body = [(i + 1, l) for i, l in enumerate(lines)]
    if args.range:
        m = re.match(r"^(\d+)?\s*-\s*(\d+)?$", args.range)
        lo = int(m.group(1)) if m and m.group(1) else 1
        hi = int(m.group(2)) if m and m.group(2) else len(lines)
        body = [(n, l) for n, l in body if lo <= n <= hi]
    if args.grep:
        pat = args.grep.lower()
        body = [(n, l) for n, l in body if pat in l.lower()]
    out, total = [], 0
    for n, l in body:
        if not l.strip():
            continue
        total += 1
        if len(out) >= args.max_lines:
            continue
        out.append("%5d| %s" % (n, l))
    print("=== %s ===" % os.path.relpath(path, root).replace("\\", "/"))
    print("\n".join(out))
    if total > len(out):
        print("…（还有 %d 行，用 --range 或 --max-lines 取后续；或 --grep 收窄）" % (total - len(out)))
    return 0


def cmd_search(args):
    root = find_root(args.root)
    idx = index(root)
    scope = None
    if args.arc:
        scope = set(resolve(idx, args.arc, limit=400))
    rels = sorted(idx, key=lambda r: idx[r]["key"])
    if args.group:
        rels = [r for r in rels if idx[r]["group"] == args.group]
    if scope is not None:
        rels = [r for r in rels if r in scope]
    if args.max_files:
        rels = rels[:args.max_files]
    hits, files_hit, shown = [], 0, 0
    for rel in rels:
        e = idx[rel]
        try:
            lines = strip_hdr(read_lines(e["path"]))
        except Exception:
            continue
        local = []
        for i, l in enumerate(lines, 1):
            s = l.strip()
            if not s:
                continue
            if line_hits(s, args.keywords, args.exact):
                local.append((i, s))
        if local:
            files_hit += 1
            if args.all_hits:
                take = local
            else:
                take = local[:args.per_file]
            for n, s in take:
                if shown >= args.limit:
                    break
                hits.append("%s:%d" % (rel, n))
                if args.verbose:
                    hits.append("      %s" % s[:160])
                shown += 1
            if shown >= args.limit:
                break
    print("检索 %s  ｜ 范围 %d 个文件 ｜ 命中文件 %d 个%s" % (
        " AND ".join(args.keywords), len(rels), files_hit,
        "  ｜ 整词匹配" if args.exact else ""))
    if not hits:
        print("无命中。建议：换更短的关键词、去掉 --group/--arc 限制、或用同义词（如 源石/矿石病、整合运动/感染者）。")
        return 1
    print("\n".join(hits))
    if shown >= args.limit:
        print("…（已达 --limit %d，用 --arc 缩小范围或提高 limit）" % args.limit)
    else:
        print("\n读取上下文：python scripts/ark_lookup.py show \"<上列文件>\" --range <行号±20>")
    return 0


def cmd_who(args):
    root = find_root(args.root)
    idx = index(root)
    name = args.name.strip()
    per_arc = collections.Counter()
    total = 0
    first = last = None
    quotes = []
    for rel in sorted(idx, key=lambda r: idx[r]["key"]):
        e = idx[rel]
        try:
            lines = strip_hdr(read_lines(e["path"]))
        except Exception:
            continue
        c = 0
        for i, l in enumerate(lines, 1):
            sp = parse_speech(l)
            if sp and sp[0] == name:
                c += 1
                total += 1
                if len(quotes) < args.quotes:
                    q = sp[1]
                    if q and q != "……":
                        quotes.append("%s:%d  %s：%s" % (rel, i, name, q[:120]))
        if c:
            per_arc[full_arc(e)] += c
            if first is None:
                first = rel
            last = rel
    print("角色「%s」：台词 %d 行，出现于 %d 个篇章" % (name, total, len(per_arc)))
    if not total:
        print("未找到。注意台词行格式为「角色：台词」，角色名可能有别名/代号（如 博士 常写作 Dr. 或 昵称占位）。")
        return 1
    print("首次登场：%s" % first)
    print("最后登场：%s" % last)
    print("\n登场分布（台词行数）：")
    for a, c in per_arc.most_common(args.max_arcs):
        print("  %-40s %5d" % (a, c))
    if quotes:
        print("\n台词样例：")
        for q in quotes:
            print("  " + q)
    return 0


def cmd_grep(args):
    root = find_root(args.root)
    idx = index(root)
    hits = resolve(idx, args.target, limit=1)
    if not hits:
        print("未找到文件：%s" % args.target)
        return 1
    e = idx[hits[0]]
    lines = strip_hdr(read_lines(e["path"]))
    pat = args.keyword.lower()
    n = 0
    for i, l in enumerate(lines, 1):
        if pat in l.lower():
            print("%5d| %s" % (i, l.strip()[:200]))
            n += 1
            if n >= args.limit:
                print("…（截断）")
                break
    print("\n文件：%s" % e["rel"])
    return 0 if n else 1


def cmd_head(args):
    root = find_root(args.root)
    idx = index(root)
    hits = resolve(idx, args.pattern, limit=400)
    if not hits:
        print("未匹配：%s" % args.pattern)
        return 1
    es = sorted([idx[r] for r in hits], key=lambda e: e["key"])[:args.n]
    for e in es:
        lines = strip_hdr(read_lines(e["path"]))
        print("=== %s ｜ %s ===" % (e["file"], e["code"]))
        for l in lines[:args.per_file]:
            if l.strip():
                print("  " + l.strip()[:180])
        print()
    return 0


def resolve_op(ops, pat, limit=8):
    """干员定位：代号 > 前缀 > 包含。返回候选列表。"""
    p = pat.strip().replace(" ", "").lower()
    exact = [o for o in ops if o["name"].replace(" ", "").lower() == p]
    if exact:
        return exact
    starts = [o for o in ops if o["name"].replace(" ", "").lower().startswith(p)]
    if starts:
        return sorted(starts, key=lambda o: -(o["star"] or 0))[:limit]
    return sorted([o for o in ops if p in o["name"].replace(" ", "").lower()],
                  key=lambda o: -(o["star"] or 0))[:limit]


def cmd_op(args):
    ops = load_operators()
    hits = resolve_op(ops, args.name, limit=10)
    if not hits:
        print("未找到干员「%s」。" % args.name)
        print("提示：代号可能带后缀，如 `预备干员-近战`、`Sharp(卫戍协议)`；或用 `ops --job 近卫 --star 6` 列一遍。")
        return 1
    if len(hits) > 1:
        print("「%s」匹配到 %d 名，请指定更精确的代号：" % (args.name, len(hits)))
        for o in hits:
            print("  %-22s %s★ %s/%s  出身:%s" % (
                o["name"], o["star"], o["job"], o["branch"],
                o["archive"].get("出身地", "-")))
        return 3
    o = hits[0]
    a = o["archive"]
    b = o["basic"]
    print("=" * 70)
    print("【%s】%s★  %s · %s   %s" % (
        o["name"], o["star"], o["job"], o["branch"] or "-", o["position"]))
    print("=" * 70)
    print("\n## 基本信息")
    for k in ("性别", "战斗经验", "出身地", "生日", "种族", "身高"):
        if a.get(k):
            print("  %-8s %s" % (k, a[k]))
    print("  %-8s %s" % ("感染情况", "感染者" if o["infected"] else "非感染者"))
    if a.get("矿石病感染情况"):
        print("           %s" % a["矿石病感染情况"])
    for k in ("所属国家", "所属组织", "画师", "中文配音", "标签", "特性"):
        v = b.get(k, "")
        if v:
            print("  %-8s %s" % (k, v))
    if o["stats"]:
        print("\n## 综合体检测试")
        for k, v in o["stats"].items():
            print("  %-12s %s" % (k, v))
    if o["profile"]:
        print("\n## 客观履历（生平概要）")
        print(indent(o["profile"], args.max_lines))
    if args.full:
        if o["clinical"]:
            print("\n## 临床诊断分析")
            print(indent(o["clinical"], 400))
        for d in o["docs"]:
            print("\n## %s" % d["title"])
            print(indent(d["text"], args.doc_lines))
        if o["promo"]:
            print("\n## 晋升记录")
            print(indent(o["promo"], 200))
        if o["voice"]:
            print("\n## 语音记录（%d 条）" % len(o["voice"]))
            for k, v in list(o["voice"].items())[:args.voices]:
                print("  [%s] %s" % (k, v[:160]))
    else:
        print("\n## 档案资料（%d 篇，用 --full 展开）" % len(o["docs"]))
        for d in o["docs"]:
            print("  %s：%s…" % (d["title"], d["text"][:60].replace("\n", " ")))
        if o["voice"]:
            print("\n## 语音记录 %d 条、模组 %d 个、密录 %d 篇（--full 展开语音）"
                  % (len(o["voice"]), len(o["modules"]), len(o["records"])))
    print("\n文件：干员档案/%s  （%s 字）" % (o["rel"], format(o["chars"], ",")))
    return 0


def cmd_ops(args):
    ops = load_operators()
    sel = ops
    if args.job:
        sel = [o for o in sel if args.job in o["job"] or args.job in o["branch"]]
    if args.star:
        sel = [o for o in sel if o["star"] == args.star]
    if args.nation:
        sel = [o for o in sel if args.nation in (o["nation"] + o["org"])]
    if args.race:
        sel = [o for o in sel if args.race in o["archive"].get("种族", "")]
    if args.infected:
        want = args.infected in ("是", "yes", "1", "true", "感染")
        sel = [o for o in sel if o["infected"] == want]
    if args.tag:
        sel = [o for o in sel if any(args.tag in t for t in o["tags"])]
    if args.keyword:
        k = args.keyword
        sel = [o for o in sel if k in o["name"] or k in o["profile"]
               or any(k in d["text"] for d in o["docs"])]
    if not sel:
        print("无符合条件的干员。放宽条件再试。")
        return 1
    sel.sort(key=lambda o: (-(o["star"] or 0), o["job"], o["name"]))
    print("符合条件 %d 名（★代号 职业/分支 出身地 种族 生日 感染）：" % len(sel))
    for o in sel[:args.limit]:
        a = o["archive"]
        print("  %s★ %-16s %-10s %-12s %-10s %-10s %s" % (
            o["star"], o["name"][:16], "%s/%s" % (o["job"], o["branch"])[:10],
            a.get("出身地", "-")[:12], a.get("种族", "-")[:10],
            a.get("生日", "-")[:10], "感染" if o["infected"] else "非感染"))
    if len(sel) > args.limit:
        print("  …（还有 %d 名，用 --limit 提高）" % (len(sel) - args.limit))
    print("\n查看单人：python scripts/ark_lookup.py op \"<代号>\"")
    return 0


def cmd_opsearch(args):
    ops = load_operators()
    hits = 0
    files = 0
    for o in sorted(ops, key=lambda x: -(x["star"] or 0)):
        if args.job and args.job not in (o["job"] + o["branch"]):
            continue
        pool = []
        if o["profile"]:
            pool.append(("客观履历", o["profile"]))
        for d in o["docs"]:
            pool.append((d["title"], d["text"]))
        if o["clinical"]:
            pool.append(("临床诊断", o["clinical"]))
        for k, v in o["voice"].items():
            pool.append(("语音·" + k, v))
        if o["promo"]:
            pool.append(("晋升记录", o["promo"]))
        found = []
        for sec, txt in pool:
            for line in txt.split("\n"):
                s = line.strip()
                if s and line_hits(s, args.keywords, args.exact):
                    found.append((sec, s))
        if found:
            files += 1
            print("\n【%s】%s★ %s/%s" % (o["name"], o["star"], o["job"], o["branch"]))
            for sec, s in found[:args.per_op]:
                print("  [%s] %s" % (sec, s[:160]))
            hits += min(len(found), args.per_op)
        if files >= args.limit_ops:
            break
    print("\n命中干员 %d 名 ｜ 关键词 %s" % (files, " AND ".join(args.keywords)))
    if not files:
        print("无命中。试试更短的词，或去掉 --job；也可用 op \"<代号>\" 直接看某人。")
        return 1
    return 0


def resolve_terra(items, pat, limit=10):
    """条目定位：名称精确 > 名称前缀 > 类别/名称包含。"""
    toks = [t for t in re.split(r"[\s　/]+", pat.strip()) if t]
    toks_l = [t.lower() for t in toks]

    def hay(i):
        return (i["cat"] + "/" + i["name"]).lower()

    exact = [i for i in items if i["name"].lower() in toks_l]
    if exact:
        return exact[:limit]
    starts = [i for i in items if any(i["name"].lower().startswith(t) for t in toks_l)]
    if starts:
        return starts[:limit]
    return [i for i in items if all(t in hay(i) for t in toks_l)][:limit]


def cmd_wiki(args):
    items = load_terra()
    root = find_terra_root(args.terra_root)
    hits = resolve_terra(items, args.target, limit=12)
    if not hits:
        print("泰拉大典中未找到「%s」。" % args.target)
        print("试试：`wikis --cat 地理` 列分类，或 `wikisearch <关键词>` 全文搜。")
        return 1
    if len(hits) > 1:
        print("「%s」匹配到 %d 条，请指定更精确（可用「类别/条目」）：" % (args.target, len(hits)))
        for i in hits:
            print("  %-14s %-18s %6s 字  %s" % (
                i["cat"], i["name"], format(i["chars"], ","), "、".join(i["heads"][:4])))
        return 3
    it = hits[0]
    path = os.path.join(root, it["rel"].replace("/", os.sep))
    if not os.path.isfile(path):
        print("文件不存在：%s（索引可能过期，重跑 build_terra_index.py）" % path)
        return 1
    lines = open(path, encoding="utf-8", errors="replace").read().replace("\r", "").split("\n")
    body = [(n + 1, l) for n, l in enumerate(lines)]
    if args.range:
        m = re.match(r"^(\d+)?\s*-\s*(\d+)?$", args.range)
        lo = int(m.group(1)) if m and m.group(1) else 1
        hi = int(m.group(2)) if m and m.group(2) else len(lines)
        body = [(n, l) for n, l in body if lo <= n <= hi]
    if args.grep:
        g = args.grep.lower()
        body = [(n, l) for n, l in body if g in l.lower()]
    if args.section:
        s = args.section.strip()
        keep, on = [], False
        for n, l in body:
            t = l.strip()
            if t.startswith("#"):
                lvl = len(t) - len(t.lstrip("#"))
                if lvl == 2:                 # 二级标题决定段落边界
                    on = (s in t)
                    if on:
                        keep.append((n, l))
                    continue
                if lvl >= 3 and on:          # 子标题属于当前段，不清空
                    keep.append((n, l))
                    continue
            if on:
                keep.append((n, l))
        body = keep
    print("=== %s/%s ===（%d 行 / %s 字，原文含 wiki 压平表格）" % (
        it["cat"], it["name"], it["lines"], format(it["chars"], ",")))
    if it["heads"]:
        print("小节：%s" % "、".join(it["heads"][:12]))
    out, total = [], 0
    for n, l in body:
        if not l.strip() or l.startswith("# 来源") or l.startswith("# 修订"):
            continue
        total += 1
        if len(out) < args.max_lines:
            out.append("%5d| %s" % (n, l.rstrip()[:240]))
    print("\n".join(out))
    if total > len(out):
        print("…（还有 %d 行；用 --section 某节 / --range a-b / --grep 收窄）" % (total - len(out)))
    return 0


def cmd_wikis(args):
    items = load_terra()
    sel = items
    if args.cat:
        sel = [i for i in sel if args.cat in i["cat"] or args.cat in i["name"]]
    if args.keyword:
        k = args.keyword.lower()
        sel = [i for i in sel if k in i["name"].lower() or any(k in h.lower() for h in i["heads"])]
    if not sel:
        print("无匹配条目。分类有：地理 / 组织 / 角色 / 生物 / 道具 / 集成战略 / 系统 / 百科 / 规范 / 索引")
        return 1
    by = collections.OrderedDict()
    for i in sorted(sel, key=lambda x: (x["catNo"], x["name"])):
        by.setdefault(i["cat"], []).append(i)
    print("匹配 %d 条：" % len(sel))
    for c, es in by.items():
        print("\n## %s（%d）" % (c, len(es)))
        for i in es[:args.limit]:
            print("  %-18s %7s 字  %s" % (i["name"], format(i["chars"], ","), "、".join(i["heads"][:3])))
        if len(es) > args.limit:
            print("  …（还有 %d 条）" % (len(es) - args.limit))
    print("\n读取：python scripts/ark_lookup.py wiki \"<条目>\"")
    return 0


def cmd_wikisearch(args):
    items = load_terra()
    root = find_terra_root(args.terra_root)
    sel = items
    if args.cat:
        sel = [i for i in sel if args.cat in i["cat"]]
    hits = files = 0
    for it in sorted(sel, key=lambda x: (x["catNo"], x["name"])):
        path = os.path.join(root, it["rel"].replace("/", os.sep))
        try:
            lines = open(path, encoding="utf-8", errors="replace").read().replace("\r", "").split("\n")
        except OSError:
            continue
        found = []
        for n, l in enumerate(lines, 1):
            s = l.strip()
            if s and line_hits(s, args.keywords, args.exact):
                found.append((n, s))
        if found:
            files += 1
            print("\n【%s/%s】%s 字  %d 处命中" % (it["cat"], it["name"], format(it["chars"], ","), len(found)))
            for n, s in found[:args.per_entry]:
                print("  %d| %s" % (n, s[:170]))
            hits += min(len(found), args.per_entry)
        if files >= args.limit_entries:
            break
    print("\n泰拉大典命中条目 %d 个 ｜ 关键词 %s" % (files, " AND ".join(args.keywords)))
    if not files:
        print("无命中。换个更短的词，或去掉 --cat；也可用 `timeline <词>` 查年表。")
        return 1
    return 0


def cmd_timeline(args):
    chrono = load_chrono()
    if not chrono:
        print("缺少 chrono 数据，请先运行 build_terra_index.py")
        return 1
    if args.era:
        chrono = [c for c in chrono if args.era in c["era"] or args.era in c["period"]]
    if args.period:
        chrono = [c for c in chrono if args.period in c["period"]]
    if args.keywords:
        exact = not args.substring
        chrono = [c for c in chrono
                  if line_hits(c["text"], args.keywords, exact)
                  or any(line_hits(s, args.keywords, exact) for s in c["sources"])]
    if not chrono:
        print("年表中无匹配。试试：`timeline --era 结晶纪元`、`timeline 龙门`、`timeline 巴别塔`。")
        return 1
    print("泰拉年表命中 %d 条：" % len(chrono))
    cur = None
    shown = 0
    for c in chrono:
        key = (c["era"], c["period"])
        if key != cur:
            cur = key
            print("\n【%s】%s" % (c["era"], c["period"] or "（未标时期）"))
        if shown >= args.limit:
            print("  …（已达 --limit %d）" % args.limit)
            break
        txt = c["text"] if args.full else (c["text"][:args.width] + ("…" if len(c["text"]) > args.width else ""))
        print("  - %s" % txt)
        if not args.no_src:
            for s in c["sources"][:4]:
                print("      出处：%s" % s)
        shown += 1
    print("\n出处里的「第X章 / 活动名 / 干员档案」可直接用 show / op 展开。")
    return 0


def indent(txt, max_lines=0, width=0):
    lines = [x for x in txt.split("\n") if x.strip()]
    if max_lines and len(lines) > max_lines:
        lines = lines[:max_lines] + ["…（截断，用 --full 或查看原文件）"]
    return "\n".join("  " + l.strip() for l in lines)


def main():
    ap = argparse.ArgumentParser(description="明日方舟资料查询器（剧情 + 干员档案）")
    ap.add_argument("--root", help="剧情语料根目录")
    ap.add_argument("--op-root", help="干员档案根目录")
    ap.add_argument("--terra-root", help="泰拉大典根目录")
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("arcs", help="列出全部篇章")

    p = sub.add_parser("toc", help="某篇章的文件清单")
    p.add_argument("pattern")

    p = sub.add_parser("show", help="打印剧情文本")
    p.add_argument("target")
    p.add_argument("--range", help="行区间，如 1-120")
    p.add_argument("--grep", help="只打印含该词的行")
    p.add_argument("--max-lines", type=int, default=400)
    p.add_argument("--ask", action="store_true", help="匹配多个条目时先列候选而不是直接取第一个")

    p = sub.add_parser("search", help="剧情全文检索（多词=AND）")
    p.add_argument("keywords", nargs="+")
    p.add_argument("--group", choices=["主线", "活动"], help="限定大组")
    p.add_argument("--arc", help="限定篇章（模糊匹配）")
    p.add_argument("--limit", type=int, default=40, help="最多返回多少条命中")
    p.add_argument("--per-file", type=int, default=2, help="每个文件最多几条")
    p.add_argument("--max-files", type=int, default=0, help="只扫前 N 个文件（调试用）")
    p.add_argument("--all-hits", action="store_true", help="不限制每文件条数")
    p.add_argument("--exact", action="store_true",
                   help="整词匹配：排除「多利」埋在「维多利亚」里这类误命中")
    p.add_argument("-v", "--verbose", action="store_true", help="带上命中行原文")

    p = sub.add_parser("who", help="角色台词分布与首末登场")
    p.add_argument("name")
    p.add_argument("--quotes", type=int, default=6)
    p.add_argument("--max-arcs", type=int, default=20)

    p = sub.add_parser("grep", help="单文件内检索")
    p.add_argument("target")
    p.add_argument("keyword")
    p.add_argument("--limit", type=int, default=40)

    p = sub.add_parser("head", help="某篇章开头几个文件的摘要")
    p.add_argument("pattern")
    p.add_argument("n", nargs="?", type=int, default=3)
    p.add_argument("--per-file", type=int, default=14)

    # ---- 干员 ----
    p = sub.add_parser("op", help="看某干员的档案与生平")
    p.add_argument("name")
    p.add_argument("--full", action="store_true", help="展开档案资料/临床诊断/语音")
    p.add_argument("--max-lines", type=int, default=40, help="客观履历最多显示几行")
    p.add_argument("--doc-lines", type=int, default=60, help="--full 时每篇档案最多几行")
    p.add_argument("--voices", type=int, default=12, help="--full 时最多显示几条语音")

    p = sub.add_parser("ops", help="按条件筛选干员")
    p.add_argument("--job", help="职业/分支，如 近卫 医疗 术师")
    p.add_argument("--star", type=int, help="星级 1-6")
    p.add_argument("--nation", help="所属国家/组织")
    p.add_argument("--race", help="种族，如 德拉克 菲林")
    p.add_argument("--infected", help="是/否")
    p.add_argument("--tag", help="标签，如 输出 治疗 防护")
    p.add_argument("--keyword", help="在代号与档案里搜词")
    p.add_argument("--limit", type=int, default=60)

    p = sub.add_parser("opsearch", help="在干员档案里检索（多词=AND）")
    p.add_argument("keywords", nargs="+")
    p.add_argument("--job", help="限定职业")
    p.add_argument("--exact", action="store_true",
                   help="整词匹配：排除「多利」埋在「维多利亚」里这类误命中")
    p.add_argument("--per-op", type=int, default=3, help="每人最多几条")
    p.add_argument("--limit-ops", type=int, default=15, help="最多列多少名干员")

    # ---- 泰拉大典（世界观设定）----
    p = sub.add_parser("wiki", help="读泰拉大典某条目（地理/组织/角色/概念…）")
    p.add_argument("target")
    p.add_argument("--section", help="只看某小节，如 历史、组织机构、角色经历")
    p.add_argument("--range", help="行区间，如 1-120")
    p.add_argument("--grep", help="只打印含该词的行")
    p.add_argument("--max-lines", type=int, default=200)

    p = sub.add_parser("wikis", help="列出泰拉大典条目")
    p.add_argument("--cat", help="分类：地理/组织/角色/生物/道具/系统/百科/规范")
    p.add_argument("--keyword", help="按条目名或小节名过滤")
    p.add_argument("--limit", type=int, default=40)

    p = sub.add_parser("wikisearch", help="在泰拉大典里检索（多词=AND）")
    p.add_argument("keywords", nargs="+")
    p.add_argument("--cat", help="限定分类")
    p.add_argument("--exact", action="store_true",
                   help="整词匹配：排除「多利」埋在「维多利亚」里这类误命中")
    p.add_argument("--per-entry", type=int, default=3)
    p.add_argument("--limit-entries", type=int, default=12)

    p = sub.add_parser("timeline", help="查泰拉年表（官方纪元 + 出处）")
    p.add_argument("keywords", nargs="*", help="事件关键词，可多个（AND）")
    p.add_argument("--era", help="纪元：结晶纪元之前 / 结晶纪元 / 可确认的大致时间点")
    p.add_argument("--period", help="时期/年份，如 泰拉历元年、1098 年")
    p.add_argument("--substring", action="store_true",
                   help="改用子串匹配（默认整词匹配，避免「多利」误中「维多利亚」）")
    p.add_argument("--limit", type=int, default=40)
    p.add_argument("--width", type=int, default=90, help="每条事件显示宽度")
    p.add_argument("--full", action="store_true", help="不截断事件全文")
    p.add_argument("--no-src", action="store_true", help="不显示出处")

    args = ap.parse_args()
    return {"arcs": cmd_arcs, "toc": cmd_toc, "show": cmd_show, "search": cmd_search,
            "who": cmd_who, "grep": cmd_grep, "head": cmd_head,
            "op": cmd_op, "ops": cmd_ops, "opsearch": cmd_opsearch,
            "wiki": cmd_wiki, "wikis": cmd_wikis, "wikisearch": cmd_wikisearch,
            "timeline": cmd_timeline}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
