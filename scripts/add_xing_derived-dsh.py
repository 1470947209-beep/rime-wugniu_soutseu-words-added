#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
add_xing_derived-dsh.py

把邢宴春词典里「无吴拼」的词条，按字表逐字拼出读音补进词库。
标注为「未校对」。

  · 每个字取字表首音（繁体优先，经简繁映射兜底）
  · 与现有词库重复的跳过
  · 含字表外字符的跳过，单独出清单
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
SIMP = Path(r"D:\Downloads\苏州方言\吴语学堂与叶氏词典\简繁映射-dsh.json")
REPORT = RIME / "邢宴春补入报告-dsh.json"

HAN = re.compile(r"[\u3400-\u9fff]")
WEIGHT = "1000"


def han(s):
    return "".join(HAN.findall(str(s or "")))


def main():
    chars, started = {}, False
    for ln in CHAR.read_text(encoding="utf-8").splitlines():
        if ln.strip() == "...":
            started = True
            continue
        if not started or "\t" not in ln or ln.lstrip().startswith("#"):
            continue
        p = ln.split("\t")
        if len(p) >= 2 and p[1].strip():
            chars.setdefault(p[0].strip(), re.sub(r"[0-9]", "", p[1].strip()))
    simp = json.loads(SIMP.read_text(encoding="utf-8")) if SIMP.exists() else {}

    def rd(c):
        if c in chars:
            return chars[c]
        t = simp.get(c)
        return chars.get(t) if t else None

    wl = WORD.read_text(encoding="utf-8").splitlines()
    cur = {han(l.split("\t")[0]) for l in wl
           if "\t" in l and not l.lstrip().startswith("#")}

    wb = openpyxl.load_workbook(SRC / "邢宴春苏州话语音词典220204.xlsx",
                                read_only=True, data_only=True)
    rows = list(wb.worksheets[0].iter_rows(min_row=2, values_only=True))
    wb.close()

    words = []
    for r in rows:
        if len(r) < 3 or not r[1]:
            continue
        if str(r[2] or "").strip():
            continue                      # 有读音的已在上一轮补过
        w = han(r[1])
        if len(w) >= 2:
            words.append(w)
    words = list(dict.fromkeys(words))

    added, missing, skipped = [], [], 0
    for w in words:
        if w in cur:
            skipped += 1
            continue
        rs = [rd(c) for c in w]
        if not all(rs):
            missing.append({"word": w, "missing": "".join(c for c, x in zip(w, rs) if not x)})
            continue
        added.append((w, " ".join(rs)))
        cur.add(w)

    out = list(wl)
    if out and out[-1].strip():
        out.append("")
    out.append("# === 七、邢宴春苏州话语音词典·无读音词条（未校对） ===")
    out.append("# 来源：邢宴春苏州话语音词典220204.xlsx 中「吴拼」列为空的词条")
    out.append("# 读音由字表逐字首音拼出，未经人工校对，仅供补全")
    out.append(f"# 新增 {len(added)} 条；与现有词库重复 {skipped} 条；"
               f"含字表外字符无法定音 {len(missing)} 条")
    out.append("")
    for w, p in added:
        out.append(f"{w}\t{p}\t{WEIGHT}")

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    bak = RIME / f"backup_{stamp}"
    bak.mkdir(exist_ok=True)
    shutil.copy2(WORD, bak / WORD.name)
    WORD.write_text("\n".join(out) + "\n", encoding="utf-8")

    report = {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "added": len(added),
        "skipped_duplicate": skipped,
        "missing_chars": len(missing),
        "missing_samples": missing[:50],
        "backup": str(bak),
    }
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "missing_samples"},
                     ensure_ascii=False, indent=2))
    print("字表外字样例:", [m["word"] for m in missing[:8]])


if __name__ == "__main__":
    main()
