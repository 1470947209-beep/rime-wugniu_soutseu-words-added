#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
add_excel_sources-dsh.py

把「予安苏州话资料整理」里的 Excel 补入 Rime 词库与字表。
按要求：不做校对，原样导入，仅注明来源。

  词库  wugniu_soutseu.words.dict.yaml
      五、邢宴春苏州话语音词典（吴拼列）
      六、苏州话词表修订 200629（「苏州方言研究」+「补充」两表）
  字表  wugniu_soutseu.dict.yaml
      外部字表补遗：一字一音、苏州话字表 22.04

去重规则：与现有词/字重复的跳过；同一来源内同词只取第一条。
"""
import json
import re
import shutil
from datetime import datetime
from pathlib import Path

import openpyxl

RIME = Path(r"C:\Users\Lenovo\Desktop\苏州吴语输入法")
WORD = RIME / "wugniu_soutseu.words.dict.yaml"
CHAR = RIME / "wugniu_soutseu.dict.yaml"
SRC = Path(r"C:\Users\Lenovo\Desktop\予安苏州话资料整理")
REPORT = RIME / "补入报告-dsh.json"

HAN = re.compile(r"[\u3400-\u9fff]")
WEIGHT = "1000"


def han(s):
    return "".join(HAN.findall(str(s or "")))


def clean_toneless(p):
    toks = []
    for t in str(p or "").split():
        t = re.sub(r"[0-9]", "", t)
        if re.fullmatch(r"[a-z]+", t):
            toks.append(t)
    return " ".join(toks)


def clean_toned(p):
    t = str(p or "").strip()
    return t if re.fullmatch(r"[a-z]+\d?", t) else ""


def main():
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    bak = RIME / f"backup_{stamp}"
    bak.mkdir(exist_ok=True)
    shutil.copy2(WORD, bak / WORD.name)
    shutil.copy2(CHAR, bak / CHAR.name)

    # ---------- 现有词 ----------
    wl = WORD.read_text(encoding="utf-8").splitlines()
    cur_words = {han(l.split("\t")[0]) for l in wl
                 if "\t" in l and not l.lstrip().startswith("#")}

    # ---------- 现有字 ----------
    cl = CHAR.read_text(encoding="utf-8").splitlines()
    cur_chars = {}
    for l in cl:
        if "\t" not in l or l.lstrip().startswith("#"):
            continue
        p = l.split("\t")
        if len(p) >= 2 and p[1].strip():
            cur_chars[p[0].strip()] = p[1].strip()

    # ---------- 来源一：邢宴春 ----------
    wb = openpyxl.load_workbook(SRC / "邢宴春苏州话语音词典220204.xlsx",
                                read_only=True, data_only=True)
    rows = list(wb.worksheets[0].iter_rows(min_row=2, values_only=True))
    wb.close()
    xing = []
    for r in rows:
        if len(r) < 4 or not r[1]:
            continue
        w = han(r[1])
        p = clean_toneless(r[2])
        if len(w) >= 2 and p and len(p.split()) == len(w):
            xing.append((w, p))

    # ---------- 来源二：词表修订 ----------
    wb = openpyxl.load_workbook(SRC / "苏州话词表修订200629.xlsx",
                                read_only=True, data_only=True)
    a = list(wb["苏州方言研究"].iter_rows(min_row=3, values_only=True))
    b = list(wb["补充"].iter_rows(min_row=2, values_only=True))
    wb.close()
    cibiao = []
    for r in a:
        w = han(r[2] or r[0])
        p = clean_toneless(r[3])
        if len(w) >= 2 and p and len(p.split()) == len(w):
            cibiao.append((w, p))
    for r in b:
        w = han(r[2] or r[1])
        p = clean_toneless(r[3])
        if len(w) >= 2 and p and len(p.split()) == len(w):
            cibiao.append((w, p))

    def dedupe(pairs, known):
        seen = set(known)
        out = []
        for w, p in pairs:
            if w in seen:
                continue
            seen.add(w)
            out.append((w, p))
        return out

    xing_new = dedupe(xing, cur_words)
    cibiao_new = dedupe(cibiao, cur_words | {w for w, _ in xing_new})

    # ---------- 字：一字一音 ----------
    wb = openpyxl.load_workbook(SRC / "一字一音.xlsx", read_only=True, data_only=True)
    chars_new = {}
    for r in wb.worksheets[0].iter_rows(min_row=2, values_only=True):
        if not r or not r[0]:
            continue
        c = han(r[0]); p = clean_toned(r[3])
        if len(c) == 1 and p and c not in cur_chars and c not in chars_new:
            chars_new[c] = p
    wb.close()

    # ---------- 字：字表 22.04 ----------
    wb = openpyxl.load_workbook(SRC / "苏州话字表22.04.xlsx", read_only=True, data_only=True)
    for ws in wb.worksheets:
        for r in ws.iter_rows(min_row=2, values_only=True):
            if len(r) < 3:
                continue
            c = han(r[0]) or han(r[1])
            p = clean_toned(r[2])
            if len(c) == 1 and p and c not in cur_chars and c not in chars_new:
                chars_new[c] = p
    wb.close()

    # ---------- 写词库 ----------
    out = list(wl)
    if out and out[-1].strip():
        out.append("")
    out.append("# === 五、邢宴春苏州话语音词典（外部补入，未校对） ===")
    out.append("# 来源：邢宴春苏州话语音词典220204.xlsx「吴拼」列")
    out.append(f"# 新增 {len(xing_new)} 条；与现有词库重复的已跳过")
    out.append("")
    for w, p in xing_new:
        out.append(f"{w}\t{p}\t{WEIGHT}")

    out.append("")
    out.append("# === 六、苏州话词表修订 200629（外部补入，未校对） ===")
    out.append("# 来源：苏州话词表修订200629.xlsx「苏州方言研究」「补充」两工作表")
    out.append(f"# 新增 {len(cibiao_new)} 条；与现有词库及上一节重复的已跳过")
    out.append("")
    for w, p in cibiao_new:
        out.append(f"{w}\t{p}\t{WEIGHT}")
    WORD.write_text("\n".join(out) + "\n", encoding="utf-8")

    # ---------- 写字表 ----------
    out = list(cl)
    if out and out[-1].strip():
        out.append("")
    out.append("# === 外部字表补遗（未校对） ===")
    out.append("# 来源：一字一音.xlsx、苏州话字表22.04.xlsx；仅收录现有字表没有的字")
    out.append(f"# 新增 {len(chars_new)} 字")
    out.append("")
    for c, p in chars_new.items():
        out.append(f"{c}\t{p}")
    CHAR.write_text("\n".join(out) + "\n", encoding="utf-8")

    report = {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "xing_total_with_reading": len(xing),
        "xing_added": len(xing_new),
        "cibiao_total_with_reading": len(cibiao),
        "cibiao_added": len(cibiao_new),
        "chars_added": len(chars_new),
        "backup": str(bak),
    }
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
