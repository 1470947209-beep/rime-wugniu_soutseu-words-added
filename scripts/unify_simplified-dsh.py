#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
unify_simplified-dsh.py

把词库统一为简体。

繁->简 字典来源（按优先级合并）：
  1. 苏州话字表22.04.xlsx 的「繁體 / 简体」两列    2,445 对
  2. .NET StrConv 繁转简                            831 对
  3. 简繁映射-dsh.json 反查                          1,075 对

规则：
  · 只改字形，不改读音、不改顺序
  · 转后同词同音重复的只保留第一条
  · 写入前自动备份
"""
import json
import re
import shutil
from datetime import datetime
from pathlib import Path

RIME = Path(r"C:\Users\Lenovo\Desktop\苏州吴语输入法")
WORD = RIME / "wugniu_soutseu.words.dict.yaml"
T2S_MAIN = Path(r"C:\Users\Lenovo\AppData\Local\Temp\dsh_t2s_b.json")
T2S_VB = Path(r"C:\Users\Lenovo\AppData\Local\Temp\dsh_t2s.json")
SIMP = Path(r"D:\Downloads\苏州方言\吴语学堂与叶氏词典\简繁映射-dsh.json")
REPORT = RIME / "繁简统一报告-dsh.json"


def main():
    t2s = {}
    # 3. 最弱：简繁映射反查
    if SIMP.exists():
        for s, t in json.loads(SIMP.read_text(encoding="utf-8")).items():
            if s != t:
                t2s.setdefault(t, s)
    # 2. StrConv
    if T2S_VB.exists():
        for t, s in json.loads(T2S_VB.read_text(encoding="utf-8")).items():
            t2s[t] = s
    # 1. 最强：字表22.04 的对照列
    if T2S_MAIN.exists():
        for t, s in json.loads(T2S_MAIN.read_text(encoding="utf-8")).items():
            t2s[t] = s

    def conv(w):
        return "".join(t2s.get(c, c) for c in w)

    lines = WORD.read_text(encoding="utf-8").splitlines()
    out, seen = [], set()
    converted = dropped = 0
    samples = []
    for ln in lines:
        if "\t" not in ln or ln.lstrip().startswith("#"):
            out.append(ln)
            continue
        p = ln.split("\t")
        if len(p) < 3:
            out.append(ln)
            continue
        w, r, wt = p[0], p[1], p[2]
        nw = conv(w)
        if nw != w:
            converted += 1
            if len(samples) < 10:
                samples.append([w, nw])
        key = (nw, r)
        if key in seen:
            dropped += 1
            continue
        seen.add(key)
        out.append(ln if nw == w else f"{nw}\t{r}\t{wt}")

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    bak = RIME / f"backup_{stamp}"
    bak.mkdir(exist_ok=True)
    shutil.copy2(WORD, bak / WORD.name)
    WORD.write_text("\n".join(out) + "\n", encoding="utf-8")

    report = {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "map_size": len(t2s),
        "converted": converted,
        "dropped_duplicates": dropped,
        "samples": samples,
        "backup": str(bak),
    }
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
