#!/usr/bin/env python3
"""Check the links of the Customs Code to its own anchors, and pin the wordings of its findings.

Every link of the text to an anchor of the same text is read: the article and
the part its words name, and the article and the part its anchor stands in.
Self-references («частиною другою цієї статті») are checked against the parts
and points the article has.

The slice stands on the corpus and skeleton commits that contain this Code;
they are later than the commits the first slices pin.
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CORPUS = ROOT.parent / "source-of-truth"
DEFAULT_SKELETON = ROOT.parent / "skeleton"

CORPUS_COMMIT = "609a27dd067bbf7359defabee1b7860afe58bbb3"
SKELETON_COMMIT = "3478a9637edcd1a3d847a2c6adbf4b5335cc24fc"
SOURCE_SHA256 = "45193c142e3239dc7d15e479f39debf028b5b6846b8114da69defd3bfc9d2bcb"
NREG = "4495-17"
ACT_DIR = "4495-17"
SKELETON_SLUG = "4495-17"
SKELETON_LEAN = "customs"
EDITION_DATE = "2026-10-23"
EXPECTED_ARTICLES = 673

HEADING_RE = re.compile(r"^###### Стаття\s+(\d+(?:\s*-\s*\d+)*)\.?\s*(.*)$")
SECTION_RE = re.compile(r"^#{1,5}\s+\S")
LINK_RE = re.compile(r"\[([^\]]*)\]\([^)]*\)")

LIB = "CustomsReferences"
TITLE_ON_NEXT_LINE = False
BODY_NOTES = frozenset()

# (line, name, wording on the softened line, the words it must capture, their values)
PINS = [
    (10248, "storageRangeRefersTo", r"зазначеними у пунктах (8) (11) частини першої статті 238", ("8", "11"), (8, 9, 10, 11)),
    (10017, "storagePointExcluded", r"^пункт (11) частини першої статті 238 (виключ)", ("11", "виключ"), (11,)),
    (19180, "goodsOverdueDays", r"доставки товарів (крім) транспортних засобів особистого користування більше ніж на (двадцять) діб", ("крім", "двадцять"), (20,)),
    (19183, "goodsOverdueFine", r"штрафу в розмірі (однієї) (тисячі) неоподатковуваних", ("однієї", "тисячі"), (1000,)),
    (19189, "vehiclesOverdueDays", r"транспортних засобів (комерційного) призначення більше ніж на (двадцять) діб але не більше ніж на (тридцять) діб", ("комерційного", "двадцять", "тридцять"), (20, 30)),
    (19192, "vehiclesOverdueFine", r"штрафу в розмірі (п.яти) (тисяч) неоподатковуваних", ("п'яти", "тисяч"), (5000,)),
    (14168, "proceduresNamedByDecision", r"в абзацах (п.ятому) (восьмому) пункту 1 цієї частини", ("п'ятому", "восьмому"), (5, 8)),
    (14189, "proceduresNamedByNotice", r"в абзацах (п.ятому) (сьомому) пункту 1 цієї частини", ("п'ятому", "сьомому"), (5, 7)),
    (13880, "replyDaysFromReceipt", r"протягом (10) днів з дня (отримання) запиту", ("10", "отримання"), (10,)),
    (13898, "replyDaysFromSending", r"протягом (10) днів з дня (направлення) запиту", ("10", "направлення"), (10,)),
    (19426, "goodsOverstayDays", r"тимчасового ввезення товарів (крім) транспортних засобів особистого користування .*більше ніж на (двадцять) діб", ("крім", "двадцять"), (20,)),
    (19429, "goodsOverstayFine", r"штрафу в розмірі (двох) (тисяч) неоподатковуваних", ("двох", "тисяч"), (2000,)),
    (19432, "vehiclesOverstayDays", r"транспортних засобів (комерційного) призначення .*більше ніж на (двадцять) діб але не більше ніж на (тридцять) діб", ("комерційного", "двадцять", "тридцять"), (20, 30)),
    (19435, "vehiclesOverstayFine", r"штрафу в розмірі (п.яти) (тисяч) неоподатковуваних", ("п'яти", "тисяч"), (5000,)),
    (10134, "storageTermRangeRefersTo", r"зазначені у пунктах (8) (11) частини першої та у пункті 8 частини п.ятої статті 238", ("8", "11"), (8, 9, 10, 11)),
    (10842, "declarationChaptersNamed", r"декларації тимчасового зберігання визначені у главах (28) і (37) цього кодексу", ("28", "37"), (28, 37)),
    (9009, "temporaryStorageChapter", r"^глава (29) тимчасове зберігання$", ("29",), (29,)),
    (10782, "suspensionGroundsForDelay", r"призупинення митного оформлення відповідно до статей (399) і (400) цього кодексу", ("399", "400"), (399, 400)),
    (10059, "suspensionGroundsForStorage", r"призупинено відповідно до статей (399) (400) і (401) (1) цього кодексу", ("399", "400", "401", "1"), (399, 400, 40101)),
    (4671, "valueControlRefersToPart", r"передбачених частиною (двадцять) (другою) цієї статті", ("двадцять", "другою"), (22,)),
    (4668, "valueControlExcludedPart", r"^частину (двадцять) (другу) статті 58 (виключено)", ("двадцять", "другу", "виключено"), (22,)),
    (2940, "bindingInfoTermRefersToPoint", r"передбачений пунктом (6) частини першої статті 19 6", ("6",), (6,)),
    (2049, "bindingInfoTermPoint", r"^(7) щодо (зобов.язуючої) інформації протягом 30 днів", ("7", "зобов'язуючої"), (7,)),
    (2415, "entryIntoForceExceptionRefersTo", r"крім випадків передбачених частиною (четвертою) цієї статті", ("четвертою",), (4,)),
    (2427, "entryIntoForceExceptionPart", r"^(3) рішення митного органу набирає чинності з дня (відмінного)", ("3", "відмінного"), (3,)),
    (7086, "noticeHoursBeforeRelease", r"не пізніше ніж за (чотири) години до моменту фактичного випуску", ("чотири",), (4,)),
    (7089, "silenceHoursBeforeRelease", r"протягом (двох) годин з моменту отримання електронного повідомлення", ("двох",), (2,)),
    (23347, "transitionalPointOnGrain", r"^(9) (16) установити що у період дії воєнного стану", ("9", "16"), (916,)),
    (23362, "transitionalPointOnGuarantees", r"^(9) (16) установити що з 1 липня 2024 року", ("9", "16"), (916,)),
    (23944, "invoiceRegisteredDaysBefore", r"не пізніше ніж за (30) днів до дня подання", ("30",), (30,)),
    (23965, "refusalAfterInvoiceDays", r"з дати реєстрації податкової накладної .* (минуло) (30) днів", ("минуло", "30"), (30,)),
    (22963, "activitiesRangeRefersTo", r"зазначених у пунктах (2) (6) статті 404", ("2", "6"), (2, 3, 4, 5, 6)),
    (17662, "lastActivityPoint", r"^(5) експлуатація складу тимчасового зберігання", ("5",), (5,)),
]

GUARDS = [
]

EXPECTED_COUNTS = {'reference': 1316, 'selfReference': 1023, 'pin': 33}
EXPECTED_TALLIES = {'byKind': {'article': 389, 'bareArticle': 83, 'other': 176, 'part': 544, 'point': 124},
 'notInForce': [],
 'anchorMissing': [],
 'anchorElsewhere': [[13814, 191500, 190500], [17236, 4010100, 4000100], [17251, 4010100, 4000100]],
 'partElsewhere': [[18850, 2, 1], [18895, 2, 1], [24208, 2, 1], [24208, 2, 1]],
 'selfChecked': 1023,
 'selfMissing': [[10248, 1, '11'], [18850, 2, ''], [18874, 2, ''], [18895, 2, '']],
 'duplicatePoints': []}

EXTRA_LEAN = [
    "/-- The range «8–11» runs over point 11, which is excluded. -/",
    "theorem range_runs_over_the_excluded_point :",
    "    storagePointExcluded.all (storageRangeRefersTo.contains ·) = true := by",
    "  decide",
    "",
    "/-- Goods other than personal vehicles: over 20 days, 1000; commercial vehicles: over 20 days, 5000. -/",
    "theorem same_delay_two_fines :",
    "    goodsOverdueDays.all (vehiclesOverdueDays.contains ·) = true ∧ goodsOverdueFine ≠ vehiclesOverdueFine := by",
    "  decide",
    "",
    "/-- One sentence names paragraphs five to eight, the next one five to seven. -/",
    "theorem notice_names_a_shorter_range :",
    "    proceduresNamedByDecision ≠ proceduresNamedByNotice := by",
    "  decide",
    "",
    "/-- The same ten days run from receipt in one part and from sending in another. -/",
    "theorem same_term_two_starting_points :",
    "    replyDaysFromReceipt = replyDaysFromSending := by",
    "  decide",
    "",
    "/-- Temporary admission: goods other than personal vehicles, 2000; commercial vehicles, 5000. -/",
    "theorem same_overstay_two_fines :",
    "    goodsOverstayDays.all (vehiclesOverstayDays.contains ·) = true ∧ goodsOverstayFine ≠ vehiclesOverstayFine := by",
    "  decide",
    "",
    "/-- A second range «8–11» runs over the excluded point 11. -/",
    "theorem second_range_runs_over_the_excluded_point :",
    "    storagePointExcluded.all (storageTermRangeRefersTo.contains ·) = true := by",
    "  decide",
    "",
    "/-- The temporary storage declaration is in chapter 29; the reference names 28 and 37. -/",
    "theorem declaration_chapter_is_not_named :",
    "    temporaryStorageChapter.any (declarationChaptersNamed.contains ·) = false := by",
    "  decide",
    "",
    "/-- Two lists of suspension grounds: one has article 401-1, the other does not. -/",
    "theorem suspension_lists_differ :",
    "    suspensionGroundsForDelay.all (suspensionGroundsForStorage.contains ·) = true",
    "      ∧ suspensionGroundsForStorage.all (suspensionGroundsForDelay.contains ·) = false := by",
    "  decide",
    "",
    "/-- Part 23 refers to part 22, which is excluded. -/",
    "theorem part_refers_to_an_excluded_part :",
    "    valueControlRefersToPart = valueControlExcludedPart := by",
    "  decide",
    "",
    "/-- The term for binding information is in point 7; the reference names point 6. -/",
    "theorem binding_info_term_point_differs :",
    "    bindingInfoTermRefersToPoint ≠ bindingInfoTermPoint := by",
    "  decide",
    "",
    "/-- The exceptions are in part 3; the reference names part 4. -/",
    "theorem exception_part_differs :",
    "    entryIntoForceExceptionRefersTo ≠ entryIntoForceExceptionPart := by",
    "  decide",
    "",
    "/-- Release is allowed two hours after the notice, which must come four hours before release. -/",
    "theorem silence_term_shorter_than_notice :",
    "    (silenceHoursBeforeRelease.zip noticeHoursBeforeRelease).all (fun p => decide (p.1 < p.2)) = true := by",
    "  decide",
    "",
    "/-- Two transitional points carry the number 9-16. -/",
    "theorem two_points_share_a_number :",
    "    transitionalPointOnGrain = transitionalPointOnGuarantees := by",
    "  decide",
    "",
    "/-- Registered at least 30 days before; refused once 30 days have passed. -/",
    "theorem same_thirty_days_both_ways :",
    "    invoiceRegisteredDaysBefore = refusalAfterInvoiceDays := by",
    "  decide",
    "",
    "/-- The range «2–6» runs past the last point of article 404. -/",
    "theorem range_runs_past_the_last_point :",
    "    activitiesRangeRefersTo.any (fun n => lastActivityPoint.all (fun m => decide (m < n))) = true := by",
    "  decide",
    "",
]


ANCHOR_RE = re.compile(r'^<a id="n(\d+)"></a>\s*$')
INNER_RE = re.compile(r"\[([^\]]*)\]\(#n(\d+)\)")
STRUCK_NOTE_RE = re.compile(r"^> \{Стат(?:тю|ті|тя) (\d+(?:\s*-\s*\d+)*) (?:виключено|втратила чинність)")
STRUCK_TITLE_RE = re.compile(r"виключено|втратил[аи] чинність")
ARTICLE_IN_TEXT_RE = re.compile(r"стат\S+ (\d+(?:-\d+)*)")
BARE_RE = re.compile(r"^\d+(?:-\d+)*$")
PART_WORD_RE = re.compile(r"^(?:частин|пункт|підпункт|абзац|реченн)")
PART_NAMED_RE = re.compile(r"частин\S* ([а-яіїєґ']+)")
PART_AT_RE = re.compile(r"^(\d+)\\?\. ")
POINT_LABEL_RE = re.compile(r"^(\d+(?:-\d+)?)\\?\) ")
POINT_AT_RE = re.compile(r"^(?:\d+(?:-\d+)?\\?\)|[а-яіїєґ](?:-\d+)?\\?\)|\\?- |\*\*примітк|примітк)", re.I)
ORDINALS = {
    "перш": 1, "друг": 2, "трет": 3, "четверт": 4, "п'ят": 5, "шост": 6, "сьом": 7, "восьм": 8,
    "дев'ят": 9, "десят": 10, "одинадцят": 11, "дванадцят": 12, "тринадцят": 13, "чотирнадцят": 14,
    "п'ятнадцят": 15, "шістнадцят": 16, "сімнадцят": 17, "вісімнадцят": 18, "дев'ятнадцят": 19, "двадцят": 20,
}


def ordinal_of(word: str) -> int | None:
    for stem in sorted(ORDINALS, key=len, reverse=True):
        if word.startswith(stem) and len(word) - len(stem) <= 3:
            return ORDINALS[stem]
    return None


def lowered(text: str) -> str:
    text = text.replace("’", "'").replace("‘", "'").replace("ʼ", "'").replace("`", "'").replace("\\", "")
    return re.sub(r"\s+", " ", text).strip().lower()


def split_token(token: str, known: set) -> tuple | None:
    """«41-1» is an article, «39-41» is a run of articles: the headings decide. None: neither."""
    whole = tuple(int(piece) for piece in token.split("-"))
    if whole in known:
        return whole, whole
    runs = [(whole[:cut], whole[cut:]) for cut in range(1, len(whole))]
    runs = [(a, b) for a, b in runs if a in known and b in known and a < b]
    if len(runs) == 1:
        return runs[0]
    return None


def walk_references(lines: list[str], title_on_next_line: bool, body_notes: frozenset = frozenset()) -> dict:
    """Every link of the text to an anchor of the same text: the article and the part its words
    name, and the article and the part its anchor stands in.

    A part is the number a paragraph starts with («2. …»). In an article that numbers no
    paragraph, it is the count of paragraphs, without the points of a list and without notes."""
    headings: list[dict] = []
    anchors: dict[int, dict] = {}
    links: list[dict] = []
    struck_notes: set = set()
    article: dict | None = None
    seen: dict = defaultdict(int)
    pending: list[int] = []
    skip_title = False
    struck_block = False
    self_refs: list[dict] = []
    duplicates: list[dict] = []
    for line_no, line in enumerate(lines, 1):
        opening = "/\\*" in line
        closing = "\\*/" in line
        inside = struck_block or opening
        struck_block = inside and not closing
        anchor = ANCHOR_RE.match(line)
        if anchor:
            pending.append(int(anchor.group(1)))
            continue
        if not line.strip():
            continue
        heading = HEADING_RE.match(line)
        note = line.lstrip().startswith(">") and line_no not in body_notes
        text = line.lstrip("> ") if line_no in body_notes else line
        if heading:
            key = parse_key(heading.group(1))
            seen[key] += 1
            title = heading.group(2).strip()
            article = {
                "key": key, "code": code_of(key), "line": line_no, "headingOrdinal": seen[key],
                "excluded": bool(STRUCK_TITLE_RE.search(title.lower())),
                "numbered": False, "paragraphs": 0, "part": 0, "anchors": [],
                "points": defaultdict(set), "pending": [], "list": set(),
            }
            headings.append(article)
            skip_title = title_on_next_line and not title
            if title and not title_on_next_line:
                article["paragraphs"] = 1
                article["part"] = 1
        elif SECTION_RE.match(line):
            article = None
        struck = STRUCK_NOTE_RE.match(line)
        if struck:
            struck_notes.add(parse_key(struck.group(1)))
        if article is not None and not heading and not note and not inside:
            if skip_title:
                skip_title = False
            else:
                numbered = PART_AT_RE.match(text)
                if numbered:
                    article["numbered"] = True
                    article["part"] = int(numbered.group(1))
                elif not POINT_AT_RE.match(lowered(text)):
                    article["paragraphs"] += 1
                    if not article["numbered"]:
                        article["part"] = article["paragraphs"]
                label = POINT_LABEL_RE.match(text)
                if label and label.group(1) == "1":
                    article["list"] = set()
                if label:
                    if label.group(1) in article["list"]:
                        duplicates.append({"line": line_no, "article": article["code"], "part": article["part"], "point": label.group(1)})
                    article["points"][article["part"]].add(label.group(1))
                    article["list"].add(label.group(1))
                article["pending"].append((line_no, article["part"], lowered(INNER_RE.sub(r"\1", text))))
        for number in pending:
            if number in anchors:
                raise ParseError(f"line {line_no}: anchor n{number} twice")
            anchors[number] = {
                "line": line_no,
                "code": article["code"] if article else 0,
                "kind": "heading" if heading else "note" if note else "body",
                "struck": code_of(parse_key(struck.group(1))) if struck else 0,
                "part": article["part"] if article and not note else 0,
                "article": article,
            }
        pending = []
        if note or heading or inside:
            continue
        for found in INNER_RE.finditer(line):
            links.append({"line": line_no, "from": article["code"] if article else 0, "text": found.group(1), "anchor": int(found.group(2))})
    in_force = {h["key"] for h in headings if not h["excluded"]}
    known = {h["key"] for h in headings}
    references = [reference_of(link, anchors, known, in_force, struck_notes) for link in links]
    by_key = {h["key"]: h for h in headings if not h["excluded"]}
    for h in headings:
        for line_no, part, text in h["pending"]:
            if h["numbered"]:
                self_refs.extend(self_references(h, line_no, part, text))
            self_refs.extend(cross_references(h, line_no, text, by_key))
    for h in headings:
        h["parts"] = sorted(k for k in h["points"] if k) if h["numbered"] else []
        del h["anchors"], h["part"], h["points"], h["pending"], h["list"]
    return {
        "headings": headings, "struckNotes": sorted(code_of(k) for k in struck_notes),
        "references": references, "selfReferences": self_refs, "duplicatePoints": duplicates,
    }


ORD = "(?:" + "|".join(sorted(ORDINALS, key=len, reverse=True)) + r")[а-яіїєґ']{0,3}"
SELF_PARTS_RE = re.compile(r"частин[а-яіїє]* ((?:" + ORD + r"(?:, | і | та | або | - )?)+) цієї статті")
SELF_POINTS_RE = re.compile(r"пункт[а-яіїє]* ((?:\d+(?:-\d+)?(?:, | і | та | або | - )?)+) (?:частини (" + ORD + r") цієї статті|цієї частини)")


def self_references(article: dict, line_no: int, part: int, text: str) -> list[dict]:
    """«частиною другою цієї статті», «пунктом 2 частини першої цієї статті», «пунктами 1, 4 цієї
    частини»: does the article have that part, does the part have that point."""
    found: list[dict] = []
    parts = {k for k in article["points"] if k} | {p for _, p, _ in article["pending"] if p}
    for match in SELF_PARTS_RE.finditer(text):
        for word in re.split(r", | і | та | або | - ", match.group(1).strip()):
            number = ordinal_of(word)
            found.append({"line": line_no, "article": article["code"], "kind": "part", "part": number or 0,
                          "point": "", "exists": bool(number) and number in parts})
    for match in SELF_POINTS_RE.finditer(text):
        target = ordinal_of(match.group(2)) if match.group(2) else part
        labels = article["points"].get(target or 0, set())
        for piece in re.split(r", | і | та | або ", match.group(1).strip()):
            for label in resolve_labels(piece.strip(), labels):
                found.append({"line": line_no, "article": article["code"], "kind": "point", "part": target or 0,
                              "point": label, "exists": label in labels})
    return found


CROSS_PARTS_RE = re.compile(r"частин[а-яіїє]* ((?:" + ORD + r"(?:, | і | та | або | - )?)+) статті (\d+(?:-\d+)*) цього кодексу")
CROSS_POINTS_RE = re.compile(r"пункт[а-яіїє]* ((?:\d+(?:-\d+)?(?:, | і | та | або | - )?)+) частини (" + ORD + r") статті (\d+(?:-\d+)*) цього кодексу")


def cross_references(article: dict, line_no: int, text: str, by_key: dict) -> list[dict]:
    """«частиною третьою статті 545 цього Кодексу», «пунктом 5 частини шостої статті 100 цього
    Кодексу»: does the article named have that part, does the part have that point. Only for
    an article in force that numbers its parts."""
    found: list[dict] = []
    for match in CROSS_PARTS_RE.finditer(text):
        target = by_key.get(tuple(int(piece) for piece in match.group(2).split("-")))
        if not target or not target["numbered"]:
            continue
        parts = {k for k in target["points"] if k} | {p for _, p, _ in target["pending"] if p}
        for word in re.split(r", | і | та | або | - ", match.group(1).strip()):
            number = ordinal_of(word)
            found.append({"line": line_no, "article": article["code"], "kind": "crossPart", "part": number or 0,
                          "point": "", "exists": bool(number) and number in parts})
    for match in CROSS_POINTS_RE.finditer(text):
        target = by_key.get(tuple(int(piece) for piece in match.group(3).split("-")))
        if not target or not target["numbered"]:
            continue
        number = ordinal_of(match.group(2)) or 0
        labels = target["points"].get(number, set())
        for piece in re.split(r", | і | та | або ", match.group(1).strip()):
            for label in resolve_labels(piece.strip(), labels):
                found.append({"line": line_no, "article": article["code"], "kind": "crossPoint", "part": number,
                              "point": label, "exists": label in labels})
    return found


def resolve_labels(piece: str, labels: set) -> list[str]:
    """«4-1» is a point if the part has it; otherwise «1-3» is a run and its two ends are checked."""
    piece = piece.replace(" - ", "-")
    if piece in labels or "-" not in piece:
        return [piece]
    ends = piece.split("-")
    if len(ends) == 2 and int(ends[0]) < int(ends[1]):
        return ends
    return [piece]


def reference_of(link: dict, anchors: dict, known: set, in_force: set, struck_notes: set) -> dict:
    plain = lowered(link["text"])
    at = anchors.get(link["anchor"])
    record = {
        "line": link["line"], "from": link["from"], "text": link["text"], "anchor": link["anchor"],
        "kind": "other", "named": 0, "namedHigh": 0, "state": "none",
        "anchorLine": at["line"] if at else 0, "anchorAt": at["code"] if at else 0,
        "anchorKind": at["kind"] if at else "missing", "anchorStruck": at["struck"] if at else 0,
        "partNamed": 0, "partAt": at["part"] if at else 0,
        "partsNumbered": bool(at and at["article"] and at["article"]["numbered"]),
    }
    token = None
    in_text = ARTICLE_IN_TEXT_RE.findall(plain.replace(" - ", "-"))
    bare = plain.replace(" ", "")
    if len(in_text) == 1:
        record["kind"], token = "article", in_text[0]
    elif len(in_text) > 1:
        record["kind"] = "several"
    elif BARE_RE.match(bare):
        if at and (at["kind"] == "heading" or at["struck"]):
            record["kind"], token = "bareArticle", bare
        else:
            record["kind"] = "point"
    elif PART_WORD_RE.match(plain):
        record["kind"] = "part"
    if token is not None:
        whole = tuple(int(piece) for piece in token.split("-"))
        run = split_token(token, known | struck_notes)
        lo, hi = run if run else (whole, whole)
        if len(lo) > 3 or len(hi) > 3:
            raise ParseError(f"line {link['line']}: article token {token}")
        record["named"], record["namedHigh"] = code_of(lo), code_of(hi)
        states = ["inForce" if k in in_force else "excluded" if (k in known or k in struck_notes) else "absent" for k in (lo, hi)]
        record["state"] = states[0] if states[0] != "inForce" else states[1]
    named_parts = PART_NAMED_RE.findall(plain)
    before_article = plain.split("стат")[0]
    if len(named_parts) == 1 and plain.startswith("частин") and not re.search(r"\d| - |,| і | та ", before_article):
        record["partNamed"] = ordinal_of(named_parts[0]) or 0
    return record


def reference_tallies(references: list[dict], self_refs: list[dict], duplicates: list[dict]) -> dict:
    by_kind: dict[str, int] = defaultdict(int)
    for r in references:
        by_kind[r["kind"]] += 1
    numbered = [r for r in references if r["kind"] in ("article", "bareArticle")]
    return {
        "byKind": dict(sorted(by_kind.items())),
        "notInForce": [[r["line"], r["named"] if r["named"] == r["namedHigh"] or r["state"] != "inForce" else r["namedHigh"]] for r in numbered if r["state"] != "inForce"],
        "anchorMissing": [r["line"] for r in references if r["anchorKind"] == "missing"],
        "anchorElsewhere": [[r["line"], r["named"], r["anchorAt"]] for r in numbered
                            if r["state"] == "inForce" and r["anchorKind"] != "missing" and r["anchorAt"] != r["named"]],
        "partElsewhere": [[r["line"], r["partNamed"], r["partAt"]] for r in references
                          if r["partNamed"] and r["partAt"] and r["anchorKind"] == "body" and r["partNamed"] != r["partAt"]
                          and r["kind"] in ("part", "article") and (r["kind"] == "part" or r["anchorAt"] == r["named"])],
        "selfChecked": len(self_refs),
        "selfMissing": [[r["line"], r["part"], r["point"]] for r in self_refs if not r["exists"]],
        "duplicatePoints": [[r["line"], r["point"]] for r in duplicates],
    }


class ParseError(ValueError):
    pass


def parse_key(raw: str) -> tuple[int, ...]:
    parts = tuple(int(piece) for piece in re.split(r"\s*-\s*", raw) if piece)
    if not parts or len(parts) > 3 or any(part <= 0 for part in parts):
        raise ParseError(f"article key: {raw}")
    return parts


def code_of(key: tuple[int, ...]) -> int:
    a = key[0]
    b = key[1] if len(key) > 1 else 0
    c = key[2] if len(key) > 2 else 0
    if b >= 100 or c >= 100:
        raise ParseError(f"article key does not fit the code: {key}")
    return a * 10000 + b * 100 + c


def soften(line: str) -> str:
    text = (
        line.replace("’", "'")
        .replace("‘", "'")
        .replace("ʼ", "'")
        .replace("`", "'")
    )
    text = LINK_RE.sub(r"\1", text)
    text = re.sub(r"<[^>]+>", " ", text)
    text = text.replace("\\", "")
    text = text.lower()
    text = re.sub(r"[^0-9a-zа-яіїєґ'\s]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def git_head(path: Path) -> str:
    result = subprocess.run(
        ["git", "-C", str(path), "rev-parse", "HEAD"], check=True, capture_output=True, text=True
    )
    return result.stdout.strip()


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def number_pins(lines: list[str]) -> list[dict]:
    """Pinned wordings: the softened line must match, and the words it captures must be the pinned ones."""
    found: list[dict] = []
    for line_no, name, wording, words, values in PINS:
        soft = soften(lines[line_no - 1])
        match = re.search(wording, soft)
        if not match:
            raise ParseError(f"line {line_no}: {name} is worded differently: {soft}")
        if list(match.groups()) != list(words):
            raise ParseError(f"line {line_no}: {name} captured {match.groups()}")
        found.append({"line": line_no, "name": name, "words": list(words), "values": list(values)})
    return found


def check_guards(lines: list[str]) -> list[dict]:
    """A wording that must stand on exactly the pinned lines of the text, notes aside."""
    found: list[dict] = []
    for name, wording, expected in GUARDS:
        hits = [n for n, line in enumerate(lines, 1) if not line.lstrip().startswith(">") and re.search(wording, soften(line))]
        if hits != list(expected):
            raise ParseError(f"guard {name}: lines {hits}")
        found.append({"name": name, "lines": hits})
    return found


def check_blocks(lines: list[str]) -> list[dict]:
    """The body lines between two lines of the text, notes and anchors aside, are exactly the pinned ones."""
    found: list[dict] = []
    for name, first, last, expected in globals().get("BLOCKS", []):
        hits = [
            n for n in range(first, last + 1)
            if lines[n - 1].strip() and not lines[n - 1].lstrip().startswith(">") and not ANCHOR_RE.match(lines[n - 1])
        ]
        if hits != list(expected):
            raise ParseError(f"block {name}: lines {hits}")
        found.append({"name": name, "lines": hits})
    return found


def tallies(data: dict) -> dict:
    return reference_tallies(data["references"], data["selfReferences"], data["duplicatePoints"])


def check_corpus(data: dict) -> None:
    if data["counts"] != EXPECTED_COUNTS:
        raise ParseError(f"counts changed: {data['counts']}")
    if data["tallies"] != EXPECTED_TALLIES:
        raise ParseError(f"tallies changed: {data['tallies']}")


def self_test() -> None:
    known = {(41,), (41, 1), (39,)}
    assert split_token("41-1", known) == ((41, 1), (41, 1))
    assert split_token("39-41", known) == ((39,), (41,))
    assert split_token("7-9", known) is None
    assert ordinal_of("третьою") == 3 and ordinal_of("дванадцятій") == 12 and ordinal_of("цієї") is None
    text = [
        "###### Стаття 1. Перша",
        '<a id="n1"></a>',
        "1\\. Частина перша.",
        '<a id="n2"></a>',
        "2\\. Частина друга, [частиною першою](#n2) цієї статті, [статті 3](#n9), пунктом 2 частини першої цієї статті.",
        '<a id="n9"></a>',
        "> {Статтю 3 виключено на підставі Закону}",
    ]
    walked = walk_references(text, True)
    first, second = walked["references"]
    assert (first["partNamed"], first["partAt"]) == (1, 2)
    assert (second["named"], second["state"], second["anchorStruck"]) == (30000, "excluded", 30000)
    assert [(r["kind"], r["exists"]) for r in walked["selfReferences"]] == [("part", True), ("part", True), ("point", False)]


STATE = {"inForce": "inForce", "excluded": "excluded", "absent": "absent", "none": "none"}


def lean_bool(value: bool) -> str:
    return "true" if value else "false"


def lean_list(values: list) -> str:
    return "[" + ", ".join(str(v) for v in values) + "]"


def lean_pairs(values: list) -> str:
    return "[" + ", ".join("(" + ", ".join(str(x) for x in v) + ")" for v in values) + "]"


def emit_lean(data: dict) -> str:
    t = data["tallies"]
    missing = [[line, part] for line, part, _ in t["selfMissing"]]
    lines = [
        f"import {LIB}.Basic",
        "",
        "set_option maxHeartbeats 0",
        "set_option maxRecDepth 100000",
        "",
        f"namespace {LIB}.Generated",
        "",
        f"open {LIB}",
        "",
        f"/- Corpus commit `{data['corpusCommit']}`. -/",
        "",
        "/-- Every link of the text to an anchor of the same text. `named`: the article the words of",
        "the link name (its code; 0 if they name none). `anchorAt`: the article the anchor stands",
        "in. `partNamed`, `partAt`: the part the words name and the part the anchor stands in. -/",
        "def references : List Ref := [",
        *[
            f"  {{ line := {r['line']}, source := {r['from']}, kind := .{r['kind']}, named := {r['named']}, "
            f"state := .{r['state']}, anchorAt := {r['anchorAt']}, anchorBody := {lean_bool(r['anchorKind'] == 'body')}, "
            f"partNamed := {r['partNamed']}, partAt := {r['partAt']}, counted := {lean_bool(not r['partsNumbered'])} }},"
            for r in data["references"]
        ],
        "]",
        "",
        "/-- Every «частиною … цієї статті», «пунктом … частини … цієї статті», «пунктом … цієї",
        "частини», and the same about another article («… статті N цього Кодексу», `other`), where",
        "the article spoken of numbers its parts: does the part, or the point, exist. -/",
        "def selfReferences : List SelfRef := [",
        *[
            f"  {{ line := {r['line']}, article := {r['article']}, part := {r['part']}, point := {lean_bool(r['kind'] in ('point', 'crossPoint'))}, other := {lean_bool(r['kind'].startswith('cross'))}, "
            f"found := {lean_bool(r['exists'])} }},"
            for r in data["selfReferences"]
        ],
        "]",
        "",
        "/-- Lines where a part has a second point with a number it already has. -/",
        f"def duplicatePoints : List Nat := {lean_list([line for line, _ in t['duplicatePoints']])}",
        "",
        *[
            x
            for pin in data["pins"]
            for x in (f"/-- Line {pin['line']}: {' / '.join(pin['words'])}. -/", f"def {pin['name']} : List Nat := {lean_list(pin['values'])}")
        ],
        *([""] if data["pins"] else []),
        f"theorem reference_count : references.length = {len(data['references'])} := rfl",
        f"theorem self_reference_count : selfReferences.length = {len(data['selfReferences'])} := rfl",
        "",
        "/-- Links whose words name an article that is not in force: the line and the article. -/",
        "theorem named_articles_not_in_force :",
        "    (references.filter (·.namesDead)).map (fun r => (r.line, r.named)) =",
        f"      {lean_pairs(t['notInForce'])} := by",
        "  decide",
        "",
        "/-- Links whose words name an article in force while the anchor stands in another article. -/",
        "theorem anchors_in_another_article :",
        "    (references.filter (·.anchorElsewhere)).map (fun r => (r.line, r.named, r.anchorAt)) =",
        f"      {lean_pairs(t['anchorElsewhere'])} := by",
        "  decide",
        "",
        "/-- Links whose words name one part while the anchor stands in another: the line, the part",
        "named, the part the anchor stands in. Only articles that number their parts. -/",
        "theorem parts_elsewhere :",
        "    ((references.filter (fun r => r.partElsewhere && !r.counted)).map (fun r => (r.line, r.partNamed, r.partAt))) =",
        f"      {lean_pairs([x for x, r in zip(t['partElsewhere'], data['partElsewhereCounted']) if not r])} := by",
        "  decide",
        "",
        "/-- The same for articles that do not number their parts, where a part is a count of paragraphs. -/",
        "theorem parts_elsewhere_by_count :",
        "    ((references.filter (fun r => r.partElsewhere && r.counted)).length) =",
        f"      {sum(1 for r in data['partElsewhereCounted'] if r)} := by",
        "  decide",
        "",
        "/-- Self-references to a part or a point the article does not have: the line and the part. -/",
        "theorem self_references_missing :",
        "    (selfReferences.filter (fun r => !r.found)).map (fun r => (r.line, r.part)) =",
        f"      {lean_pairs(missing)} := by",
        "  decide",
        "",
        *EXTRA_LEAN,
        f"end {LIB}.Generated",
        "",
    ]
    return "\n".join(lines)


def build(corpus: Path, skeleton: Path) -> dict:
    self_test()
    if git_head(corpus) != CORPUS_COMMIT:
        raise SystemExit("source-of-truth HEAD is not the pinned commit")
    if git_head(skeleton) != SKELETON_COMMIT:
        raise SystemExit("skeleton HEAD is not the pinned commit")
    act = corpus / "acts" / ACT_DIR
    meta = json.loads((act / "meta.json").read_text(encoding="utf-8"))
    if sha256(act / "source.htm") != SOURCE_SHA256 or meta["sha256"] != SOURCE_SHA256:
        raise SystemExit("source.htm hash does not match the pin")
    if meta["nreg"] != NREG or meta["edition_date"] != EDITION_DATE:
        raise SystemExit("meta.json does not match the pin")
    text_path = act / "text.md"
    lines = text_path.read_text(encoding="utf-8").splitlines()
    parsed = walk_references(lines, TITLE_ON_NEXT_LINE, BODY_NOTES)
    if len(parsed["headings"]) != EXPECTED_ARTICLES:
        raise ParseError(f"heading count {len(parsed['headings'])}")
    check_headings_against_skeleton(parsed["headings"], skeleton)
    for r in parsed["references"]:
        del r["text"]
    data = {
        "corpusCommit": CORPUS_COMMIT,
        "skeletonCommit": SKELETON_COMMIT,
        "nreg": NREG,
        "editionDate": EDITION_DATE,
        "sourceSha256": SOURCE_SHA256,
        "textSha256": sha256(text_path),
        "articleCount": len(parsed["headings"]),
        "struckNotes": parsed["struckNotes"],
        "references": parsed["references"],
        "selfReferences": parsed["selfReferences"],
        "duplicatePoints": parsed["duplicatePoints"],
        "pins": number_pins(lines),
        "guards": check_guards(lines),
        "blocks": check_blocks(lines),
    }
    data["counts"] = {
        "reference": len(data["references"]),
        "selfReference": len(data["selfReferences"]),
        "pin": len(data["pins"]),
    }
    data["tallies"] = tallies(data)
    by_line = defaultdict(list)
    for r in data["references"]:
        by_line[r["line"]].append(r)
    data["partElsewhereCounted"] = [
        next(not r["partsNumbered"] for r in by_line[line] if r["partNamed"] == named and r["partAt"] == at)
        for line, named, at in data["tallies"]["partElsewhere"]
    ]
    check_corpus(data)
    return data


def check_headings_against_skeleton(headings: list[dict], skeleton: Path) -> None:
    """The headings of the text are the articles of the skeleton, in order, with the same codes."""
    saved = json.loads((skeleton / "data" / "skeleton.json").read_text(encoding="utf-8"))
    act = next(item for item in saved["acts"] if item["slug"] == SKELETON_SLUG)
    if act["lean"] != SKELETON_LEAN or [a["code"] for a in act["articles"]] != [h["code"] for h in headings]:
        raise ParseError("the headings are not the articles of the skeleton")


def write_outputs(data: dict) -> None:
    data_path = ROOT / "data" / "references.json"
    lean_path = ROOT / LIB / "Generated.lean"
    data_path.parent.mkdir(parents=True, exist_ok=True)
    data_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    lean_path.write_text(emit_lean(data), encoding="utf-8")


def main() -> None:
    corpus = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_CORPUS
    skeleton = Path(sys.argv[2]) if len(sys.argv) > 2 else DEFAULT_SKELETON
    data = build(corpus, skeleton)
    write_outputs(data)
    print(data["counts"])
    print(data["tallies"])


if __name__ == "__main__":
    main()
