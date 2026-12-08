#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
reorder_words-dsh.py
按《苏州市方言志》原书顺序重排手工校对底本，并补回原书分类标签。

输入：
  底本   backup_20261205_195616/wugniu_soutseu.words.dict.yaml（用户手工校对）
  词表   04_特殊地名与方言词语_vocab.json（category / subcategory / 顺序）
  全文   01_全文转写_苏州市方言志.md（给词表未收的词定位）

输出：
  重排后的 wugniu_soutseu.words.dict.yaml
  两读清单-dsh.json
  重排报告-dsh.md

规则：
  1. 地名段原样保留，不动。
  2. 方志词条按「大类 → 小节 → 原书出现顺序」分组，每组前加注释标签。
  3. 词表未收、但全文能定位的词，按首次出现行归入最近的小节。
  4. 两处都定位不到的，集中放到文末「未在原书定位」。
  5. 读音与权重一字不改；同一词的多个读音保持相邻。
"""
import json
import re
import shutil
from collections import OrderedDict
from datetime import datetime
from pathlib import Path

RIME = Path(r"C:\Users\Lenovo\Desktop\苏州吴语输入法")
BASE = RIME / "backup_20261205_195616" / "wugniu_soutseu.words.dict.yaml"
LIVE = RIME / "wugniu_soutseu.words.dict.yaml"
SRC = Path(r"D:\Downloads\苏州方言\苏州市方言志_整理")
VOCAB = SRC / "04_特殊地名与方言词语_vocab.json"
MD = SRC / "01_全文转写_苏州市方言志.md"
OUT = Path(r"D:\Downloads\苏州方言\吴语学堂与叶氏词典")

HAN = re.compile(r"[\u3400-\u9fff]")


def norm(w: str) -> str:
    w = re.sub(r"[（(][^）)]*[）)]", "", w or "")
    w = re.sub(r"\[[^\]]*\]", "", w)
    return "".join(HAN.findall(w))


def main():
    # ---------- 读底本 ----------
    lines = BASE.read_text(encoding="utf-8").splitlines()
    header, sections = [], []
    cur = None
    for ln in lines:
        if ln.startswith("# ==="):
            cur = {"title": ln, "lines": []}
            sections.append(cur)
            continue
        if cur is None:
            header.append(ln)
        else:
            cur["lines"].append(ln)

    place_sec = sections[0]
    fangzhi_sec = sections[1]

    rows = []
    for ln in fangzhi_sec["lines"]:
        if "\t" in ln and not ln.lstrip().startswith("#"):
            p = ln.split("\t")
            if len(p) >= 2:
                rows.append((p[0].strip(), p[1].strip(), p[2].strip() if len(p) > 2 else ""))

    print(f"底本：地名段 {len([l for l in place_sec['lines'] if '\t' in l])} 行 / "
          f"方志段 {len(rows)} 行")

    # ---------- 读词表顺序 ----------
    vocab = json.loads(VOCAB.read_text(encoding="utf-8"))["dialect_vocabulary"]
    order = {}          # word -> (seq, category, subcategory)
    sub_order = []      # [(category, subcategory)] 按出现顺序
    seen_sub = set()
    def word_keys(raw: str):
        """从一个词表条目里拆出所有可用词形：
        竖线分隔的同义写法、破折号前的谜面、括注前的本体。"""
        out = []
        for part in re.split(r"[|｜]", raw or ""):
            for seg in re.split(r"——|—|:", part):
                w = norm(seg)
                if w and w not in out:
                    out.append(w)
        return out

    for i, x in enumerate(vocab):
        cat, sub = x.get("category", ""), x.get("subcategory", "")
        if (cat, sub) not in seen_sub:
            seen_sub.add((cat, sub))
            sub_order.append((cat, sub))
        for w in word_keys(x["word"]):
            if w not in order:
                order[w] = (i, cat, sub)

    # ---------- 读全文，给未收录词定位 ----------
    md = MD.read_text(encoding="utf-8").splitlines()
    headings = []       # (line_no, level, text)
    for i, ln in enumerate(md, 1):
        m = re.match(r"^(#{2,5})\s+(.*)$", ln)
        if m:
            headings.append((i, len(m.group(1)), m.group(2).strip()))

    base_words = list(OrderedDict.fromkeys(r[0] for r in rows))
    first_line = {}
    for w in base_words:
        if w in order:
            continue
        for i, ln in enumerate(md, 1):
            if w in ln:
                first_line[w] = i
                break

    def heading_for(line_no):
        cur_h = ("", "")
        for ln_no, lvl, text in headings:
            if ln_no > line_no:
                break
            if lvl == 2:
                cur_h = (text, "")
            elif lvl in (3, 4):
                cur_h = (cur_h[0], text)
        return cur_h

    # ---------- 分桶 ----------
    buckets = OrderedDict()     # (cat, sub) -> [word...]
    for cat, sub in sub_order:
        buckets[(cat, sub)] = []

    unmatched_in_text = []      # (line, word) 词表未收但全文可见
    lost = []                   # 全文也没有

    for w in base_words:
        if w in order:
            _, cat, sub = order[w]
            buckets.setdefault((cat, sub), []).append(w)
        elif w in first_line:
            unmatched_in_text.append((first_line[w], w))
        else:
            lost.append(w)

    unmatched_in_text.sort()

    # ---------- 生成正文 ----------
    by_word = {}
    for r in rows:
        by_word.setdefault(r[0], []).append(r)

    out = []
    out.extend(header)
    out.append(place_sec["title"])
    out.extend(place_sec["lines"])
    out.append("")
    out.append("# === 三、《苏州市方言志》全量方言词语、熟语与高频口语 ===")
    out.append("# 顺序依原书；标签为原书分类。读音与权重沿用底本，未作改动。")

    written = 0
    cur_cat = None
    for (cat, sub), words in buckets.items():
        if not words:
            continue
        if cat != cur_cat:
            out.append("")
            out.append(f"# ======== {cat} ========")
            cur_cat = cat
        out.append("")
        label = f"# --- {sub} ---" if sub else "# --- （无小节） ---"
        out.append(label)
        for w in words:
            for r in by_word.get(w, []):
                out.append(f"{r[0]}\t{r[1]}\t{r[2]}")
                written += 1

    if unmatched_in_text:
        out.append("")
        out.append("# ======== 词表未收（全文可见，待人工定位） ========")
        out.append("# 这些词出现在《苏州市方言志》全文中，但不是分类词表的词条，")
        out.append("# 多为例句、语法说明里的用法，无法可靠归入原书小节，故集中于此。")
        out.append("")
        for ln_no, w in unmatched_in_text:
            for r in by_word.get(w, []):
                out.append(f"{r[0]}\t{r[1]}\t{r[2]}")
                written += 1

    if lost:
        out.append("")
        out.append("# ======== 全文亦无（来源待查） ========")
        out.append("# 方志词表与全文转写中都找不到，可能来自他书或手工添加。")
        out.append("")
        for w in lost:
            for r in by_word.get(w, []):
                out.append(f"{r[0]}\t{r[1]}\t{r[2]}")
                written += 1

    text = "\n".join(out) + "\n"

    # ---------- 校验 ----------
    assert written == len(rows), f"写出条数 {written} != 输入 {len(rows)}"

    # ---------- 写文件 ----------
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    bak = RIME / f"backup_{stamp}"
    bak.mkdir(exist_ok=True)
    shutil.copy2(LIVE, bak / LIVE.name)
    LIVE.write_text(text, encoding="utf-8")

    # ---------- 两读清单 ----------
    dual = [(w, rs) for w, rs in by_word.items() if len(rs) > 1]
    dual.sort(key=lambda x: -len(x[1]))
    payload = {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "source": str(BASE),
        "dual_reading_words": [
            {"word": w, "count": len(rs),
             "readings": [{"reading": r[1], "weight": r[2]} for r in rs]}
            for w, rs in dual
        ],
    }
    (OUT / "两读清单-dsh.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    report = [
        "# 词库按原书顺序重排报告",
        "",
        f"> 生成：{datetime.now():%Y-%m-%d %H:%M}　|　后缀 `-dsh`",
        f"> 底本：`{BASE.name}`（地名 {len([l for l in place_sec['lines'] if chr(9) in l])} 行 + 方志 {len(rows)} 行）",
        f"> 输出：`{LIVE}`",
        "",
        "## 一、定位结果",
        "",
        "| 类别 | 词数 | 处理 |",
        "|---|---:|---|",
        f"| 方志词表可精确定位 | {len([w for w in base_words if w in order])} | 按词表顺序归入小节 |",
        f"| 词表未收、全文可见 | {len(unmatched_in_text)} | 集中在文末「词表未收」块 |",
        f"| 全文亦无 | {len(lost)} | 集中在文末「全文亦无」块 |",
        "",
        "## 二、分类标签",
        "",
        f"共 {len([k for k, v in buckets.items() if v])} 个小节，按原书顺序排列。",
        "",
        "## 三、非地名两读",
        "",
        f"共 **{len(dual)} 个词**存在两条及以上读音，详见 `两读清单-dsh.json`。",
        "",
        "| 词 | 条数 | 读音 |",
        "|---|---:|---|",
    ]
    for w, rs in dual[:40]:
        report.append(f"| {w} | {len(rs)} | {' / '.join(r[1] for r in rs)} |")
    if len(dual) > 40:
        report.append(f"| … | | 其余 {len(dual) - 40} 个见 JSON |")
    report += ["", "## 四、未定位清单", ""]
    report += [f"- {w}" for w in lost]
    (OUT / "重排报告-dsh.md").write_text("\r\n".join(report), encoding="utf-8")

    print(f"写出 {written} 行；小节 {len([k for k, v in buckets.items() if v])} 个；"
          f"未定位 {len(lost)} 词；两读 {len(dual)} 词")
    print("备份：", bak)


if __name__ == "__main__":
    main()
