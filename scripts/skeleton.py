# -*- coding: utf-8 -*-
"""从语料提取每章的"事实骨架"：场景地标、首末关卡、关键角色、旁白首句。
用于人工撰写梗概时校对，避免凭记忆写错。

用法：python skeleton.py --root <语料> [--arc "09 怒号光明"]
"""
import argparse
import collections
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ark_lookup import (index, full_arc, strip_hdr, read_lines, find_root,
                        SPEECH, META_NAME, SCENE, code_of)  # noqa

LOC = re.compile(r"^([^：]{2,32})$")
PLACE_HINT = ("地区", "城内", "外", "站", "塔", "舰", "村", "谷", "城", "区", "带", "原", "海", "林", "山", "府", "厅", "室", "甲板", "走廊")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root")
    ap.add_argument("--arc", default="")
    ap.add_argument("--group", default="主线")
    ap.add_argument("--max-places", type=int, default=14)
    args = ap.parse_args()
    root = find_root(args.root)
    idx = index(root)
    arcs = collections.OrderedDict()
    for rel in sorted(idx, key=lambda r: idx[r]["key"]):
        e = idx[rel]
        if e["group"] != args.group:
            continue
        if args.arc and args.arc.replace(" ", "").lower() not in (e["arc"] + e["chapter"]).replace(" ", "").lower():
            continue
        arcs.setdefault(full_arc(e), []).append(e)

    for name, es in arcs.items():
        es.sort(key=lambda e: e["key"])
        places, sp = [], collections.Counter()
        firsts = []
        for e in es:
            lines = strip_hdr(read_lines(e["path"]))
            shown = 0
            for l in lines:
                s = l.strip()
                if not s:
                    continue
                m = SPEECH.match(s)
                if m:
                    spk = (m.group(1) or m.group(2) or m.group(3) or "").strip()
                    if spk and not META_NAME.match(spk):
                        sp[spk] += 1
                    continue
                if SCENE.match(s):
                    places.append("〔" + SCENE.match(s).group(1) + "〕")
                    continue
                # 无冒号的短句，且含地点线索词 → 当作场景地标
                if len(s) <= 32 and any(h in s for h in PLACE_HINT) and "。" not in s and "，" not in s[:6]:
                    places.append(s)
                if shown < 2 and len(s) > 8:
                    firsts.append("%s | %s" % (e["file"][:22], s[:70]))
                    shown += 1
        seen, uniq = set(), []
        for p in places:
            if p not in seen:
                seen.add(p)
                uniq.append(p)
        print("=" * 78)
        print("## %s   （%d 文件）" % (name, len(es)))
        print("关卡序列： %s" % " → ".join((e["code"].split("/")[0] if e["code"] else "?") for e in es))
        print("地标/场景： %s" % "、".join(uniq[:args.max_places]))
        print("高频角色： %s" % "、".join("%s(%d)" % (k, v) for k, v in sp.most_common(16)))
        print("开篇旁白：")
        for f in firsts[:6]:
            print("   " + f)
        print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
