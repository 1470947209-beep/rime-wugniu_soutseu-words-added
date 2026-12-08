#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
restore_punct-dsh.py
把词库里的词形按《苏州市方言志》原文恢复：
  · 句中标点（，、；）补回
  · 歇后语的「——谜底」补回（读音按字表补足新增音节）

只改词形与必要的读音补足；已有读音默认保持原样。
写入前自动备份。
"""
import json
import re
import shutil
from datetime import datetime
from pathlib import Path

RIME = Path(r"C:\Users\Lenovo\Desktop\苏州吴语输入法")
WORD = RIME / "wugniu_soutseu.words.dict.yaml"
CHAR = RIME / "wugniu_soutseu.dict.yaml"
MD = Path(r"D:\Downloads\苏州方言\苏州市方言志_整理\01_全文转写_苏州市方言志.md")
SIMP = Path(r"D:\Downloads\苏州方言\吴语学堂与叶氏词典\简繁映射-dsh.json")

HAN = re.compile(r"[\u3400-\u9fff]")
PHRASE = ("三、熟语", "四、歇后语", "五、谚语")


def han(w):
    return "".join(HAN.findall(w))


def strip_notes(w):
    w = re.sub(r"<[^>]+>", "", w or "")          # <sup>旧</sup> 这类标注
    w = re.sub(r"[（(][^）)]*[）)]", "", w)
    w = re.sub(r"\[[^\]]*\]", "", w)
    w = re.split(r"[|｜]", w)[0]                 # 只用第一个并列写法
    return w.strip()


def load_chars():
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
    return chars


def main():
    chars = load_chars()
    simp = json.loads(SIMP.read_text(encoding="utf-8")) if SIMP.exists() else {}

    def resolve(c):
        if c in chars:
            return c
        t = simp.get(c)
        return t if t and t in chars else None

    # ---- md 词条（保留标点）----
    lines = MD.read_text(encoding="utf-8").splitlines()
    start = next(i for i, l in enumerate(lines) if l.startswith("## 第一节 方言词语分类表"))
    end = next((i for i, l in enumerate(lines)
                if i > start and re.match(r"^## 第[二三四]节", l)), len(lines))
    cat = sub = ""
    md_forms = {}          # 归一化词形 -> 原文词形（带标点）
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
        if body.startswith("-"):
            body = body[1:].strip()
        if not body or not HAN.match(body[0]):
            continue
        if "。" in body:                      # 说明文字，跳过
            continue
        has_sep = bool(re.search(r"\u3000|\s{2,}", body)) or "——" in body
        if not has_sep and cat not in PHRASE:
            continue
        head = re.split(r"\u3000|\s{2,}", body, maxsplit=1)[0]
        if "——" in body:
            a, b = re.split(r"——", body, maxsplit=1)
            key = han(strip_notes(a))
            form = strip_notes(a).strip() + "——" + strip_notes(b).strip()
        else:
            key = han(strip_notes(head))
            form = strip_notes(head).strip()
        if key and key not in md_forms:
            md_forms[key] = form

    # ---- 改写法 ----
    out, changed, need_read, failed = [], 0, [], []
    for ln in WORD.read_text(encoding="utf-8").splitlines():
        if "\t" not in ln or ln.lstrip().startswith("#"):
            out.append(ln)
            continue
        p = ln.split("\t")
        word, reading, weight = p[0], p[1], (p[2] if len(p) > 2 else "")
        key = han(word)
        form = md_forms.get(key)
        if not form or form == word:
            out.append(ln)
            continue
        # 新词形多出的汉字，需要补读音
        old_n = len(HAN.findall(word))
        new_n = len(HAN.findall(form))
        syls = reading.split()
        if new_n > len(syls):
            extra = []
            ok = True
            for c in HAN.findall(form)[len(syls):]:
                rc = resolve(c)
                if not rc:
                    ok = False
                    break
                extra.append(chars[rc][0])
            if not ok:
                failed.append({"word": word, "form": form})
                out.append(ln)
                continue
            syls = syls + extra
            need_read.append({"word": word, "form": form,
                              "old_reading": reading, "new_reading": " ".join(syls)})
        out.append(f"{form}\t{' '.join(syls)}\t{weight}")
        changed += 1

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    bak = RIME / f"backup_{stamp}"
    bak.mkdir(exist_ok=True)
    shutil.copy2(WORD, bak / WORD.name)
    WORD.write_text("\n".join(out) + "\n", encoding="utf-8")

    print(f"改写词形 {changed} 条；补读音 {len(need_read)} 条；无法补音 {len(failed)} 条")
    for x in need_read[:8]:
        print(f"   {x['word']} -> {x['form']}")
        print(f"      {x['old_reading']}  =>  {x['new_reading']}")
    for x in failed[:8]:
        print(f"   [失败] {x['word']} -> {x['form']}")
    print("备份:", bak)


if __name__ == "__main__":
    main()
