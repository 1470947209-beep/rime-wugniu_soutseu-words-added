#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
relocate-dsh.py
把词库里「词表未收」的词，按用户上一版（backup_20261205_234058）的原始分类归位。

优先级：
  1. 用户上一版里该词所在小节（最权威，尤其是用户改过字的词）
  2. 《苏州市方言志》词表的小节（按归一化词形匹配）
  3. 仍无法确定 -> 保留在「词表未收」
"""
import json
import re
import shutil
from collections import OrderedDict
from datetime import datetime
from pathlib import Path

RIME = Path(r"C:\Users\Lenovo\Desktop\苏州吴语输入法")
WORD = RIME / "wugniu_soutseu.words.dict.yaml"
PREV = RIME / "backup_20261205_234058" / "wugniu_soutseu.words.dict.yaml"
VOCAB = Path(r"D:\Downloads\苏州方言\苏州市方言志_整理\04_特殊地名与方言词语_vocab.json")

HAN = re.compile(r"[\u3400-\u9fff]")


def norm(w):
    w = re.sub(r"[（(][^）)]*[）)]", "", w or "")
    w = re.sub(r"\[[^\]]*\]", "", w)
    return "".join(HAN.findall(w))


def parse_sections(path):
    """返回 (header_lines, [(title, [lines...]), ...])"""
    header, secs = [], []
    title, lines = None, []
    for ln in path.read_text(encoding="utf-8").splitlines():
        if ln.startswith("# === "):
            if title is None:
                header = lines
            else:
                secs.append((title, lines))
            title, lines = ln, []
            continue
        lines.append(ln)
    if title is None:
        header = lines
    else:
        secs.append((title, lines))
    return header, secs


def main():
    vocab = json.loads(VOCAB.read_text(encoding="utf-8"))["dialect_vocabulary"]
    order, word_map = [], {}
    PHRASE = ("三、熟语", "四、歇后语", "五、谚语")
    for x in vocab:
        key = (x.get("category", ""), x.get("subcategory", ""))
        if key not in order:
            order.append(key)
        parts = re.split(r"[|｜]", x.get("word", ""))
        if key[0] in PHRASE:
            segs = [re.sub(r"——.*$", "", p) for p in parts]
        else:
            segs = [s for p in parts
                    for s in re.split(r"[、，,]", re.sub(r"——.*$", "", p))]
        for seg in segs:
            w = norm(seg)
            if w and w not in word_map:
                word_map[w] = key

    # 用户上一版：词 -> (小节标题)
    prev_header, prev_secs = parse_sections(PREV)
    prev_place, prev_map, prev_order = [], {}, []
    for title, lines in prev_secs:
        if "特殊地名" in title:
            prev_place = [title] + lines
            continue
        cur_cat = cur_sub = None
        for ln in lines:
            if ln.startswith("# ========"):
                cur_cat = ln.strip("#= ").strip()
                cur_sub = None
                continue
            if ln.startswith("# ---"):
                cur_sub = ln[len("# ---"):].strip().strip("-").strip()
                if cur_sub == "（无小节）":
                    cur_sub = ""
                continue
            if "\t" in ln and not ln.lstrip().startswith("#"):
                w = ln.split("\t")[0].strip()
                if w and w not in prev_map:
                    prev_map[w] = (cur_cat, cur_sub)

    # 当前文件
    header, secs = parse_sections(WORD)
    place_sec = []
    entries = []
    for title, lines in secs:
        if "特殊地名" in title:
            place_sec = [title] + lines
        else:
            entries.extend(ln for ln in lines
                           if "\t" in ln and not ln.lstrip().startswith("#"))

    buckets = OrderedDict((k, []) for k in order)
    # 用户上一版里出现、但 vocab 里没有的小节也要建
    for (c, s) in prev_map.values():
        key = (c or "", s or "")
        if key not in buckets:
            buckets[key] = []

    unmatched, moved = [], 0
    for ln in entries:
        raw = ln.split("\t")[0].strip()
        key = prev_map.get(raw)
        if key is None:
            key = word_map.get(norm(raw))
        if key in buckets:
            buckets[key].append(ln)
            if prev_map.get(raw) == key:
                moved += 1
        else:
            unmatched.append(ln)

    out = list(header) + place_sec
    out.append("")
    out.append("# === 三、《苏州市方言志》全量方言词语、熟语与高频口语 ===")
    out.append("# 小节依原书目录；读音与权重沿用底本，未作改动。")
    cat_now = None
    for (cat, sub) in buckets:
        items = buckets[(cat, sub)]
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

    print(f"词条 {len(entries)}；归入小节 {sum(len(v) for v in buckets.values())}；"
          f"未归类 {len(unmatched)}")
    print("备份:", bak)


if __name__ == "__main__":
    main()
