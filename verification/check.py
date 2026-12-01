#!/usr/bin/env python3
"""The checks of budo-first-person-notes.

  python3 verification/check.py            offline: the records against the quotations kept in verification/sources.json
  python3 verification/check.py --online   fetch the source pages again from main of cpsbvbng26-dotcom and look for every quotation
  python3 verification/check.py --break    every check fails when the thing it watches is broken (offline)

The record of experience holds only what the operator has stated in public records. Each entry names the quotations it
rests on, and every number, date and grade in an entry must be found in those quotations. Verification is a separate file
and a separate section; it says what would count as checking and claims nothing.
"""
import json
import os
import re
import sys
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rules  # noqa: E402
from rules import add, jload, sub  # noqa: E402

RYU = ["ryuha/tenki-kenri-ryu.md", "ryuha/tenki-kenri-ryu.en.md"]
PROSE = ["README.md", "README.en.md"] + RYU
EXP = "records/experience.json"
VER = "records/verification.json"
SRC = "verification/sources.json"
KINDS = {"statement": ("本人が述べたこと", "Statement"), "self-reported": ("本人の申告", "Self-reported"),
         "own account": ("本人の受け止め", "Own account")}
ENTRY_FIELDS = {"id", "kind", "ja", "en", "sources"}
ITEM_FIELDS = {"id", "about", "ja", "en", "status"}
STATUS = {"not done": ("していない", "Not done")}
ACCOUNT = ("これは私自身の受け止めとして書くもので、確かめた事実ではありません。", "This is my own account, not a verified fact.")
UA = {"User-Agent": "budo-first-person-notes-check/1.0 (+https://github.com/cpsbvbng26-dotcom/budo-first-person-notes)"}

# Names that this record does not write: the founders of the lineages of aikido, in kanji and in Latin letters
# (cpsbvbng26-dotcom's check_ecosystem.js 13j keeps the same four). The teacher's name is not known to this repository
# and is not written in any form; the checks below also stop a name-like word placed before 師範 and the word for "teacher"
# used as a title after a name.
NAMES = [rules.dec(x) for x in ("6Jek5bmz", "5qSN6Iqd", "dG9oZWk=", "dWVzaGliYQ==")]


def entries(F):
    return (jload(F, EXP) or {}).get("entries", [])


def items(F):
    return (jload(F, VER) or {}).get("items", [])


def quotes(F):
    return (jload(F, SRC) or {}).get("quotes", {})


def section(text, head):
    i = text.find("\n" + head + "\n")
    if i < 0:
        return ""
    j = text.find("\n## ", i + len(head) + 2)
    return text[i:j if j >= 0 else len(text)]


def table_rows(text, head):
    i = text.find("\n" + head + "\n")
    if i < 0:
        return None
    rows = []
    for line in text[i + 1:].split("\n")[2:]:
        if not line.startswith("|"):
            break
        rows.append([c.strip() for c in line.strip().strip("|").split(" | ")])
    return rows


def jdate(s):
    """2020 年 1 月 1 日 -> 2020-01-01."""
    return re.sub(r"(\d{4}) 年 (\d{1,2}) 月 (\d{1,2}) 日", lambda m: "%s-%02d-%02d" % (m.group(1), int(m.group(2)), int(m.group(3))), s)


# ------------------------------------------------------------------ the records

def schema(F):
    bad = []
    E, I, Q = entries(F), items(F), quotes(F)
    if not E or not I:
        return ["the records cannot be read"]
    ids = [e.get("id") for e in E]
    if ids != ["E%d" % n for n in range(1, len(E) + 1)]:
        bad.append("entries are not numbered E1, E2, ... in order")
    for e in E:
        if set(e) != ENTRY_FIELDS:
            bad.append("%s: the fields of an entry of experience (%s)" % (e.get("id"), ", ".join(sorted(set(e) ^ ENTRY_FIELDS))))
        if e.get("kind") not in KINDS:
            bad.append("%s: a kind outside the vocabulary" % e.get("id"))
        if not e.get("sources") or any(s not in Q for s in e.get("sources", [])):
            bad.append("%s: a source that is not a kept quotation" % e.get("id"))
        if e.get("kind") == "own account" and (ACCOUNT[0] not in e.get("ja", "") or ACCOUNT[1] not in e.get("en", "")):
            bad.append("%s: an own account without the words that it is not a verified fact" % e.get("id"))
    vids = [i.get("id") for i in I]
    if vids != ["V%d" % n for n in range(1, len(I) + 1)]:
        bad.append("items are not numbered V1, V2, ... in order")
    covered = set()
    for i in I:
        if set(i) != ITEM_FIELDS:
            bad.append("%s: the fields of an item of verification (%s)" % (i.get("id"), ", ".join(sorted(set(i) ^ ITEM_FIELDS))))
        if not i.get("about") or any(a not in ids for a in i.get("about", [])):
            bad.append("%s: about an entry that does not exist" % i.get("id"))
        covered |= set(i.get("about", []))
    if covered != set(ids):
        bad.append("an entry of experience with no item of verification: " + ", ".join(sorted(set(ids) - covered)))
    for k, q in Q.items():
        if set(q) != {"file", "text"} or not q.get("text"):
            bad.append("the quotation " + k)
    return bad


# Words of kanji that an entry may use although its sources do not: the form of a sentence, not a fact.
OWN_WORDS = {"年経験", "稽古"}


def against_sources(F):
    """Every number, date and grade in an entry is in the quotations the entry names."""
    bad = []
    Q = quotes(F)
    for e in entries(F):
        src = jdate(" ".join(Q.get(s, {}).get("text", "") for s in e.get("sources", [])))
        for m in re.finditer(r"\d{4}-\d{2}-\d{2}|\d+(?= 年)", e.get("ja", "")):
            if m.group(0) not in src:
                bad.append("%s: %s is not in its sources" % (e.get("id"), m.group(0)))
        for w in ("五級", "初級", "心身統一合氣道会", "栃木", "氣の原理・統一体・体技・合氣剣・合氣杖・合氣短刀", "高い評価", "最後"):
            if w in e.get("ja", "") and w not in src:
                bad.append("%s: 「%s」 is not in its sources" % (e.get("id"), w))
        for w in re.findall(r"[一-龥々]{2,}", e.get("ja", "")):
            if w not in src and w not in OWN_WORDS:
                bad.append("%s: the word「%s」 is in no source it names" % (e.get("id"), w))
        nums_ja = re.findall(r"\d+(?:-\d+)*", e.get("ja", ""))
        nums_en = re.findall(r"\d+(?:-\d+)*", e.get("en", ""))
        if sorted(nums_ja) != sorted(nums_en):
            bad.append("%s: the numbers of the two languages differ" % e.get("id"))
    return bad


def years_total(F):
    m = re.search(r"本場である栃木で通算 (\d+) 年", quotes(F).get("solitary-years", {}).get("text", ""))
    return int(m.group(1)) if m else None


def years_teacher(F):
    m = re.search(r"師範に (\d+) 年間師事", quotes(F).get("coi-teacher", {}).get("text", ""))
    return int(m.group(1)) if m else None


def years_and_grades(F):
    """The years agree across the record of conflicts of interest and the page on the solitary school; the years under
    the teacher do not exceed them; the grades and their date are those of the CV, which calls them self-reported."""
    bad = []
    Q = quotes(F)
    m = re.search(r"心身統一合氣道を (\d+) 年間経験しました", Q.get("coi-years", {}).get("text", ""))
    total, teacher = years_total(F), years_teacher(F)
    if not m or total is None or int(m.group(1)) != total:
        bad.append("the years in the record of conflicts of interest and on the page on the solitary school differ")
    if teacher is None or total is None or not 0 < teacher <= total:
        bad.append("the years under the teacher exceed the years of training")
    days = set()
    for k, grade in (("cv-gokyu", "心身統一合氣道 五級"), ("cv-shokyu", "心身統一道 初級")):
        t = jdate(Q.get(k, {}).get("text", ""))
        d = re.search(r"\d{4}-\d{2}-\d{2}", t)
        if grade not in t or not d:
            bad.append("the CV quotation " + k)
            continue
        days.add(d.group(0))
    if "本人の申告です。" not in Q.get("cv-self-reported", {}).get("text", ""):
        bad.append("the CV does not call the grades self-reported")
    E = {e["id"]: e for e in entries(F)}
    for i, grade in (("E4", "五級"), ("E5", "初級")):
        e = E.get(i, {})
        if grade not in e.get("ja", "") or e.get("kind") != "self-reported" or not days or ("免状の日付は %s です。" % min(days)) not in e.get("ja", ""):
            bad.append(i + ": the grade, its date or its kind differs from the CV")
    if len(days) != 1:
        bad.append("the two grades of the CV no longer share one date")
    return bad


def readme_tables(F):
    """Both READMEs carry the entries and the items word for word, with the kinds and the statuses of the vocabularies."""
    bad = []
    E, I = entries(F), items(F)
    for f, n, eh, vh in (("README.md", 0, "| 番号 | 記録 | 種類 | 出どころ |", "| 番号 | 対象 | 確かめたことになるもの | 状態 |"),
                         ("README.en.md", 1, "| No. | Record | Kind | Source |", "| No. | About | What would count as checking | Status |")):
        t = F.get(f, "")
        rows = table_rows(t, eh)
        want = [[e["id"], e["ja" if n == 0 else "en"], KINDS.get(e["kind"], ("?", "?"))[n]] for e in E]
        if rows is None or [r[:3] for r in rows] != want:
            bad.append(f + ": the table of experience is not records/experience.json")
        rows = table_rows(t, vh)
        sep = "、" if n == 0 else ", "
        want = [[i["id"], sep.join(i["about"]), i["ja" if n == 0 else "en"], STATUS.get(i["status"], ("?", "?"))[n]] for i in I]
        if rows is None or rows != want:
            bad.append(f + ": the table of verification is not records/verification.json")
    return bad


CLAIM = re.compile(r"確かめました|確認しました|検証しました|確かめてあります|確認済み|検証済み|裏付けられ|\bverified\b|\bconfirmed\b|\bhas been checked\b|\bwas checked\b", re.I)
HEADS = {"README.md": ("## 開示", "## 体験の記録", "## 検証", "## 扱わないこと"),
         "README.en.md": ("## Disclosure", "## Record of experience", "## Verification", "## Not handled here")}


def separation(F):
    """Experience and verification are apart: the sections come in order, the record of experience claims no checking,
    and every item of verification is not done."""
    bad = []
    for f, heads in HEADS.items():
        t = F.get(f, "")
        at = [t.find("\n" + h + "\n") for h in heads]
        if any(a < 0 for a in at) or at != sorted(at):
            bad.append(f + ": the sections of disclosure, experience, verification and what is not handled, in that order")
            continue
        exp = section(t, heads[1]).replace(ACCOUNT[0], "").replace(ACCOUNT[1], "").replace("not a verified fact", "")
        if CLAIM.search(exp):
            bad.append(f + ": the record of experience claims a check「" + CLAIM.search(exp).group(0) + "」")
        ver = section(t, heads[2])
        if CLAIM.search(ver.replace("No part of this record claims that anything was checked.", "").replace("None of the entries has been checked.", "")):
            bad.append(f + ": the section of verification claims a check")
    if "どの項目も、まだ確かめていません。" not in F.get("README.md", "") or "None of the entries has been checked." not in F.get("README.en.md", ""):
        bad.append("the READMEs do not say that nothing has been checked")
    for i in items(F):
        if i.get("status") != "not done":
            bad.append(i.get("id", "?") + ": an item of verification that is not 'not done'")
    for e in entries(F):
        if CLAIM.search(e.get("ja", "") + e.get("en", "").replace("not a verified fact", "")):
            bad.append(e.get("id", "?") + ": an entry of experience claims a check")
    return bad


DISCLOSE = {
    "README.md": ["(https://github.com/cpsbvbng26-dotcom/cpsbvbng26-dotcom/blob/main/docs/conflicts-of-interest.md)",
                  "稽古の所属団体は、心身統一合氣道会です。", "この記録は、団体の承認を受けたものではありません。",
                  "師範の名は書きません。", "師範を特定できる言い方もしません。",
                  "この記録は、新しい研究の主題を始めるものではありません。", "独学の系列に、この主題を足しません。",
                  "JOSS、ダイヤモンド・オープンアクセスの場、学会発表、共同研究などの経路です。"],
    "README.en.md": ["(https://github.com/cpsbvbng26-dotcom/cpsbvbng26-dotcom/blob/main/docs/conflicts-of-interest.en.md)",
                     "This record has not been approved by the organisation.", "The teacher's name is not written.",
                     "Nor is anything that would identify the teacher.", "This record does not start a new research topic.",
                     "The subject is not added to the self-taught series.",
                     "These are routes such as JOSS, diamond open access venues, conference presentations and joint research."],
}


# The note of 2026-11-23. That day the author considered treating the principle of ki as objective research, Claude read the
# rules of the organisation, and the author decided the same day not to proceed. The record of conflicts of interest
# kept its position of 2026-11-20. The note sits in the disclosure, after the conditions it leaves standing, links the
# dated section of the record, and says the position is unchanged; the quotation kept in verification/sources.json
# is the record's own sentence that the position has not changed (--online looks for it on main).
NOTE_1123 = {
    "README.md": ("\n### 2026-11-23 の追記\n", "coi-1123", "2026-11-20 の立場は、変わっていません。", [
        "(https://github.com/cpsbvbng26-dotcom/cpsbvbng26-dotcom/blob/main/docs/conflicts-of-interest.md#2026-11-23-に検討したこと)",
        "著者は、氣の原理を客観的な研究の対象にすることを考え、同じ日に進めないと決めました。",
        "利益相反の記録の立場は、変わっていません。", "上に引いた 2026-11-20 の条件は、そのまま続きます。",
        "このリポジトリは、いまも当事者記録です。", "体験と検証を分けて置くことも、変わりません。"]),
    "README.en.md": ("\n### Note of 2026-11-23\n", "coi-en-1123", "The position of 2026-11-20 has not changed.", [
        "(https://github.com/cpsbvbng26-dotcom/cpsbvbng26-dotcom/blob/main/docs/conflicts-of-interest.en.md#considered-on-2026-11-23)",
        "The author considered treating the principle of ki as an object of objective research, and on the same day chose not to proceed.",
        "The position of the record of conflicts of interest has not changed.", "The conditions of 2026-11-20 quoted above still hold.",
        "This repository is still the first-person record.", "Experience and verification are still kept apart."]),
}


def disclosure(F):
    """The disclosure points to the record of conflicts of interest and restates its conditions word for word."""
    bad = []
    Q = quotes(F)
    for f, must in DISCLOSE.items():
        t = section(F.get(f, ""), HEADS[f][0]) + F.get(f, "")[:F.get(f, "").find("\n## ")]
        for s in must:
            if s not in t:
                bad.append(f + ": the disclosure lacks「" + s[:30] + "」")
    for f, k in (("README.md", "coi-conditions"), ("README.en.md", "coi-en-conditions")):
        want = "\n".join("- " + line for line in Q.get(k, {}).get("text", "?").split("\n"))
        if want not in section(F.get(f, ""), HEADS[f][0]):
            bad.append(f + ": the conditions of the record of conflicts of interest are not restated word for word")
    for k in ("coi-no-name", "coi-not-approved", "coi-series"):
        for line in Q.get(k, {}).get("text", "?").split("\n"):
            if line not in F.get("README.md", ""):
                bad.append("README.md: the disclosure lacks the record's own sentence「" + line[:20] + "」")
    for f, (head, k, unchanged, must) in NOTE_1123.items():
        sec = section(F.get(f, ""), HEADS[f][0])
        at, cond = sec.find(head), sec.find("\n- ")
        if at < 0 or cond < 0 or at < cond:
            bad.append(f + ": the note of 2026-11-23 is not in the disclosure after the conditions")
            continue
        note = sec[at:]
        for s in must:
            if s not in note:
                bad.append(f + ": the note of 2026-11-23 lacks「" + s[:30] + "」")
        q = Q.get(k, {})
        if q.get("file") != "docs/conflicts-of-interest" + (".md" if f == "README.md" else ".en.md") or unchanged not in q.get("text", ""):
            bad.append(f + ": the quotation " + k + " does not keep the record's sentence that its position has not changed")
    return bad


NOT_HANDLED = {"README.md": ["氣の効果について、何も主張しません。肯定も否定もしません。", "Sophaxis のことは、この記録では扱いません。",
                             "氣の原理を、独学の系列の研究の主題にしません。"],
               "README.en.md": ["No claim is made about the effects of ki, either for or against.", "Sophaxis is not handled in this record.",
                                "The principle of ki is not made a research topic of the self-taught series."]}
EFFECT = re.compile(r"効果が(?:ある|あり|あった|出)|効能|効き目|治(?:る|った|療)|癒(?:す|し|え)|健康に(?:よい|良い)|"
                    r"\b(?:heals?|healing|cures?|therapeutic|effective|efficacy|improves? (?:health|the body))\b", re.I)


def not_handled(F):
    """What is not handled is said in both READMEs, and nothing anywhere claims an effect of ki. Sophaxis is named only
    in the sentence that says it is not handled."""
    bad = []
    for f, must in NOT_HANDLED.items():
        sec = section(F.get(f, ""), HEADS[f][3])
        for s in must:
            if s not in sec:
                bad.append(f + ": what is not handled lacks「" + s[:24] + "」")
    for f, t in F.items():
        if f not in PROSE + [EXP, VER, SRC, ".zenodo.json"]:
            continue
        m = EFFECT.search(t)
        if m:
            bad.append(f + ": a claim about an effect「" + m.group(0) + "」")
        rest = t.replace(NOT_HANDLED["README.md"][1], "").replace(NOT_HANDLED["README.en.md"][1], "")
        if f in PROSE and "Sophaxis" in rest:
            bad.append(f + ": Sophaxis is named outside the sentence that says it is not handled")
    return bad


def person_names(F):
    """No name of a person of the school: the founders' names (kept in base64), no word for 'teacher' as a title after a
    name, and no name-like word glued to 師範."""
    bad = []
    for f, t in F.items():
        if f in ("verification/check.py", "verification/rules.py"):
            continue
        n = rules.norm(t)
        for w in NAMES:
            if w.casefold() in n:
                bad.append(f + ": a person's name")
        if re.search(r"[一-龥ァ-ヴー]師範|先生|\bsensei\b", t, re.I):
            bad.append(f + ": a name or title glued to the teacher")
    return bad


# ------------------------------------------------------------------ the page of the self-given name (2026-12-01)
# The operator asked to take the name 天機剣理流開祖 as a self-given name, not as a paper, with the legal risk weighed to the
# full; Claude decided the form. The name is a narrow exception to the rule on self-titles (CLAUDE.md rule 7) and lives only
# in the two files of RYU. The page keeps fact (the name, the sources of experience, the legal frame) apart from lore, which
# is fiction and says so; the lore's figures and names never leave the lore section.
NAME_WORDS = ["天機剣理流", "Tenki Kenri-ryū", "Tenki Kenri-ryu", "founder of Tenki"]
NAME_LINE = ("\n天機剣理流開祖 根本卓哉\n", "\nTakuya Nemoto, founder of Tenki Kenri-ryū\n")
RYU_HEADS = (["## 名乗り", "## 字義", "## 理", "## 設定（創作であり、事実の主張ではありません）", "## 経験の典拠", "## 法的な枠"],
             ["## The self-given name", "## What the characters mean", "## The principles", "## Lore (fiction, not a claim of fact)",
              "## Where the experience is recorded", "## The legal frame"])
LORE_SAYS = (["この節は設定です。\n創作であり、事実の主張ではありません。\n運営者の実際の能力についても、何も主張しません。",
              "217 は設定上の数値で、測った値ではありません。", "知能検査は、身体的知性を測りません。", "217 は、標準の IQ の尺度の外にあります。",
              "どれも心の置き方の比喩で、体の姿勢ではありません。", "どれも考えの運びで、体を動かす手順はありません。",
              "稽古は、すべて独りで行います。\n相手を置かず、刃物を持たず、体を動かす手順もありません。"],
             ["This section is lore.\nIt is fiction, not a claim of fact.\nNo claim is made about the real abilities of the operator either.",
              "The figure 217 is a value of the lore, not a measured value.", "Intelligence tests do not measure bodily intelligence.",
              "The figure 217 lies outside the standard IQ scales.", "Each is a metaphor for where the mind is placed, not a stance of the body.",
              "Each is a movement of thought; none is a movement of the body.", "All training is done alone.\nThere is no partner, no blade and no procedure that moves the body."])
LORE_TERMS = (["IQ217", "身体的知性", "窓待ち", "独り立ち", "筆持ち", "正誤断ち", "窓読み", "重ね改め", "不動点帰し", "空座", "奥義", "消さずの太刀",
               "禁じ手", "消し斬り", "借り位", "抜き身"],
              ["IQ217", "bodily intelligence", "Madomachi", "Hitoridachi", "Fudemochi", "Seigodachi", "Madoyomi", "Kasane-aratame",
               "Fudoten-gaeshi", "Karaza", "secret form", "Kesazu no tachi", "Forbidden moves", "Keshigiri", "Karigurai", "Nukimi"])
LEGAL_SAYS = (["天機剣理流は、既存のどの流派とも、どの団体とも関係がありません。", "既存の流派から派生したものではなく、どの団体の承認も受けていません。",
               "運営者が稽古した合氣道の団体も、ここに含みます。", "その団体の技も教えも、ここには書きません。", "氣について、何も主張しません。肯定も否定もしません。",
               "系譜も伝書も伝承も由緒も、何も名乗りません。", "会員を募らず、費用を取らず、免状を出さず、教えず、継がせません。",
               "開祖の名乗りは一代限りで、根本卓哉の後に開祖は立ちません。", "健康・心身・霊的な面での働きを、何も主張しません。",
               "実の刃物を持たず、刃物を使う稽古も勧めません。", "開祖の名乗りは、法令が定める称号ではありません。", "この読みは、弁護士の確認を受けていません。",
               "2026-12-01 の Web 検索では、天機剣理流という名の流派は見つかりませんでした。", "字面の近い実在の流派に天然理心流があり、天機剣理流はこれと関係がありません。",
               "商標の登録簿（J-PlatPat）には、この作業環境から届かず、確かめていません。", "設定の節は創作で、事実の主張ではありません。"],
              ["Tenki Kenri-ryū has no relation to any existing school or any organisation.", "It is not derived from any existing school, and no organisation has approved it.",
               "This includes the aikido organisation with which the operator trained.", "None of that organisation's techniques or teachings are written here.",
               "No claim is made about ki, either for or against.", "No lineage, scroll of transmission, transmission or pedigree is claimed.",
               "No members are sought, no fee is taken, no certificate is issued, nothing is taught and nothing is handed on.",
               "The founder's title is for one generation only; no founder comes after Takuya Nemoto.", "No claim is made about any benefit to health, mind or spirit.",
               "No real blade is held, and no training with blades is recommended.", "The founder's title is not a title set by law.", "This reading has not been checked by a lawyer.",
               "A web search on 2026-12-01 found no school named Tenki Kenri-ryū.", "The nearest real name is Tennen Rishin-ryū (天然理心流), and Tenki Kenri-ryū has no relation to it.",
               "The trademark register (J-PlatPat) could not be reached from this working environment and has not been checked.", "The lore section is fiction, not a claim of fact."])
RANK_SENTENCE = ("宗家・流祖・師範・免許皆伝・段位・入門・月謝の、どれも置きません。",
                 "None of the following is held: head of a house, founder of a lineage, master instructor, full licence, dan rank, admission, monthly fee.")
RANK_WORDS = ["宗家", "流祖", "師範", "免許皆伝", "段位", "入門", "月謝"]
# Names of techniques and styles from manga, anime, games and real koryū that the page must not borrow (a short guard, not a
# proof of originality; the forms' names are built from this page's own vocabulary). 天然理心流 is named only in the legal frame.
BORROWED = ["飛天御剣流", "九頭龍閃", "天翔龍閃", "牙突", "燕返し", "一閃", "二天一流", "一刀流", "新陰流", "示現流", "神道流", "新當流", "明鏡止水", "無想転生",
            "水の呼吸", "居合", "抜刀術", "卍解", "Hiten Mitsurugi", "Tsubame", "Niten"]
RYU_LAW = {"tkr-law-2": "軽犯罪法第1条第2号は、", "tkr-law-15": "軽犯罪法第1条第15号は、"}


def blocks(text, heads):
    """The text of each h2 of the page, by heading; None if the h2 are not exactly the given ones in order."""
    hs = [line for line in text.split("\n") if line.startswith("## ")]
    if hs != heads:
        return None
    out = {}
    for n, h in enumerate(heads):
        i = text.index("\n" + h + "\n")
        j = text.index("\n" + heads[n + 1] + "\n") if n + 1 < len(heads) else len(text)
        out[h] = text[i:j]
    return out


def count_sub(text, head):
    """The number of h4 under an h3 of the lore."""
    i = text.find("\n" + head + "\n")
    if i < 0:
        return None
    j = text.find("\n### ", i + len(head) + 2)
    return text[i:j if j >= 0 else len(text)].count("\n#### ")


def kamae(F):
    return count_sub(F.get(RYU[0], ""), "### 構え")


def kata(F):
    return count_sub(F.get(RYU[0], ""), "### 型")


def tenki_kenri_ryu(F):
    """The page of the self-given name: the name in its two files only; fact and lore apart; the lore says it is fiction and
    keeps its figures and names to itself; the legal frame; the sources of experience are kept quotations; the statutes are
    quoted from the kept copy; no rank words; no borrowed names; the exception is in CLAUDE.md."""
    bad = []
    Q = quotes(F)
    for lang, f in enumerate(RYU):
        t = F.get(f)
        if t is None:
            bad.append(f + ": missing")
            continue
        other = RYU[1 - lang].split("/")[-1]
        if "](./" + other + ")" not in t.split("\n## ")[0]:
            bad.append(f + ": does not link the page in the other language")
        B = blocks(t, RYU_HEADS[lang])
        if B is None:
            bad.append(f + ": the sections are not the name, meanings, principles, lore, sources and legal frame, in order")
            continue
        h = RYU_HEADS[lang]
        if NAME_LINE[lang] not in B[h[0]]:
            bad.append(f + ": the self-given name is not on its own line in the first section")
        lore = B[h[3]]
        for s in LORE_SAYS[lang]:
            if s not in lore:
                bad.append(f + ": the lore lacks「" + s[:24] + "」")
        if not lore.split("\n", 3)[-1].lstrip("\n").startswith(LORE_SAYS[lang][0].split("\n")[0]):
            bad.append(f + ": the lore does not open by saying it is lore")
        for w in LORE_TERMS[lang] + ["217"]:
            if w not in lore:
                bad.append(f + ": the lore lacks its term「" + w + "」")
            for k in h:
                if k != h[3] and w in B[k]:
                    bad.append(f + ": the lore's「" + w + "」is outside the lore, in " + k)
        legal = B[h[5]]
        for s in LEGAL_SAYS[lang]:
            if s not in legal:
                bad.append(f + ": the legal frame lacks「" + s[:24] + "」")
        if RANK_SENTENCE[lang] not in legal:
            bad.append(f + ": the legal frame lacks the sentence on ranks")
        rest = t.replace(RANK_SENTENCE[lang], "")
        for w in RANK_WORDS:
            if w in rest:
                bad.append(f + ": a word of rank or schooling「" + w + "」outside the sentence that holds none")
        for w in BORROWED:
            if w in t:
                bad.append(f + ": a borrowed name「" + w + "」")
        cited = set(re.findall(r"`([a-z0-9]+(?:-[a-z0-9]+)+)`", B[h[4]] + legal))
        for k in sorted(cited):
            if k not in Q:
                bad.append(f + ": cites「" + k + "」, which is not a kept quotation")
        for k in Q:
            if k.startswith("tkr-") and k not in cited:
                bad.append(f + ": does not cite the kept quotation " + k)
        if lang == 0:
            for k, lead in RYU_LAW.items():
                m = re.search(re.escape(lead) + "「([^」]+)」", legal)
                if not m or m.group(1) not in Q.get(k, {}).get("text", "") or Q.get(k, {}).get("file") != "verification/statutes.json":
                    bad.append(f + ": the words of " + lead + " are not quoted from the kept copy " + k)
    J, E = kamae(F), count_sub(F.get(RYU[1], ""), "### Postures")
    if not J or J != E or kata(F) != count_sub(F.get(RYU[1], ""), "### Forms"):
        bad.append("the two pages do not have the same postures and forms")
    for f, t in F.items():
        if f in RYU or f in ("CLAUDE.md", "verification/check.py", "verification/numbers.json"):
            continue
        for w in NAME_WORDS + ["IQ217", "身体的知性"]:
            if w in t:
                bad.append(f + ": 「" + w + "」 outside the page of the self-given name")
    if "「天機剣理流開祖」の名乗りだけは" not in F.get("CLAUDE.md", ""):
        bad.append("CLAUDE.md: the exception to rule 7 for the self-given name is not recorded")
    return bad


# The operator's own statement of 2026-12-01: in the reason of the sword the school is the same as aikido, and in everything else
# it differs. Aikido is the art in general; the page says nothing about what aikido's reason of the sword is, describes no
# technique or teaching (rule 4), and is not derived from, part of or approved by any aikido school or organisation.
AIKIDO_SAYS = (["運営者は 2026-12-01 に、剣の理という点では、天機剣理流は合気道と同じだと述べました。", "ほかの点では、合気道と違うとも述べました。",
                "ここで言う合気道は、武道の名で、どの団体も指しません。", "合気道の剣の理が何かは、ここには書きません。",
                "剣の理が同じだというのは開祖自身の読みで、合気道についての主張ではありません。",
                "天機剣理流は、どの合気道の流派や団体から派生したものでも、その一部でもなく、承認も受けていません。",
                "運営者が稽古した合氣道の団体も、ここに含みます。"],
               ["On 2026-12-01 the operator said that, in the reason of the sword, Tenki Kenri-ryū is the same as aikido.",
                "He also said that in everything else it differs from aikido.", "Aikido here is the name of a martial art, not of any organisation.",
                "What the reason of the sword is in aikido is not written here.",
                "That the reason of the sword is shared is the founder's own reading, not a claim about aikido.",
                "Tenki Kenri-ryū is not derived from any aikido school or organisation, is not part of one, and is not approved by one.",
                "This includes the aikido organisation with which the operator trained."])
AIKIDO_WORDS = ["合気道", "合氣道", "aikido", "Aikido", "合気", "合氣"]
AIKIDO_TERMS = ["四方投げ", "小手返し", "入身", "転換", "呼吸投げ", "一教", "二教", "三教", "四教", "五教", "天地投げ", "回転投げ", "受け身", "受身", "体技",
                "統一体", "氣の原理", "臍下", "shihonage", "kotegaeshi", "iriminage", "ikkyo", "nikyo", "tenkan", "irimi", "ukemi", "jo ", "bokken"]


def aikido_passage(F):
    """The operator's statement on aikido is pinned in the sources section of both pages, word for word, and nothing else in
    the pages names aikido or uses its vocabulary."""
    bad = []
    for lang, f in enumerate(RYU):
        t = F.get(f, "")
        B = blocks(t, RYU_HEADS[lang]) or {}
        src = B.get(RYU_HEADS[lang][4], "")
        legal = B.get(RYU_HEADS[lang][5], "")
        for s in AIKIDO_SAYS[lang][:-1]:
            if s not in src:
                bad.append(f + ": the sources lack the statement「" + s[:28] + "」")
        if AIKIDO_SAYS[lang][-1] not in legal:
            bad.append(f + ": the legal frame lacks「" + AIKIDO_SAYS[lang][-1][:28] + "」")
        rest = t
        for s in AIKIDO_SAYS[lang]:
            rest = rest.replace(s, "")
        for w in AIKIDO_WORDS:
            if w in rest:
                bad.append(f + ": aikido named outside the pinned sentences「" + w + "」")
        for w in AIKIDO_TERMS:
            if w in t:
                bad.append(f + ": a word of aikido's practice「" + w.strip() + "」")
    return bad


COUNTERS = {"years_total": years_total, "years_teacher": years_teacher, "kamae": kamae, "kata": kata}

CHECKS = [
    ("The records: fields, kinds, numbering, sources that are kept quotations, own accounts that say so, an item of verification for every entry", schema),
    ("Every number, date and grade in an entry is in the quotations it names, in both languages", against_sources),
    ("The years agree with the page on the solitary school, the years under the teacher do not exceed them, and the grades and their date are the CV's", years_and_grades),
    ("Both READMEs carry the entries and the items of verification word for word", readme_tables),
    ("Experience and verification are apart: sections in order, no claim of a check in the record of experience, every item not done", separation),
    ("The disclosure links the record of conflicts of interest and restates its conditions, the name rule and rule 15, and the note of 2026-11-23 says the position is unchanged", disclosure),
    ("What is not handled is said in both READMEs; nothing claims an effect of ki; Sophaxis only where it is set aside", not_handled),
    ("No name of a person of the school", person_names),
    ("Copies of the canonical files and the licences are byte-identical (sha256)", rules.copies),
    ("No name of the operator's own university in any spelling, other place of creative work, self-title, item of rule 10 or single relative", rules.words_not_written),
    ("No subject that these repositories do not write about", rules.topics_not_written),
    ("No list of work for the operator", rules.no_tasks),
    ("No e-mail address in any file", rules.no_email),
    ("Workflows: actions pinned to commits, permissions, timeouts; Dependabot", rules.workflows),
    ("labels.yml makes the labels of the canonical workflows", lambda F: rules.labels(F)),
    ("CLAUDE.md carries rules 16, 17 and 18 (10 times)", rules.claude_md),
    ("The writing rules: です/ます, no second person, no bold, one dash per paragraph, short sentences", lambda F: rules.prose(F, PROSE)),
    ("Every number in prose is in the ledger of numbers, and every count matches the sources", lambda F: rules.numbers(F, PROSE, COUNTERS, PROSE)),
    ("README.md and README.en.md link each other, disclose the language model and name the licences", rules.readme_pair),
    ("The page of the self-given name: the name in its two files only, lore apart and labelled as fiction, the legal frame, kept quotations and statutes, no rank or borrowed names, the exception in CLAUDE.md", tenki_kenri_ryu),
    ("The operator's statement of 2026-12-01 on aikido is pinned in both pages, and nothing else in them names aikido or its practice", aikido_passage),
    (".zenodo.json: one creator with the ORCID iD, the licence of LICENSE, the disclosure, the licence sentence, related identifiers found in the repository", rules.zenodo),
]


def online(F):
    S = jload(F, SRC)
    bad, files = [], {}
    for k, q in S["quotes"].items():
        f = q["file"]
        if f not in files:
            url = "https://raw.githubusercontent.com/%s/main/%s" % (S["repository"], f)
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
                    files[f] = r.read().decode("utf-8")
            except Exception as e:
                files[f] = None
                bad.append("%s could not be fetched: %s" % (f, e))
        if files[f] is not None and q["text"] not in files[f]:
            bad.append("%s: the quotation %s is no longer in %s on main" % (S["repository"], k, f))
    for b in bad:
        print("  FAIL  " + b)
    print("\nonline: %d files, %d quotations, %d problems." % (len(files), len(S["quotes"]), len(bad)))
    return 1 if bad else 0


C = [c[0] for c in CHECKS]
BREAKS = [
    (C[0], "an entry with a field of verification", sub(EXP, '"id": "E2",', '"id": "E2",\n      "status": "checked",')),
    (C[0], "an entry citing a quotation that is not kept", sub(EXP, '"sources": ["coi-org"]', '"sources": ["coi-dojo"]')),
    (C[0], "a kind outside the vocabulary", sub(EXP, '"kind": "statement",\n      "ja": "稽古の所属団体', '"kind": "memory",\n      "ja": "稽古の所属団体')),
    (C[0], "an own account without its disclaimer", sub(EXP, "これは私自身の受け止めとして書くもので、確かめた事実ではありません。", "")),
    (C[0], "an entry with no item of verification", sub(VER, '"about": ["E6"]', '"about": ["E5"]')),
    (C[1], "an entry says 8 years", sub(EXP, "通算 7 年経験しました", "通算 8 年経験しました")),
    (C[1], "an entry names a place its source does not", sub(EXP, "本場である栃木です。", "本場である東京です。")),
    (C[1], "the English entry gives another number", sub(EXP, "For 4 years I studied", "For 5 years I studied")),
    (C[2], "the page on the solitary school says 8 years", sub(SRC, "本場である栃木で通算 7 年。", "本場である栃木で通算 8 年。")),
    (C[2], "the years under the teacher exceed the years of training", sub(SRC, "師範に 4 年間師事", "師範に 9 年間師事")),
    (C[2], "the CV moves the date of the fifth kyu", sub(SRC, "<p>心身統一合氣道 五級<span>2020 年 1 月 1 日", "<p>心身統一合氣道 五級<span>2019 年 1 月 1 日")),
    (C[2], "an entry gives the grade another date", sub(EXP, "心身統一道の初級を受けました。免状の日付は 2020-01-01 です。", "心身統一道の初級を受けました。免状の日付は 2021-01-01 です。")),
    (C[3], "README.md changes an entry", sub("README.md", "| E2 | 稽古の所属団体は、心身統一合氣道会です。 |", "| E2 | 稽古の所属団体は、合氣道の会です。 |")),
    (C[3], "README.en.md marks an item done", sub("README.en.md", "under rule 10. | Not done |", "under rule 10. | Done |")),
    (C[4], "the record of experience claims a check", sub("README.md", "各項目の出どころは、`verification/sources.json` の引用です。", "各項目は、団体の記録で確かめました。")),
    (C[4], "an item of verification is marked done", sub(VER, '"status": "not done"', '"status": "done"')),
    (C[4], "the section of verification comes before experience", lambda G: G.__setitem__("README.md", G["README.md"].replace("## 体験の記録\n", "## 体験の記録の前\n", 1).replace("## 検証\n", "## 体験の記録\n", 1).replace("## 体験の記録の前\n", "## 検証\n", 1))),
    (C[4], "the English record of experience says it was confirmed", sub("README.en.md", "No experience of training is added here.", "Every entry was confirmed by the organisation.")),
    (C[5], "README.en.md drops the link to the record of conflicts of interest", sub("README.en.md", "docs/conflicts-of-interest.en.md) of cpsbvbng26-dotcom", "docs/governance.md) of cpsbvbng26-dotcom")),
    (C[5], "README.md drops a condition", sub("README.md", "- 体験と検証を分けた形にします。\n", "")),
    (C[5], "README.md drops rule 15", sub("README.md", "独学の系列に、この主題を足しません。", "この記録は当事者の記録です。")),
    (C[5], "README.md drops that the organisation did not approve it", sub("README.md", "この記録は、団体の承認を受けたものではありません。\n", "")),
    (C[5], "README.md drops the note of 2026-11-23", sub("README.md", "### 2026-11-23 の追記", "### 追記")),
    (C[5], "README.en.md links another section of the record", sub("README.en.md", "#considered-on-2026-11-23)", "#dormant-conflicts-of-interest)")),
    (C[5], "README.md says the position was changed", sub("README.md", "利益相反の記録の立場は、変わっていません。", "利益相反の記録の立場は、改められました。")),
    (C[5], "README.en.md stops calling this the first-person record", sub("README.en.md", "This repository is still the first-person record.\n", "")),
    (C[5], "the kept quotation no longer says the position is unchanged", sub(SRC, "2026-11-20 の立場は、変わっていません。", "2026-11-20 の立場を改めました。")),
    (C[5], "the note of 2026-11-23 moves before the conditions", lambda G: G.__setitem__("README.en.md", G["README.en.md"].replace("The record of conflicts of interest sets these conditions:\n", "### Note of 2026-11-23\n\nThe record of conflicts of interest sets these conditions:\n", 1).replace("\n### Note of 2026-11-23\n\nA section", "\nA section", 1))),
    (C[6], "a claim about an effect of ki", add("README.md", "\n氣の原理には、体を整える効果があります。\n")),
    (C[6], "README.en.md drops that it makes no claim", sub("README.en.md", "- No claim is made about the effects of ki, either for or against.\n", "")),
    (C[6], "README.md names Sophaxis elsewhere", add("README.md", "\nこの記録は Sophaxis に載せます。\n")),
    (C[7], "a founder's name", add("README.md", "\n" + NAMES[0] + "\n")),
    (C[7], "a founder's name in Latin letters", add("README.en.md", "\n" + NAMES[3].capitalize() + "\n")),
    (C[7], "a name glued to the teacher", sub("README.md", "そのうち 4 年は、師範に師事しています。", "そのうち 4 年は、山" + "田師範に師事しています。")),
    (C[8], "one character of SECURITY.md", sub("SECURITY.md", "7 日以内", "8 日以内")),
    (C[8], "the note on the copies says the cross-repository check compares them all", sub("verification/copies.json", "そのほかの写しについては、横断の検査は、まだこのリポジトリを見ていません。", "横断の検査も、七つの写しを正本と突き合わせます。")),
    (C[9], "the university's name, romanised", add("README.md", "\n" + rules.dec("emVu") + " " + rules.dec("ZGFpZ2FrdQ==") + "\n")),
    (C[9], "a word for a single relative", add("README.md", "\n" + rules.RELATIVES[0] + "\n")),
    (C[9], "an item of rule 10", add("README.en.md", "\n" + rules.dec("c2VhbGFuZA==") + "\n")),
    (C[10], "a degree these repositories do not write about", add("README.en.md", "\n" + rules.dec("TUJB") + "\n")),
    (C[10], "a word for a political organisation", add("README.md", "\n" + rules.dec("5pS/5YWa") + "\n")),
    (C[11], "a list of work for the operator", add("README.md", "\n免状は" + "運営者が確かめる。\n")),
    (C[12], "an e-mail address", add("records/experience.json", "\nwriter" + "@" + "example.com\n")),
    (C[13], "an action named by its version", sub(".github/workflows/check.yml", "actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1", "actions/checkout@v7")),
    (C[13], "the check writes", sub(".github/workflows/check.yml", "contents: read", "contents: write")),
    (C[14], "labels.yml drops a label", sub(".github/workflows/labels.yml", 'gh label create "erratum"', 'gh label create "error"')),
    (C[15], "CLAUDE.md loses rule 17", sub("CLAUDE.md", "同意があっても渡さない。", "同意があれば渡す。")),
    (C[16], "a sentence not in です/ます", add("README.md", "\n記録は一人称で書く。\n")),
    (C[16], "you in English", add("README.en.md", "\nYour record is here.\n")),
    (C[17], "the prose says 8 years", sub("README.md", "運営者は、心身統一合氣道を通算 7 年経験しました。", "運営者は、心身統一合氣道を通算 8 年経験しました。")),
    (C[17], "the English prose says 5 years under the teacher", sub("README.en.md", "For 4 of those years", "For 5 of those years")),
    (C[17], "a number not in the ledger of numbers", add("README.md", "\n稽古は 300 回でした。\n")),
    (C[18], "README.md does not link the English page", sub("README.md", "[English](./README.en.md)", "English")),
    (C[21], ".zenodo.json loses the disclosure", sub(".zenodo.json", "Claude is not an author.", "Claude helped.")),
    (C[21], ".zenodo.json gives an affiliation", sub(".zenodo.json", '"orcid": "0009-0000-1406-0547"', '"orcid": "0009-0000-1406-0547", "affiliation": "x"')),
    (C[21], ".zenodo.json names the MIT licence", sub(".zenodo.json", '"license": "cc-by-4.0"', '"license": "mit"')),
    (C[21], ".zenodo.json names another repository in the title", sub(".zenodo.json", '"title": "budo-first-person-notes: ', '"title": "self-correction: ')),
]

T = "The page of the self-given name: the name in its two files only, lore apart and labelled as fiction, the legal frame, kept quotations and statutes, no rank or borrowed names, the exception in CLAUDE.md"
K = "The operator's statement of 2026-12-01 on aikido is pinned in both pages, and nothing else in them names aikido or its practice"
J, EN = RYU
BREAKS += [
    (T, "the Japanese page is removed", lambda G: G.pop(J)),
    (T, "the self-given name is dropped from its line", sub(J, "\n天機剣理流開祖 根本卓哉\n", "\n根本卓哉\n")),
    (T, "the English name line is changed", sub(EN, "\nTakuya Nemoto, founder of Tenki Kenri-ryū\n", "\nTakuya Nemoto\n")),
    (T, "the lore heading stops saying it is fiction", sub(J, "## 設定（創作であり、事実の主張ではありません）", "## 設定")),
    (T, "the lore drops that 217 is not measured", sub(J, "217 は設定上の数値で、測った値ではありません。\n", "")),
    (T, "the English lore drops that tests do not measure bodily intelligence", sub(EN, "Intelligence tests do not measure bodily intelligence.\n", "")),
    (T, "IQ217 placed in the principles", sub(J, "直観で振らず、数で確かめます。", "身体的知性 IQ217 で、直観で振らず、数で確かめます。")),
    (T, "a lore name placed in the legal frame", sub(EN, "The sword is a metaphor.\n", "The sword is a metaphor, as in Kesazu no tachi.\n")),
    (T, "IQ217 placed in the README", add("README.md", "\n開祖は IQ217 です。\n")),
    (T, "the lore says the forms are bodily", sub(J, "どれも考えの運びで、体を動かす手順はありません。", "どれも体の運びです。")),
    (T, "the legal frame drops that no organisation approved it", sub(J, "既存の流派から派生したものではなく、どの団体の承認も受けていません。\n", "")),
    (T, "the legal frame drops the lawyer sentence", sub(EN, "This reading has not been checked by a lawyer.\n", "")),
    (T, "the legal frame drops that J-PlatPat was not checked", sub(J, "商標の登録簿（J-PlatPat）には、この作業環境から届かず、確かめていません。\n", "")),
    (T, "a rank word as a claim", add(J, "\n開祖は免許皆伝です。\n")),
    (T, "monthly fees offered", add(J, "\n入門を受け付けます。\n")),
    (T, "a borrowed technique name", sub(J, "#### 窓読み", "#### 燕返し")),
    (T, "a borrowed style name in English", add(EN, "\nIt resembles Hiten Mitsurugi.\n")),
    (T, "the statute is misquoted", sub(J, "器具を隠して携帯していた者」", "器具を携帯していた者」")),
    (T, "a kept quotation of the page is no longer cited", sub(J, "（`tkr-errata`）", "")),
    (T, "a citation of a quotation that is not kept", sub(EN, "(`tkr-ten`)", "(`tkr-twelve`)")),
    (T, "the name written in the README", add("README.en.md", "\nThe operator is the founder of Tenki Kenri-ryū.\n")),
    (T, "the exception dropped from CLAUDE.md", sub("CLAUDE.md", "「天機剣理流開祖」の名乗りだけは", "名乗りは")),
    (T, "the English page has a posture fewer", sub(EN, "#### Fudemochi (holding the brush)", "Fudemochi (holding the brush)")),
    (T, "the pages lose their mutual link", sub(EN, "[日本語](./tenki-kenri-ryu.md)", "日本語")),
    (K, "the statement says it differs in nothing", sub(J, "ほかの点では、合気道と違うとも述べました。\n", "")),
    (K, "the English page drops that aikido is the art, not an organisation", sub(EN, "Aikido here is the name of a martial art, not of any organisation.\n", "")),
    (K, "the page explains aikido's reason of the sword", add(J, "\n合気道の剣の理は、相手と一つになることです。\n")),
    (K, "an aikido technique named", sub(J, "#### 空座", "#### 小手返し")),
    (K, "an English aikido word", add(EN, "\nThe forms are done after ukemi.\n")),
    (K, "the disclaimer of derivation dropped", sub(J, "天機剣理流は、どの合気道の流派や団体から派生したものでも、その一部でもなく、承認も受けていません。\n", "")),
    (C[17], "the page says 4 postures", sub(J, "構えは 3 つです。", "構えは 4 つです。")),
    (C[17], "the English page says 6 forms", sub(EN, "There are 5 forms.", "There are 6 forms.")),
    (C[17], "a number not in the ledger on the page", add(J, "\n稽古は 9 年です。\n")),
    (C[16], "a sentence of the page not in です/ます", add(J, "\n開祖は独りで立つ。\n")),
    (C[16], "bold on the page", sub(J, "天機剣理流開祖 根本卓哉", "**天機剣理流開祖 根本卓哉**")),
    (C[6], "a claim of an effect on the page", add(J, "\n稽古には健康によい働きがあります。\n")),
]

if __name__ == "__main__":
    F = rules.load()
    if "--online" in sys.argv:
        sys.exit(online(F))
    sys.exit(rules.run(CHECKS, BREAKS, F, sys.argv))
