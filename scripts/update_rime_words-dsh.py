#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
update_rime_words-dsh.py
用《叶氏苏州方言词典（地名已精校版）》与《叶氏苏州方言志·第九章（精校版）》
更新苏州话 Rime 输入法词库（wugniu_soutseu.words.dict.yaml）。

规则：
  1. 地名以「地名已精校版」为准，同时提供【俗读】与【本读】两条：
       俗读 = 精校版给出的实际地名读音（权重 5000）
       本读 = 逐字取字表读音拼接（权重 2000；与俗读相同则只留一条）
  2. 新增词语只保留唯一读音，用于覆盖旧词库中的推测读音。
  3. 读音一律去调，不比较声调。
  4. 出现「字表没有的字」或「字表没有的读音」时写入校对报告。
  5. 整体架构不变：保留原文件头部与既有分段，新增词条集中放入新分段。

用法：
    python update_rime_words-dsh.py --dry-run          # 只统计，不写文件
    python update_rime_words-dsh.py                    # 正式执行（自动备份）
    python update_rime_words-dsh.py --src-a X.json --src-b Y.json --rime-dir DIR
"""

import argparse
import json
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path

# ---------------------------------------------------------------- 默认路径
DEFAULT_RIME = Path(r"C:\Users\Lenovo\Desktop\苏州吴语输入法")
DEFAULT_A = Path(r"D:\Downloads\苏州方言\吴语学堂与叶氏词典\叶氏苏州方言词典_地名已精校版.json")
DEFAULT_B = Path(r"D:\Downloads\苏州方言\叶氏苏州方言志\叶氏苏州方言志_第九章分类词表_精校版.json")
DEFAULT_OUT = Path(r"D:\Downloads\苏州方言\吴语学堂与叶氏词典")

HAN = re.compile(r"[\u3400-\u9fff]")
TONE_DIGIT = re.compile(r"[0-9]")
# 叶氏五度调值符号
TONE_MARK = re.compile(r"[˥˦˧˨˩]")
# 需要从音节首尾剥掉的标点/杂符
JUNK = "。，、；;,.（）()[]【】「」{}·•"


def is_han(ch: str) -> bool:
    return bool(HAN.match(ch))


def toneless(reading: str) -> str:
    """去掉声调数字与连调符号，返回无声调读音。"""
    r = TONE_DIGIT.sub("", reading or "")
    r = r.replace("-", "").replace("–", "").replace("—", "")
    return r.strip()


def norm_ipa_syllable(s: str) -> str:
    """归一化单个 IPA 音节：去调值、统一送气与低元音符号、剥标点。"""
    s = (s or "").strip()
    s = s.replace("ʻ", "ʰ").replace("ʼ", "ʰ").replace("ʽ", "ʰ")
    s = TONE_MARK.sub("", s)
    s = TONE_DIGIT.sub("", s)
    s = s.replace("-", "").replace("–", "").replace("—", "")
    s = s.replace("ɑ", "a")
    s = s.strip(JUNK)
    return s


def sanitize_reading(tokens):
    """清洗读音 token：去掉括注、取「或」前的主读音、剥掉非字母残留。"""
    out = []
    for t in tokens:
        if not t:
            continue
        t = re.split(r"[（(]", str(t))[0]      # 「ngeu(或gnieu)」→「ngeu」
        t = re.sub(r"[^a-z]", "", t.lower())   # 去逗号、括号、省略号等
        if t:
            out.append(t)
    return out


PAREN = re.compile(r"[（(][^）)]*[）)]")
PLACEHOLDERS = "～…—*"


def clean_word(w: str) -> str:
    """去掉词头里的括注、占位符、星号与空白，只保留可输入词形。"""
    w = PAREN.sub("", w or "")
    for ch in PLACEHOLDERS:
        w = w.replace(ch, "")
    w = re.sub(r"\s+", "", w)
    return w


def clean_ipa(ipa: str) -> str:
    """去掉 IPA 里的括注部分（原书用括注表示可省音节）。"""
    return PAREN.sub(" ", ipa or "")



def ipa_syllables(ipa: str):
    """把整条 IPA 拆成归一化音节列表。"""
    body = (ipa or "").strip()
    body = body.strip("/").strip()
    if not body or body == "":
        return []
    parts = re.split(r"\s+", body)
    out = []
    for p in parts:
        n = norm_ipa_syllable(p)
        if n:
            out.append(n)
    return out


# ---------------------------------------------------------------- 读取字表
def load_char_table(path: Path):
    """返回 (char -> [读音...], 音节集合, 原始行数)。"""
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()
    try:
        sep = lines.index("...")
    except ValueError:
        raise SystemExit(f"[错误] 字表中找不到 '...' 分隔符: {path}")

    chars = {}
    syllables = set()
    for ln in lines[sep + 1:]:
        if not ln.strip() or ln.lstrip().startswith("#"):
            continue
        if "\t" not in ln:
            continue
        parts = ln.split("\t")
        ch = parts[0].strip()
        if len(parts) < 2 or not ch:
            continue
        rd = parts[1].strip()
        if not rd:
            continue
        chars.setdefault(ch, [])
        if rd not in chars[ch]:
            chars[ch].append(rd)
        syllables.add(toneless(rd))
    return chars, syllables, len(lines)


# ---------------------------------------------------------------- 读取词库
def load_word_dict(path: Path):
    """
    返回 dict：
      header   : 头部行（含 '...' 及其后的空行）
      sections : [ {title: str|None, lines: [原始行...]} ]
    """
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()
    try:
        sep = lines.index("...")
    except ValueError:
        raise SystemExit(f"[错误] 词库中找不到 '...' 分隔符: {path}")

    header = lines[: sep + 1]
    body = lines[sep + 1:]

    sections = []
    cur = {"title": None, "lines": []}
    for ln in body:
        if ln.startswith("# ==="):
            sections.append(cur)
            cur = {"title": ln.strip(), "lines": []}
        else:
            cur["lines"].append(ln)
    sections.append(cur)

    # 去掉纯空的首段
    if not any(l.strip() for l in sections[0]["lines"]):
        sections.pop(0)

    # 幂等：丢弃上次自动生成的第四段（不论标题是「叶氏精校版新增词」还是「叶氏两书新增词」）
    sections = [s for s in sections
                if not (s["title"] and "新增词" in s["title"])]
    return {"header": header, "sections": sections}


def load_place_ref(path):
    """读取参考词库（原始版）的地名段，返回 {词: {"5000": [...], "2000": [...]}}。"""
    out = {}
    p = Path(path) if path else None
    if not p or not p.exists():
        return out
    sec = -1
    for ln in p.read_text(encoding="utf-8").splitlines():
        if ln.startswith("# ==="):
            sec += 1
            continue
        if sec != 0 or "\t" not in ln or ln.lstrip().startswith("#"):
            continue
        parts = ln.split("\t")
        if len(parts) < 2:
            continue
        w, r = parts[0].strip(), parts[1].strip()
        wt = parts[2].strip() if len(parts) > 2 else "1000"
        if w and r:
            out.setdefault(w, {}).setdefault(wt, []).append(r)
    return out


def parse_entry(line: str):
    """把 '词\t读音\t权重' 解析为三元组；非法行返回 None。"""
    if not line.strip() or line.lstrip().startswith("#"):
        return None
    parts = line.split("\t")
    if len(parts) < 2:
        return None
    word = parts[0].strip()
    reading = parts[1].strip()
    weight = parts[2].strip() if len(parts) >= 3 else "1000"
    if not word or not reading:
        return None
    return word, reading, weight


# ---------------------------------------------------------------- IPA→吴拼
def build_ipa_map(src_a):
    """
    用「地名已精校版」里同时有 pinyin 与 ipa 的条目反推 ipa 音节 → 吴拼音节。
    返回 (best_map, pair_count_total)
    """
    pair_counts = {}
    total = 0
    for e in src_a:
        word = (e.get("word") or "").strip()
        pin = (e.get("pinyin") or "").strip()
        ipa = (e.get("ipa") or "").strip()
        if not word or not pin or not ipa:
            continue
        first_pin = pin.split("/")[0].strip()
        ps = [toneless(x) for x in re.split(r"\s+", first_pin) if x.strip()]
        is_ = ipa_syllables(ipa.split(";")[0])
        if not ps or len(ps) != len(is_):
            continue
        total += 1
        for a, b in zip(is_, ps):
            if not a or not b:
                continue
            pair_counts.setdefault(a, {})
            pair_counts[a][b] = pair_counts[a].get(b, 0) + 1

    best = {}
    for ipa_syl, cand in pair_counts.items():
        best[ipa_syl] = max(cand.items(), key=lambda kv: kv[1])
    return {k: v[0] for k, v in best.items()}, total


# ---------------------------------------------------------------- 主流程
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rime-dir", default=str(DEFAULT_RIME))
    ap.add_argument("--src-a", default=str(DEFAULT_A))
    ap.add_argument("--src-b", default=str(DEFAULT_B))
    ap.add_argument("--out-dir", default=str(DEFAULT_OUT))
    ap.add_argument("--simp-trad", default=str(DEFAULT_OUT / "简繁映射-dsh.json"))
    ap.add_argument("--ref-word-dict", default="",
                    help="参考词库（原始版）；默认取 backup_* 中最早的一份，用于地名俗读/本读者基准")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--new-weight", default="1000")
    args = ap.parse_args()

    rime = Path(args.rime_dir)
    if not args.ref_word_dict:
        baks = sorted(p for p in rime.glob("backup_*") if p.is_dir())
        if baks:
            args.ref_word_dict = str(baks[0] / "wugniu_soutseu.words.dict.yaml")
    char_path = rime / "wugniu_soutseu.dict.yaml"
    word_path = rime / "wugniu_soutseu.words.dict.yaml"
    src_a_path = Path(args.src_a)
    src_b_path = Path(args.src_b)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    for p in (char_path, word_path, src_a_path, src_b_path):
        if not p.exists():
            raise SystemExit(f"[错误] 文件不存在: {p}")

    print(f"[1/7] 读取字表: {char_path.name}")
    chars, syllables, char_lines = load_char_table(char_path)
    print(f"      单字 {len(chars)} 个，音节 {len(syllables)} 个")

    # 简繁映射（字表为繁体，数据源为简体）
    map_path = Path(args.simp_trad)
    simp_trad = {}
    if map_path.exists():
        simp_trad = json.loads(map_path.read_text(encoding="utf-8"))
        print(f"      简繁映射 {len(simp_trad)} 条: {map_path.name}")
    else:
        print(f"      [警告] 未找到简繁映射 {map_path}，繁体字可能被误报为缺字")

    def resolve_char(ch: str):
        """简体字若不在（繁体）字表，尝试映射为繁体再查。"""
        if ch in chars:
            return ch
        t = simp_trad.get(ch)
        if t and t in chars:
            return t
        return None

    print(f"[2/7] 读取词库: {word_path.name}")
    wd = load_word_dict(word_path)
    existing = {}          # word -> list[(reading, weight, section_idx, line_idx)]
    for si, sec in enumerate(wd["sections"]):
        for li, ln in enumerate(sec["lines"]):
            pe = parse_entry(ln)
            if pe:
                w, r, wt = pe
                existing.setdefault(w, []).append((r, wt, si, li))
    print(f"      现有词条 {sum(len(v) for v in existing.values())} 行 / 唯一词 {len(existing)}")

    print(f"[3/7] 读取数据源")
    src_a = json.loads(src_a_path.read_text(encoding="utf-8"))
    src_b = json.loads(src_b_path.read_text(encoding="utf-8"))
    print(f"      地名已精校版 {len(src_a)} 条；第九章 {len(src_b)} 条")

    print(f"[4/7] 反推 IPA→吴拼 音节映射")
    ipa_map, pair_total = build_ipa_map(src_a)
    print(f"      由 {pair_total} 条对齐样本推出 {len(ipa_map)} 个音节映射")

    # ---------- 汇总源词 ----------
    report = {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "inputs": {
            "src_a": str(src_a_path),
            "src_b": str(src_b_path),
            "char_table": str(char_path),
            "word_dict": str(word_path),
        },
        "stats": {},
        "missing_characters": [],
        "missing_readings": [],
        "unmapped_ipa_syllables": [],
        "conflicts": [],
        "place_names": [],
    }

    # ---------------------------------------------------------------
    # 地名集合：
    #   1) 叶词典尾部地名块（自「碧凤坊」起至末尾），其本读写在词条
    #      「（凤：单字音 voŋ51）」这类注里，优先采信；
    #   2) 原词库地名段已有的词条（人工校订，保留）。
    # ---------------------------------------------------------------
    def parse_annotations(defn):
        """从「（凤：单字音 voŋ51）」「（望：单字音 vɑ̃31, mɑ̃31）」提取 {字: [IPA音节...]}。

        一个注里可以有多个单字音（平望的「望」就给了 vɑ̃31、mɑ̃31 两种本读），
        按「音节数 ÷ 字数」均分到各字，保留全部读法。
        """
        mm = re.search(r"[（(]([^）)]*)[）)]", defn or "")
        if not mm:
            return {}
        out = {}
        for part in re.split(r"[；;]", mm.group(1)):
            part = part.strip()
            if "：" not in part and ":" not in part:
                continue
            k, v = re.split(r"[：:]", part, maxsplit=1)
            v = re.sub(r"^单字音\s*", "", v.strip())
            syls = [s for s in re.split(r"[,\s，]+", v) if s]
            chars = [c for c in k if is_han(c)]
            if not chars or not syls:
                continue
            if len(syls) % len(chars) != 0:
                continue
            step = len(syls) // len(chars)
            for i, c in enumerate(chars):
                out.setdefault(c, []).extend(syls[i * step:(i + 1) * step])
        return out

    tail_start = next((i for i, e in enumerate(src_a)
                       if (e.get("word") or "").strip() == "碧凤坊"), None)
    tail_words = set()
    place_ann = {}
    if tail_start is not None:
        for e in src_a[tail_start:]:
            w = (e.get("word") or "").strip()
            if not w:
                continue
            tail_words.add(w)
            ann = parse_annotations(e.get("definition"))
            if ann:
                place_ann.setdefault(w, {}).update(ann)
    print(f"      尾部地名块: {len(tail_words)} 条（自「碧凤坊」起），"
          f"其中 {len(place_ann)} 条带单字音注")

    place_names = set(tail_words)
    for w, occ in existing.items():
        if any(si == 0 for _, _, si, _ in occ):
            place_names.add(w)
    report["place_names"] = sorted(place_names)

    src_words = {}          # word -> {reading: [音节...], source: "A"|"B"}
    mismatch = []

    def reading_from_a(e):
        pin = (e.get("pinyin") or "").strip()
        if not pin:
            return None
        first = pin.split("/")[0].strip()
        return [toneless(x) for x in re.split(r"\s+", first) if x.strip()]

    def reading_from_b(e):
        is_ = ipa_syllables(clean_ipa(e.get("ipa") or ""))
        if not is_:
            return None
        out = []
        for s in is_:
            if s in ipa_map:
                out.append(ipa_map[s])
            else:
                report["unmapped_ipa_syllables"].append({"word": e.get("word"), "syllable": s})
                return None
        return out

    def add_candidate(raw_word, rd, src):
        if not rd:
            return
        rd = sanitize_reading(rd)
        w = clean_word(raw_word)
        if not w:
            return
        hz = [c for c in w if is_han(c)]
        if len(hz) < 2:
            return
        if len(rd) != len(hz):
            mismatch.append({"word": w, "raw": raw_word, "reading": " ".join(rd),
                             "chars": len(hz), "syllables": len(rd), "source": src})
            return
        prev = src_words.get(w)
        if prev and prev["source"] == "A" and src == "B":
            return
        src_words[w] = {"reading": rd, "source": src}

    for e in src_a:
        add_candidate(e.get("word"), reading_from_a(e), "A")
    for e in src_b:
        add_candidate(e.get("word"), reading_from_b(e), "B")

    report["structure_mismatch"] = mismatch[:500]
    if mismatch:
        print(f"      字数与音节数不符、已跳过 {len(mismatch)} 条")

    print(f"      合并后可定音的词语 {len(src_words)} 个（A 优先，B 补缺）")

    # ---------- 校验 ----------
    def literal_readings(word, su=None, limit=4):
        """本读：优先词条内「单字音」注；注里给了多个读音的，全部产出。

        返回「读法列表的列表」，例如平望的「望」有 vɑ̃31、mɑ̃31 两种本读，
        就返回 [["bin","vaon"], ["bin","maon"]]。
        """
        ann = place_ann.get(word, {})
        per_char = []
        idx = 0
        for ch in word:
            if not is_han(ch):
                continue
            if ch in ann:
                vals = []
                for s in ann[ch]:
                    k = norm_ipa_syllable(s)
                    v = ipa_map.get(k)
                    if v and v not in vals:
                        vals.append(v)
                if not vals:
                    return []
                per_char.append(vals)
            elif su is not None and idx < len(su):
                per_char.append([su[idx]])
            else:
                rc = resolve_char(ch)
                per_char.append([toneless(chars[rc][0])] if rc else [])
            idx += 1
        if not per_char or any(not v for v in per_char):
            return []
        combos = [[]]
        for vals in per_char:
            combos = [c + [v] for c in combos for v in vals]
            if len(combos) > limit:
                combos = combos[:limit]
        return combos

    bad_syllables = {}
    missing_chars = {}
    missing_reading = {}

    for w, info in src_words.items():
        for ch in w:
            if not is_han(ch):
                continue
            if resolve_char(ch) is None:
                missing_chars.setdefault(ch, set()).add(w)
        for i, s in enumerate(info["reading"]):
            if s not in syllables:
                bad_syllables.setdefault(s, set()).add(w)
        # 字在表内，但该读音不属于该字
        hz = [c for c in w if is_han(c)]
        if len(hz) == len(info["reading"]):
            for ch, s in zip(hz, info["reading"]):
                rc = resolve_char(ch)
                if rc and s not in [toneless(x) for x in chars[rc]]:
                    missing_reading.setdefault((rc, s), set()).add(w)

    report["missing_characters"] = [
        {"char": c, "count": len(ws), "words": sorted(ws)[:30]}
        for c, ws in sorted(missing_chars.items(), key=lambda kv: -len(kv[1]))
    ]
    report["missing_readings"] = [
        {"char": c, "reading": s, "in_table": [toneless(x) for x in chars.get(c, [])],
         "count": len(ws), "words": sorted(ws)[:30]}
        for (c, s), ws in sorted(missing_reading.items(), key=lambda kv: -len(kv[1]))
    ]
    report["invalid_syllables"] = [
        {"syllable": s, "count": len(ws), "words": sorted(ws)[:30]}
        for s, ws in sorted(bad_syllables.items(), key=lambda kv: -len(kv[1]))
    ]
    report["unmapped_ipa_syllables"] = sorted(
        {x["syllable"]: x for x in report["unmapped_ipa_syllables"]}.values(),
        key=lambda x: x["syllable"])

    print(f"      字表缺字 {len(missing_chars)} 个；读音不在音节表 {len(bad_syllables)} 种；"
          f"字在表但无该读音 {len(missing_reading)} 组")

    # ---------- 生成新词库 ----------
    print(f"[5/7] 生成新词库")

    def fmt(word, reading, weight):
        return f"{word}\t{reading}\t{weight}"

    # ---- 一段：地名 --------------------------------------------------
    # 俗读 = 精校版 pinyin 首项 ∪ 参考词库（原始版）的 5000 行
    # 本读 = 词条「单字音」注（多读全展开）；该词无注时沿用参考词库的 2000 行
    ref_place = load_place_ref(args.ref_word_dict)
    print(f"      参考词库地名 {len(ref_place)} 个（{Path(args.ref_word_dict).name}）")

    su_first = {}
    for e in src_a:
        w = clean_word(e.get("word"))
        if not w or w not in place_names or w in su_first:
            continue
        syl = sanitize_reading(
            [x for x in re.split(r"\s+", (e.get("pinyin") or "").split("/")[0].strip()) if x])
        if syl:
            su_first[w] = syl

    place_lines = []
    for w in sorted(place_names):
        su_cands = []
        if w in su_first:
            su_cands.append(" ".join(su_first[w]))
        for r in ref_place.get(w, {}).get("5000", []):
            if r not in su_cands:
                su_cands.append(r)
        if not su_cands and w in src_words:
            su_cands.append(" ".join(src_words[w]["reading"]))
        if not su_cands:
            for wt in ("5000", "2000"):
                for r in ref_place.get(w, {}).get(wt, []):
                    place_lines.append(fmt(w, r, wt))
            continue

        if w in place_ann:
            if w in su_first:
                base = su_first[w]
            elif w in src_words:
                base = src_words[w]["reading"]
            else:
                base = None
            ben_cands = [" ".join(c) for c in literal_readings(w, base)]
        else:
            ben_cands = list(ref_place.get(w, {}).get("2000", []))

        place_lines.append("")
        for r in su_cands:
            place_lines.append(fmt(w, r, "5000"))
        for r in ben_cands:
            if r in su_cands:
                continue
            place_lines.append(fmt(w, r, "2000"))

    kept_place_lines = []
    place_has_src = {w for w in place_names if w in src_words}
    report["places_without_source"] = sorted(place_names - place_has_src)

    # 二三段：原样保留（第二段「单字补遗」与字表重复，整段丢弃）
    updated_existing = 0
    new_sections_out = []
    for si, sec in enumerate(wd["sections"]):
        if sec["title"] and "二、苏州方言常用单字补遗" in sec["title"]:
            print("      已丢弃重复段：二、苏州方言常用单字补遗")
            continue
        out_lines = []
        for ln in sec["lines"]:
            pe = parse_entry(ln)
            if not pe:
                out_lines.append(ln)
                continue
            w, r, wt = pe
            if w in place_names:
                continue                       # 地名段单独重建
            # 已有词条一律原样保留，不再用源数据覆盖
            out_lines.append(ln)
        new_sections_out.append({"title": sec["title"], "lines": out_lines})

    # 第四段：新增词（按来源分成三组）
    b_words = set()
    for e in src_b:
        w = clean_word(e.get("word"))
        if w:
            b_words.add(w)

    known = set(existing.keys())
    new_words = [w for w in src_words if w not in known and w not in place_names]
    only_a = sorted(w for w in new_words
                    if src_words[w]["source"] == "A" and w not in b_words)
    only_b = sorted(w for w in new_words if src_words[w]["source"] == "B")
    both = sorted(w for w in new_words
                  if src_words[w]["source"] == "A" and w in b_words)

    updated_existing = 0      # 已有词条不再覆盖（只增不改）
    report["stats"] = {
        "char_table_entries": sum(len(v) for v in chars.values()),
        "word_dict_entries": sum(len(v) for v in existing.values()),
        "source_words": len(src_words),
        "place_names": len(place_names),
        "place_lines": len([l for l in place_lines if l.strip()]),
        "places_without_source": len(place_names - place_has_src),
        "kept_place_lines": len(kept_place_lines),
        "existing_overwritten": updated_existing,
        "new_words": len(new_words),
        "missing_characters": len(missing_chars),
        "missing_readings": len(missing_reading),
        "unmapped_ipa_syllables": len(report["unmapped_ipa_syllables"]),
        "structure_mismatch_skipped": len(mismatch),
    }
    print("      " + json.dumps(report["stats"], ensure_ascii=False, indent=2).replace("\n", "\n      "))

    # ---------- 组装文件 ----------
    def strip_tail_blank(ls):
        ls = list(ls)
        while ls and not ls[-1].strip():
            ls.pop()
        return ls

    out_lines = list(wd["header"])
    for idx, sec in enumerate(new_sections_out):
        out_lines.append("")
        if sec["title"]:
            out_lines.append(sec["title"])
        body = strip_tail_blank(sec["lines"])
        if idx == 0:
            out_lines.extend(strip_tail_blank(place_lines))
            out_lines.extend(strip_tail_blank(kept_place_lines))
        else:
            out_lines.extend(body)

    out_lines.append("")
    out_lines.append("# === 四、叶氏两书新增词（自动生成，勿手改） ===")
    out_lines.append(f"# 生成时间：{report['generated_at']}　权重 {args.new_weight}")
    for title, words in (
        ("四之一、出自《叶氏苏州方言词典》（地名已精校版）", only_a),
        ("四之二、出自《叶氏苏州方言志》第九章", only_b),
        ("四之三、两书共有", both),
    ):
        out_lines.append("")
        out_lines.append(f"# --- {title}：{len(words)} 条 ---")
        for w in words:
            out_lines.append(fmt(w, " ".join(src_words[w]["reading"]), args.new_weight))

    # 去掉完全重复的词条行（同词+同读音+同权重）
    seen_lines = set()
    deduped = []
    for ln in out_lines:
        if "\t" in ln and not ln.lstrip().startswith("#"):
            if ln in seen_lines:
                continue
            seen_lines.add(ln)
        deduped.append(ln)
    out_lines = deduped

    new_text = "\n".join(out_lines) + "\n"

    # ---------- 写文件 ----------
    print(f"[6/7] 写出")
    report_path = out_dir / "词库更新校对报告-dsh.json"
    if args.dry_run:
        print("      [dry-run] 不写文件")
    else:
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        bak = rime / f"backup_{stamp}"
        bak.mkdir(exist_ok=True)
        shutil.copy2(word_path, bak / word_path.name)
        print(f"      备份原词库 -> {bak}")

        word_path.write_text(new_text, encoding="utf-8")
        print(f"      已写入 {word_path}（{len(new_text.splitlines())} 行）")

        report_path.write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"      已写入 {report_path}")

    print(f"[7/7] 完成")


if __name__ == "__main__":
    main()
