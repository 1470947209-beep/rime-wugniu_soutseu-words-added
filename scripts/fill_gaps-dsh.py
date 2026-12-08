#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
fill_gaps-dsh.py
对照《苏州市方言志》分类词表，补齐手校词库里缺的多字词。

规则：
  1. 只补「多字词」；单字词条属于字表范畴，不重复加入。
  2. 每个字的读音严格取自 wugniu_soutseu.dict.yaml（字表）该字的首个读音；
     简体字先经 简繁映射 转成字表用字。
  3. 任何一字在字表里查不到 → 不补，记入报告待人工处理。
  4. 插入位置：按词表给的 category / subcategory，落到词库对应小节的末尾。
  5. 不改动任何既有行；写入前自动备份。
"""
import json
import re
import shutil
from datetime import datetime
from pathlib import Path

RIME = Path(r"C:\Users\Lenovo\Desktop\苏州吴语输入法")
WORD = RIME / "wugniu_soutseu.words.dict.yaml"
CHAR = RIME / "wugniu_soutseu.dict.yaml"
VOCAB = Path(r"D:\Downloads\苏州方言\苏州市方言志_整理\04_特殊地名与方言词语_vocab.json")
SIMP = Path(r"D:\Downloads\苏州方言\吴语学堂与叶氏词典\简繁映射-dsh.json")
OUT = Path(r"D:\Downloads\苏州方言\吴语学堂与叶氏词典")
NEW_WEIGHT = "1000"

HAN = re.compile(r"[\u3400-\u9fff]")


def norm(w: str) -> str:
    w = re.sub(r"[（(][^）)]*[）)]", "", w or "")
    w = re.sub(r"\[[^\]]*\]", "", w)
    return "".join(HAN.findall(w))


def load_chars():
    chars = {}
    started = False
    for ln in CHAR.read_text(encoding="utf-8").splitlines():
        if ln.strip() == "...":
            started = True
            continue
        if not started or "\t" not in ln or ln.lstrip().startswith("#"):
            continue
        p = ln.split("\t")
        if len(p) >= 2 and p[1].strip():
            chars.setdefault(p[0].strip(), []).append(re.sub(r"[0-9]", "", p[1].strip()))
    return chars


def main():
    chars = load_chars()
    simp = json.loads(SIMP.read_text(encoding="utf-8")) if SIMP.exists() else {}

    def resolve(ch):
        if ch in chars:
            return ch
        t = simp.get(ch)
        return t if t and t in chars else None

    lines = WORD.read_text(encoding="utf-8").splitlines()

    # 记录每一行所属 (大类, 小节)
    def cat_of(ln):
        m = re.match(r"^# ======== (.+?) ========$", ln)
        return m.group(1) if m else None

    def sub_of(ln):
        m = re.match(r"^# --- (.+?) ---$", ln)
        return m.group(1) if m else None

    cur_cat, cur_sub = None, None
    tagged = []
    existing = set()
    for i, ln in enumerate(lines):
        c = cat_of(ln)
        if c:
            cur_cat, cur_sub = c, None
            tagged.append((i, cur_cat, cur_sub))
            continue
        s = sub_of(ln)
        if s:
            cur_sub = s
            tagged.append((i, cur_cat, cur_sub))
            continue
        tagged.append((i, cur_cat, cur_sub))
        if "\t" in ln and not ln.lstrip().startswith("#"):
            existing.add(ln.split("\t")[0].strip())

    # 词表缺口
    vocab = json.loads(VOCAB.read_text(encoding="utf-8"))["dialect_vocabulary"]

    def variants(raw):
        out = []
        for part in re.split(r"[|｜]", raw or ""):
            part = re.split(r"——|—", part)[0]
            for seg in re.split(r"[、，,]", part):
                w = norm(seg)
                if w and w not in out:
                    out.append(w)
        return out

    to_add = []      # (word, reading, cat, sub, gloss)
    skipped_multi = []   # 多字但字表查不到
    singles = set()

    for x in vocab:
        cat, sub = x.get("category", ""), x.get("subcategory", "")
        for v in variants(x["word"]):
            if v in existing:
                continue
            if len(HAN.findall(v)) < 2:
                singles.add(v)
                continue
            missing = [c for c in v if HAN.match(c) and resolve(c) is None]
            if missing:
                skipped_multi.append({"word": v, "missing": "".join(missing),
                                      "gloss": x.get("gloss", "")})
                continue
            reading = " ".join(chars[resolve(c)][0] for c in v if HAN.match(c))
            if any(not r for r in reading.split()):
                skipped_multi.append({"word": v, "missing": "读音为空",
                                      "gloss": x.get("gloss", "")})
                continue
            to_add.append((v, reading, cat, sub, x.get("gloss", "")))

    # 去重
    seen = set()
    uniq = []
    for item in to_add:
        key = (item[0], item[1])
        if key in seen:
            continue
        seen.add(key)
        uniq.append(item)
    to_add = uniq

    print(f"待补多字词 {len(to_add)} 条；字表查不到而跳过 {len(skipped_multi)} 条；"
          f"单字缺口 {len(singles)} 个（属字表范畴，未加）")

    # 插入
    insert_map = {}      # line_index -> [新行]
    for w, r, cat, sub, _ in to_add:
        # 找同 (cat, sub) 的最后一条词条行
        target = None
        for i, c, s in tagged:
            if c == cat and s == sub and "\t" in lines[i] and lines[i][:1] != "#":
                target = i
        if target is None:
            # 小节没匹配上，放到「词表未收」块末尾
            for i, c, s in tagged:
                if c and "词表未收" in c and "\t" in lines[i]:
                    target = i
        if target is None:
            target = len(lines) - 1
        insert_map.setdefault(target, []).append(f"{w}\t{r}\t{NEW_WEIGHT}")

    out = []
    for i, ln in enumerate(lines):
        out.append(ln)
        if i in insert_map:
            out.extend(insert_map[i])

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    bak = RIME / f"backup_{stamp}"
    bak.mkdir(exist_ok=True)
    shutil.copy2(WORD, bak / WORD.name)
    WORD.write_text("\n".join(out) + "\n", encoding="utf-8")

    report = {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "added": [{"word": w, "reading": r, "category": c, "subcategory": s,
                   "gloss": g} for w, r, c, s, g in to_add],
        "skipped_unresolvable": skipped_multi,
        "single_char_gaps": sorted(singles),
        "backup": str(bak),
    }
    (OUT / "补缺清单-dsh.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    print("已写入", WORD)
    for w, r, c, s, g in to_add:
        print(f"   + {w}\t{r}\t{NEW_WEIGHT}   〔{s}〕{g}")


if __name__ == "__main__":
    main()
