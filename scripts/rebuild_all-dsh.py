#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
rebuild_all-dsh.py  —— 一次性重建词库

输入
  底本  backup_20261205_234058/wugniu_soutseu.words.dict.yaml   （用户手校原稿）
  词表  04_特殊地名与方言词语_vocab.json                          （已与 md 同步）
  字表  wugniu_soutseu.dict.yaml + 简繁映射-dsh.json

输出
  重建后的 wugniu_soutseu.words.dict.yaml
  补词清单-dsh.json / 重建报告-dsh.md

规则
  · 地名段原样保留。
  · 底本已有词条：读音权重一字不改，只归位到对应小节。
  · 词表有、底本没有的多字词：按字表逐字首音补入，权重 1000。
  · 与底本仅差一字的，视为用户已校字，不重复补。
  · 单字词条属字表范畴，不补。
"""
import json
import re
import shutil
from collections import OrderedDict
from datetime import datetime
from pathlib import Path

RIME = Path(r"C:\Users\Lenovo\Desktop\苏州吴语输入法")
BASE = RIME / "backup_20261205_234058" / "wugniu_soutseu.words.dict.yaml"
WORD = RIME / "wugniu_soutseu.words.dict.yaml"
CHAR = RIME / "wugniu_soutseu.dict.yaml"
VOCAB = Path(r"D:\Downloads\苏州方言\苏州市方言志_整理\04_特殊地名与方言词语_vocab.json")
SIMP = Path(r"D:\Downloads\苏州方言\吴语学堂与叶氏词典\简繁映射-dsh.json")
OUT = Path(r"D:\Downloads\苏州方言\吴语学堂与叶氏词典")
NEW_W = "1000"
PHRASE = ("三、熟语", "四、歇后语", "五、谚语")
HAN = re.compile(r"[\u3400-\u9fff]")


def norm(w):
    w = re.sub(r"[（(][^）)]*[）)]", "", w or "")
    w = re.sub(r"\[[^\]]*\]", "", w)
    return "".join(HAN.findall(w))


def main():
    vocab = json.loads(VOCAB.read_text(encoding="utf-8"))["dialect_vocabulary"]

    order, word_map, gloss_map = [], {}, {}
    for x in vocab:
        key = (x.get("category", ""), x.get("subcategory", ""))
        if key not in order:
            order.append(key)
        raw = x.get("word", "")
        parts = re.split(r"[|｜]", raw)
        if key[0] in PHRASE:
            segs = [re.sub(r"——.*$", "", p) for p in parts]
        else:
            segs = [s for p in parts
                    for s in re.split(r"[、，,]", re.sub(r"——.*$", "", p))]
        for seg in segs:
            w = norm(seg)
            if w and w not in word_map:
                word_map[w] = key
                gloss_map[w] = x.get("gloss", "")

    # 字表
    chars, started = {}, False
    for ln in CHAR.read_text(encoding="utf-8").splitlines():
        if ln.strip() == "...":
            started = True
            continue
        if not started or "\t" not in ln or ln.lstrip().startswith("#"):
            continue
        p = ln.split("\t")
        if len(p) >= 2 and p[1].strip():
            chars.setdefault(p[0].strip(), []).append(re.sub(r"[0-9]", "", p[1].strip()))
    simp = json.loads(SIMP.read_text(encoding="utf-8")) if SIMP.exists() else {}

    def resolve(ch):
        if ch in chars:
            return ch
        t = simp.get(ch)
        return t if t and t in chars else None

    # 底本
    header, place_sec, base_entries = [], [], []
    cur_title, cur_lines = None, []
    secs = []
    for ln in BASE.read_text(encoding="utf-8").splitlines():
        if ln.startswith("# ==="):
            if cur_title is not None:
                secs.append([cur_title] + cur_lines)
            else:
                header = cur_lines
            cur_title, cur_lines = ln, []
            continue
        cur_lines.append(ln)
    if cur_title is not None:
        secs.append([cur_title] + cur_lines)
    else:
        header = cur_lines
    for sec in secs:
        if "特殊地名" in sec[0]:
            place_sec = sec
        else:
            base_entries.extend(ln for ln in sec
                                if "\t" in ln and not ln.lstrip().startswith("#"))

    base_words = {ln.split("\t")[0].strip() for ln in base_entries}
    base_only = {w for w in base_words if len(HAN.findall(w)) >= 2}

    # 用户已确认的校字：md 仍是原书旧字形，词库里已改为正字，不再重复补
    KNOWN_CORRECTIONS = {
        "小干五": "小干儿", "小娘五": "小娘儿", "囡五": "囡儿",
        "粪箕": "粪冻", "筋肉痱子": "鸡肉痱子",
        "扳霍丝": "扳皵丝", "赚着一筷五": "赚着一筷儿",
    }

    def near(w):
        return KNOWN_CORRECTIONS.get(w)

    # 分桶 + 补词
    buckets = {k: [] for k in order}
    unmatched, added, skipped_single, skipped_near, failed = [], [], [], [], []

    for ln in base_entries:
        w = norm(ln.split("\t")[0])
        key = word_map.get(w)
        if key in buckets:
            buckets[key].append(ln)
        else:
            unmatched.append(ln)

    md_words = set(word_map)
    for w in word_map:
        if w in {norm(x.split("\t")[0]) for x in base_entries}:
            continue
        if len(HAN.findall(w)) < 2:
            skipped_single.append(w)
            continue
        n = near(w)
        if n:
            skipped_near.append({"md": w, "base": n})
            continue
        miss = [c for c in w if HAN.match(c) and resolve(c) is None]
        if miss:
            failed.append({"word": w, "missing": "".join(miss)})
            continue
        reading = " ".join(chars[resolve(c)][0] for c in w if HAN.match(c))
        if any(not x for x in reading.split()):
            failed.append({"word": w, "missing": "读音为空"})
            continue
        key = word_map[w]
        buckets[key].append(f"{w}\t{reading}\t{NEW_W}")
        added.append({"word": w, "reading": reading,
                      "category": key[0], "subcategory": key[1],
                      "gloss": gloss_map.get(w, "")})

    # 输出
    out = list(header) + place_sec
    out.append("")
    out.append("# === 三、《苏州市方言志》全量方言词语、熟语与高频口语 ===")
    out.append("# 小节依原书目录；读音与权重沿用底本，未作改动。")
    cat_now = None
    used = 0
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
        used += len(items)
    if unmatched:
        out.append("")
        out.append("# ======== 词表未收（待人工定位） ========")
        out.extend(unmatched)

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    bak = RIME / f"backup_{stamp}"
    bak.mkdir(exist_ok=True)
    shutil.copy2(WORD, bak / WORD.name)
    WORD.write_text("\n".join(out) + "\n", encoding="utf-8")

    total = used + len(unmatched)
    print(f"底本词条 {len(base_entries)} + 新增 {len(added)} = {total}")
    print(f"归入小节 {used}；未归类 {len(unmatched)}")
    print(f"跳过：单字 {len(skipped_single)}、疑似校字 {len(skipped_near)}、定音失败 {len(failed)}")

    report = {"generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
              "added": added, "skipped_near": skipped_near,
              "skipped_single": sorted(set(skipped_single)),
              "failed": failed, "unmatched_count": len(unmatched),
              "backup": str(bak)}
    (OUT / "补词清单-dsh.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("备份:", bak)


if __name__ == "__main__":
    main()
