#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
rebuild_sections-dsh.py
按《苏州市方言志》小节目录重建词库章节骨架，把每条词归入所属小节。

· 地名段（含「特殊地名」的段）原样保留，不动。
· 只重排位置、补小节标题；读音与权重一字不改。
· 词表未收的词集中放文末。
· 写入前自动备份。
"""
import json
import re
import shutil
from collections import OrderedDict
from datetime import datetime
from pathlib import Path

RIME = Path(r"C:\Users\Lenovo\Desktop\苏州吴语输入法")
WORD = RIME / "wugniu_soutseu.words.dict.yaml"
VOCAB = Path(r"D:\Downloads\苏州方言\苏州市方言志_整理\04_特殊地名与方言词语_vocab.json")

HAN = re.compile(r"[\u3400-\u9fff]")


def norm(w: str) -> str:
    w = re.sub(r"[（(][^）)]*[）)]", "", w or "")
    w = re.sub(r"\[[^\]]*\]", "", w)
    return "".join(HAN.findall(w))


def main():
    vocab = json.loads(VOCAB.read_text(encoding="utf-8"))["dialect_vocabulary"]

    order = []                       # [(cat, sub)] 原书顺序
    word_map = {}                    # 归一化词形 -> (cat, sub)
    PHRASE = ("三、熟语", "四、歇后语", "五、谚语")
    for x in vocab:
        key = (x.get("category", ""), x.get("subcategory", ""))
        if key not in order:
            order.append(key)
        raw = x.get("word", "")
        parts = re.split(r"[|｜]", raw)
        if key[0] in PHRASE:
            segs = [re.sub(r"——.*$", "", p) for p in parts]
        else:
            segs = [s for p in parts for s in re.split(r"[、，,]", re.sub(r"——.*$", "", p))]
        for seg in segs:
            w = norm(seg)
            if w and w not in word_map:
                word_map[w] = key

    lines = WORD.read_text(encoding="utf-8").splitlines()

    # ---- 按 # === 切段 ----
    header, place_sec, other_secs = [], [], []
    cur_title, cur_lines = None, []
    for ln in lines:
        if ln.startswith("# ==="):
            if cur_title is None:
                header = cur_lines
            elif "特殊地名" in cur_title:
                place_sec = [cur_title] + cur_lines
            else:
                other_secs.append([cur_title] + cur_lines)
            cur_title, cur_lines = ln, []
            continue
        cur_lines.append(ln)
    if cur_title is None:
        header = cur_lines
    elif "特殊地名" in cur_title:
        place_sec = [cur_title] + cur_lines
    else:
        other_secs.append([cur_title] + cur_lines)

    # ---- 收集所有词条行（不含地名段）----
    entries = []
    for sec in other_secs:
        for ln in sec:
            if "\t" in ln and not ln.lstrip().startswith("#"):
                entries.append(ln)

    buckets = {k: [] for k in order}
    unmatched = []
    for ln in entries:
        w = norm(ln.split("\t")[0])
        key = word_map.get(w)
        if key in buckets:
            buckets[key].append(ln)
        else:
            unmatched.append(ln)

    out = list(header) + place_sec
    out.append("")
    out.append("# === 三、《苏州市方言志》全量方言词语、熟语与高频口语 ===")
    out.append("# 小节依原书目录；读音与权重沿用底本，未作改动。")

    cat_now = None
    for (cat, sub) in order:
        items = buckets.get((cat, sub), [])
        if not items:
            continue
        if cat != cat_now:
            out.append("")
            out.append(f"# ======== {cat} ========")
            cat_now = cat
        out.append("")
        out.append(f"# --- {sub if sub else '（无小节）'} ---")
        out.extend(items)

    if unmatched:
        out.append("")
        out.append("# ======== 词表未收（待人工定位） ========")
        out.extend(unmatched)

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    bak = RIME / f"backup_{stamp}"
    bak.mkdir(exist_ok=True)
    shutil.copy2(WORD, bak / WORD.name)
    WORD.write_text("\n".join(out) + "\n", encoding="utf-8")

    new_entries = sum(len(v) for v in buckets.values()) + len(unmatched)
    print(f"词条 {len(entries)} -> {new_entries}")
    print(f"小节 {len([k for k, v in buckets.items() if v])} 个；未归类 {len(unmatched)} 行")
    print("备份:", bak)
    for k in order:
        if buckets.get(k):
            print(f"   {k[0]} / {k[1] or '（无小节）'}: {len(buckets[k])}")


if __name__ == "__main__":
    main()
