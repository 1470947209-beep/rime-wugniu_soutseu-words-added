#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
sync_and_fill-dsh.py

一、把《苏州市方言志》全文转写 md 里的分类词表同步进 04_..._vocab.json
二、用该词表补齐 wugniu_soutseu.words.dict.yaml，字音严格取自字表

要点：
  · 事物名称 / 动词章：`、` 分隔同义写法，可拆；谚语/熟语/歇后语不拆。
  · 词库里存在「只差一个字」的同位词时，视为用户已作的校字，不再重复添加。
  · 单字词条（动词章大量如此）属于字表范畴，不加入词库，只列入报告。
  · 所有写入前自动备份。
"""
import json
import re
import shutil
from collections import OrderedDict
from datetime import datetime
from pathlib import Path

RIME = Path(r"C:\Users\Lenovo\Desktop\苏州吴语输入法")
WORD = RIME / "wugniu_soutseu.words.dict.yaml"
CHAR = RIME / "wugniu_soutseu.dict.yaml"
SRC = Path(r"D:\Downloads\苏州方言\苏州市方言志_整理")
MD = SRC / "01_全文转写_苏州市方言志.md"
VOCAB = SRC / "04_特殊地名与方言词语_vocab.json"
SIMP = Path(r"D:\Downloads\苏州方言\吴语学堂与叶氏词典\简繁映射-dsh.json")
OUT = Path(r"D:\Downloads\苏州方言\吴语学堂与叶氏词典")
NEW_WEIGHT = "1000"

HAN = re.compile(r"[\u3400-\u9fff]")
PHRASE_CATS = ("三、熟语", "四、歇后语", "五、谚语")


def norm(w: str) -> str:
    w = re.sub(r"[（(][^）)]*[）)]", "", w or "")
    w = re.sub(r"\[[^\]]*\]", "", w)
    return "".join(HAN.findall(w))


def parse_md():
    lines = MD.read_text(encoding="utf-8").splitlines()
    start = next(i for i, l in enumerate(lines) if l.startswith("## 第一节 方言词语分类表"))
    end = next((i for i, l in enumerate(lines)
                if i > start and re.match(r"^## 第[二三四]节", l)), len(lines))
    cat = sub = ""
    rows = []
    for i in range(start, end):
        ln = lines[i]
        m = re.match(r"^#{2,5}\s+(.+?)\s*$", ln)
        if m:
            t = m.group(1)
            if re.match(r"^[一二三四五六]、", t):
                cat, sub = t, ""
            elif not (t.startswith("第") and "节" in t):
                sub = t
            continue
        body = ln.strip()
        if not body or body.startswith("#"):
            continue
        if body.startswith("-"):
            body = body[1:].strip()
        if not body or not HAN.match(body[0]):
            continue
        # 歇后语/谚语：谜面——谜底
        if "——" in body:
            head, tail = re.split(r"——", body, maxsplit=1)
            rows.append({"line": i + 1, "category": cat, "subcategory": sub,
                         "word": head.strip(), "gloss": tail.strip()})
            continue
        if not re.search(r"\u3000|\s{2,}", body):
            if cat in PHRASE_CATS:      # 谚语多为整句，无释义分隔符
                rows.append({"line": i + 1, "category": cat, "subcategory": sub,
                             "word": body.strip(), "gloss": ""})
            continue
        parts = re.split(r"\u3000|\s{2,}", body, maxsplit=1)
        w = parts[0].strip()
        g = parts[1].strip() if len(parts) > 1 else ""
        if w:
            rows.append({"line": i + 1, "category": cat, "subcategory": sub,
                         "word": w, "gloss": g})
    return rows


def variants(raw, category):
    out = []
    for part in re.split(r"[|｜]", raw):
        if category in PHRASE_CATS:
            w = norm(part)
        else:
            part = re.split(r"——|—", part)[0]
            for seg in re.split(r"[、，,]", part):
                w = norm(seg)
                if w and w not in out:
                    out.append(w)
            continue
        if w and w not in out:
            out.append(w)
    return out


def main():
    # ---------- 一、同步 vocab.json ----------
    rows = parse_md()
    old = json.loads(VOCAB.read_text(encoding="utf-8"))
    old_vocab = old.get("dialect_vocabulary", [])
    page_of = {}
    for x in old_vocab:
        if x.get("word"):
            page_of.setdefault(x["word"], (x.get("pdf_page"), x.get("book_page")))

    new_vocab = []
    for r in rows:
        pdf, book = page_of.get(r["word"], (None, None))
        new_vocab.append({
            "category": r["category"],
            "subcategory": r["subcategory"],
            "word": r["word"],
            "gloss": r["gloss"],
            "pdf_page": pdf,
            "book_page": book,
            "md_line": r["line"],
        })

    meta = dict(old.get("meta", {}))
    meta.update({
        "vocab_entries_count": len(new_vocab),
        "synced_from_md_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "placenames_count": len(old.get("special_placenames", [])),
    })
    payload = {
        "meta": meta,
        "special_placenames": old.get("special_placenames", []),
        "dialect_vocabulary": new_vocab,
    }

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    shutil.copy2(VOCAB, VOCAB.with_name(f"04_vocab.bak-{stamp}.json"))
    VOCAB.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[1] 同步 vocab.json：{len(old_vocab)} -> {len(new_vocab)} 条")

    # ---------- 二、补齐词库 ----------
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
    simp = json.loads(SIMP.read_text(encoding="utf-8")) if SIMP.exists() else {}

    def resolve(ch):
        if ch in chars:
            return ch
        t = simp.get(ch)
        return t if t and t in chars else None

    lines = WORD.read_text(encoding="utf-8").splitlines()
    dict_words = set()
    for ln in lines:
        if "\t" in ln and not ln.lstrip().startswith("#"):
            dict_words.add(ln.split("\t")[0].strip())

    md_all = set()
    for r in rows:
        md_all.update(variants(r["word"], r["category"]))
    dict_only = {w for w in dict_words if w not in md_all and len(HAN.findall(w)) >= 2}

    def near(w):
        for d in dict_only:
            if len(d) == len(w) and sum(1 for a, b in zip(d, w) if a != b) == 1:
                return d
        return None

    add, single, suspected, unresolved = [], [], [], []
    seen = set()
    for r in rows:
        for v in variants(r["word"], r["category"]):
            if v in dict_words or v in seen:
                continue
            if len(HAN.findall(v)) < 2:
                single.append(v)
                continue
            n = near(v)
            if n:
                suspected.append({"md": v, "dict": n, "sub": r["subcategory"]})
                continue
            missing = [c for c in v if HAN.match(c) and resolve(c) is None]
            if missing:
                unresolved.append({"word": v, "missing": "".join(missing),
                                   "sub": r["subcategory"]})
                continue
            reading = " ".join(chars[resolve(c)][0] for c in v if HAN.match(c))
            if any(not x for x in reading.split()):
                unresolved.append({"word": v, "missing": "读音为空", "sub": r["subcategory"]})
                continue
            seen.add(v)
            add.append({"word": v, "reading": reading,
                        "category": r["category"], "subcategory": r["subcategory"]})

    print(f"[2] 词库缺口：可补 {len(add)}；疑似校字 {len(suspected)}；"
          f"单字 {len(single)}；定音失败 {len(unresolved)}")

    # 按 (大类, 小节) 插入到对应位置末尾
    def cat_of(ln):
        m = re.match(r"^# ======== (.+?) ========$", ln)
        return m.group(1) if m else None

    def sub_of(ln):
        m = re.match(r"^# --- (.+?) ---$", ln)
        return m.group(1) if m else None

    cur_cat = cur_sub = None
    tagged = []
    for i, ln in enumerate(lines):
        c = cat_of(ln)
        if c:
            cur_cat, cur_sub = c, None
        s = sub_of(ln)
        if s:
            cur_sub = s
        tagged.append((i, cur_cat, cur_sub))

    inserts = {}
    for item in add:
        target = None
        for i, c, s in tagged:
            if c == item["category"] and s == item["subcategory"] \
                    and "\t" in lines[i] and not lines[i].lstrip().startswith("#"):
                target = i
        if target is None:
            for i, c, s in tagged:
                if c and "词表未收" in c and "\t" in lines[i]:
                    target = i
        if target is None:
            target = len(lines) - 1
        inserts.setdefault(target, []).append(
            f'{item["word"]}\t{item["reading"]}\t{NEW_WEIGHT}')

    out = []
    for i, ln in enumerate(lines):
        out.append(ln)
        out.extend(inserts.get(i, []))

    bakdir = RIME / f"backup_{stamp}"
    bakdir.mkdir(exist_ok=True)
    shutil.copy2(WORD, bakdir / WORD.name)
    WORD.write_text("\n".join(out) + "\n", encoding="utf-8")

    report = {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "vocab_synced": len(new_vocab),
        "added": add,
        "suspected_user_corrections": suspected,
        "single_char_gaps": sorted(set(single)),
        "unresolved": unresolved,
        "backup": str(bakdir),
    }
    (OUT / "同步补词报告-dsh.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    print("[3] 已写入词库；报告：同步补词报告-dsh.json")
    for it in add[:20]:
        print(f'   + {it["word"]}\t{it["reading"]}\t{NEW_WEIGHT}  〔{it["subcategory"]}〕')
    if len(add) > 20:
        print(f"   … 其余 {len(add) - 20} 条见 JSON")


if __name__ == "__main__":
    main()
