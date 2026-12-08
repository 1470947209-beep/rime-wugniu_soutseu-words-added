#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_merged-dsh.py

把《苏州市方言志》词库与叶氏两书词表合并成一个 Rime 词典。

结构
  一、苏州特殊地名（三源归并，俗读 5000 / 本读 2000）
  二、《苏州市方言志》
  三、叶氏词表·各有（仅词典 / 仅第九章）
  四、叶氏词表·共有

规则
  · 方志里与叶氏重合的词条，权重个位数统一改为 5（如 1500 -> 1505）。
  · 叶氏与方志重合的不再重复收录（由上面的 +5 标记体现）。
  · 叶氏各有 1000，共有 1100。
  · 第九章的读音由 IPA 反推（映射表取自词典自身的 pinyin/ipa 对齐）；
    反推失败的退回字表逐字首音。
"""
import json
import re
import unicodedata
from collections import OrderedDict
from datetime import datetime
from pathlib import Path

RIME = Path(r"C:\Users\Lenovo\Desktop\苏州吴语输入法")
BASE = RIME / "苏州市方言志词库-dsh.yaml"
OUT_DICT = RIME / "wugniu_soutseu.words.dict.yaml"
CHAR = RIME / "wugniu_soutseu.dict.yaml"
A_JSON = Path(r"D:\Downloads\苏州方言\吴语学堂与叶氏词典\叶氏苏州方言词典_地名已精校版.json")
B_JSON = Path(r"D:\Downloads\苏州方言\叶氏苏州方言志\叶氏苏州方言志_第九章分类词表_精校版.json")
SIMP = Path(r"D:\Downloads\苏州方言\吴语学堂与叶氏词典\简繁映射-dsh.json")
REPORT = RIME / "合并报告-dsh.json"

HAN = re.compile(r"[\u3400-\u9fff]")
W_A_ONLY, W_B_ONLY, W_BOTH = "1000", "1000", "1100"


def han(w):
    return "".join(HAN.findall(w or ""))


def clean_word(w):
    w = (w or "").strip()
    w = w.lstrip("—–-□ ")
    w = re.sub(r"<[^>]+>", "", w)
    w = re.sub(r"[（(][^）)]*[）)]", "", w)
    w = re.sub(r"\[[^\]]*\]", "", w)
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


def norm_ipa(s):
    s = unicodedata.normalize("NFC", s or "")
    for bad in ("\u02bb", "\u02bc", "\u02c8", "'", "ʼ", "‘", "’"):
        s = s.replace(bad, "ʰ")
    s = s.replace("ɑ", "a").replace("ᴇ", "e").replace("ɪ", "i")
    return s


def ipa_syls(s):
    s = norm_ipa((s or "").strip().strip("/"))
    out = []
    for t in re.split(r"[\s\-]+", s):
        t = re.sub(r"[0-9˥˦˧˨˩]", "", t).strip()
        if t and HAN.match(t) is None and not re.match(r"^[，。、,.;；]+$", t):
            out.append(t)
    return out


def sanitize_reading(s):
    """只保留纯字母音节（去掉汉字/括注/数字残留）。"""
    toks = []
    for t in (s or "").split():
        t = re.sub(r"[0-9]", "", t).strip()
        if re.fullmatch(r"[a-z]+", t):
            toks.append(t)
    return " ".join(toks)


def main():
    chars = load_chars()
    simp = json.loads(SIMP.read_text(encoding="utf-8")) if SIMP.exists() else {}

    def char_read(ch):
        if ch in chars:
            return chars[ch][0]
        t = simp.get(ch)
        if t and t in chars:
            return chars[t][0]
        return None

    def from_chars(word):
        out = []
        for c in HAN.findall(word):
            r = char_read(c)
            if not r:
                return None
            out.append(r)
        return " ".join(out)

    # ---------- 词典 ----------
    a = json.loads(A_JSON.read_text(encoding="utf-8"))
    a_recs, a_place = [], []
    seen_a = set()
    # 地名词块：词典里从「碧凤坊」起直到末尾，共 50 条
    place_start = next((i for i, e in enumerate(a) if e.get("word") == "碧凤坊"), None)
    if place_start is None:
        place_start = len(a)

    for i, e in enumerate(a):
        w = clean_word(e.get("word"))
        hw = han(w)
        if len(hw) < 2 or hw in seen_a:
            continue
        pinyin = sanitize_reading(e.get("pinyin"))
        rec = {"word": w, "reading": pinyin, "gloss": (e.get("definition") or "")[:60]}
        if i >= place_start:
            parts = [sanitize_reading(x) for x in (e.get("pinyin") or "").split("/")]
            rec["su"] = parts[0] if parts else ""
            rec["ben"] = parts[1] if len(parts) > 1 else ""
            a_place.append(rec)
        if pinyin and len(pinyin.split()) != len(hw):
            pinyin = from_chars(w) or ""
            rec["reading"] = pinyin
        if pinyin:
            seen_a.add(hw)
            a_recs.append(rec)

    # ---------- 第九章 ----------
    b = json.loads(B_JSON.read_text(encoding="utf-8"))
    m = {}
    for e in a:
        py_ = [re.sub(r"[0-9]", "", t) for t in (e.get("pinyin") or "").split()]
        ip = ipa_syls(e.get("ipa"))
        if len(py_) == len(ip) and all(py_):
            for x, y in zip(py_, ip):
                m.setdefault(y, {})
                m[y][x] = m[y].get(x, 0) + 1
    ipa_map = {k: max(v, key=v.get) for k, v in m.items()}

    b_recs, seen_b, b_fallback = [], set(), 0
    for e in b:
        w = clean_word(e.get("word"))
        hw = han(w)
        if len(hw) < 2 or hw in seen_b:
            continue
        ip = ipa_syls(e.get("ipa"))
        reading = " ".join(ipa_map[x] for x in ip) if ip and all(x in ipa_map for x in ip) else ""
        if not reading or len(reading.split()) != len(hw):
            reading = from_chars(w) or ""
            b_fallback += 1 if reading else 0
        if not reading or len(reading.split()) != len(hw):
            continue
        seen_b.add(hw)
        b_recs.append({"word": w, "reading": reading,
                       "gloss": (e.get("note") or e.get("category") or "")[:60]})

    # ---------- 方志底本 ----------
    header, place_lines, fz_entries = [], [], []
    cur = None
    for ln in BASE.read_text(encoding="utf-8").splitlines():
        if ln.startswith("# === "):
            cur = ln
            if "特殊地名" in cur:
                place_lines.append(ln)
            else:
                fz_entries.append(ln)
            continue
        if cur is None:
            header.append(ln)
        elif "特殊地名" in cur:
            place_lines.append(ln)
        else:
            fz_entries.append(ln)

    fz_rows = [ln for ln in fz_entries if "\t" in ln and not ln.lstrip().startswith("#")]
    fz_other = [ln for ln in fz_entries
                if not ("\t" in ln and not ln.lstrip().startswith("#"))
                and not ln.startswith("# === ")]

    fz_words = {han(ln.split("\t")[0]) for ln in fz_rows}
    a_set = {han(r["word"]) for r in a_recs}
    b_set = {han(r["word"]) for r in b_recs}

    # ---------- 地名 ----------
    place_words = {han(ln.split("\t")[0]) for ln in place_lines if "\t" in ln}
    new_place = []
    for r in a_place:
        hw = han(r["word"])
        if hw in place_words or hw in fz_words:
            continue
        su = r.get("su") or r["reading"]
        if not su or len(su.split()) != len(hw):
            su = from_chars(r["word"]) or ""
        if not su:
            continue
        new_place.append(f"{r['word']}\t{su}\t5000")
        ben = r.get("ben") or ""
        if not ben or len(ben.split()) != len(hw):
            ben = from_chars(r["word"]) or ""
        if ben and ben != su:
            new_place.append(f"{r['word']}\t{ben}\t2000")
        place_words.add(hw)

    # ---------- 方志：重合 +5（保持原有小节与词条的先后顺序）----------
    marked = 0
    fz_out = []
    for ln in fz_entries:
        if ln.startswith("# === "):
            continue                      # 旧的段标题由新头部替代
        if "\t" not in ln or ln.lstrip().startswith("#"):
            fz_out.append(ln)
            continue
        p = ln.split("\t")
        if len(p) < 3:
            fz_out.append(ln)
            continue
        hw = han(p[0])
        if hw in a_set or hw in b_set:
            wt = p[2].strip()
            if wt.isdigit():
                wt = wt[:-1] + "5"
                marked += 1
            fz_out.append(f"{p[0]}\t{p[1]}\t{wt}")
        else:
            fz_out.append(ln)

    # ---------- 叶氏各有/共有 ----------
    def emit(recs, weight):
        return [f"{r['word']}\t{r['reading']}\t{weight}" for r in recs]

    excl = fz_words | place_words
    a_only = [r for r in a_recs if han(r["word"]) not in (b_set | excl)]
    b_only = [r for r in b_recs if han(r["word"]) not in (a_set | excl)]
    both = [r for r in a_recs if han(r["word"]) in b_set and han(r["word"]) not in excl]

    # ---------- 生成 ----------
    tail_comment = []
    if "..." in header:
        tail_comment = header[header.index("...") + 1:]
    head = [
        "# Rime dictionary",
        "# encoding: utf-8",
        "# 苏州话方言词库：三源合并",
        "#   《苏州市方言志》全本  +  《叶氏苏州方言词典》  +  《叶氏苏州方言志》第九章分类词表",
        "# 结构：",
        "#   一、苏州特殊地名：实际读音 5000 / 字面逐字读音 2000",
        "#   二、《苏州市方言志》：与叶氏两书重合的词条，权重个位数统一改为 5",
        "#   三、叶氏词表·各有：仅词典 1000 / 仅志 1000",
        "#   四、叶氏词表·共有：两书皆有 1100",
        "---",
        "name: wugniu_soutseu.words",
        'version: "2026.12.06"',
        "sort: by_weight",
        "use_preset_vocabulary: false",
        "...",
    ] + tail_comment

    out = list(head)
    out += place_lines
    out += new_place
    out.append("")
    out.append("# === 二、《苏州市方言志》 ===")
    out += fz_out
    out.append("# === 三、叶氏词表·各有 ===")
    out.append("# --- 仅《叶氏苏州方言词典》 ---")
    out += emit(a_only, W_A_ONLY)
    out.append("# --- 仅《叶氏苏州方言志》第九章 ---")
    out += emit(b_only, W_B_ONLY)
    out.append("# === 四、叶氏词表·共有 ===")
    out += emit(both, W_BOTH)

    OUT_DICT.write_text("\n".join(out) + "\n", encoding="utf-8")

    report = {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "place_existing": len(place_lines),
        "place_added_lines": len(new_place),
        "fangzhi_rows": len(fz_rows),
        "fangzhi_marked_5": marked,
        "a_only": len(a_only), "b_only": len(b_only), "both": len(both),
        "b_reading_fallback": b_fallback,
        "ipa_map_size": len(ipa_map),
        "total_rows": len(place_lines) + len(new_place) + len(fz_rows)
                       + len(a_only) + len(b_only) + len(both),
    }
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
