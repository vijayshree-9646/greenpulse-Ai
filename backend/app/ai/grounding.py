"""Claim-level grounding of Copilot answers against deterministic, server-generated facts.

``verify.verify_figures`` only asks whether a number appears *somewhere* in the evidence. That cannot catch a
model that quotes the right number for the wrong entity ("+14.6% over greedy-by-priority" when 14.6% belongs to
greedy-by-benefit) or that drifts a figure (195.5% for 191.5%). Here every critical figure a tool returns is a
structured fact: metric identifier, entity, value, unit, active run ID and source artifact. A figure in the
answer is checked against the entity named next to it:

* verified   - the entity named in the same clause has this value (to the precision written) in a compatible unit
* matched    - no entity named, but the value is exactly one of the turn's facts
* supported  - not a structured fact, but present in the tool results, the page context or the question
* swapped    - the named entity has a different value, and this value belongs to another entity of the same metric
* contradicted - the named entity has a different value of the same order (a drifted or invented figure)
* unit_mismatch / sign_mismatch - the value matches but the unit or sign written contradicts the fact
* ambiguous  - the clause names only a family ("the greedy baseline") whose members have different values
* unsupported - the figure appears nowhere in the evidence
* unsupported_date - a full date that appears nowhere in the evidence
* unsupported_conclusion - an assertion the method rules out (apportionment, live forecast, trees cutting ambient PM2.5 ...)

The agent uses the report to ask the model for one bounded correction and, if problems remain, removes the
offending statements and shows the deterministic facts instead (see ``suppress``).
"""

from __future__ import annotations

import math
import re
from datetime import date
from typing import Any, Iterable

from .verify import METHOD_CONSTANTS, SMALL_INTEGER_LIMIT, STRIP_PATTERNS, _flatten

PROBLEMS = ("swapped", "contradicted", "unit_mismatch", "sign_mismatch", "ambiguous", "unsupported", "unsupported_date",
            "unsupported_conclusion")

# ---------------------------------------------------------------- facts


def _key(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(text).lower()).strip("_")


def make_fact(metric: str, entity: str, value: Any, unit: str, *, aliases: Iterable[str], source: str,
              run_id: str | None = None, context: str = "", decimals: int = 1, metric_terms: Iterable[str] = (),
              generic: Iterable[str] = (), nouns: Iterable[str] = (), label: str | None = None,
              requires_term: bool = False) -> dict[str, Any] | None:
    """One deterministic fact. ``aliases`` and ``generic`` are case-insensitive regular expressions: aliases name this
    entity specifically, ``generic`` names the family it shares with other entities (for ambiguity detection)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)):
        return None
    return {
        "id": f"{metric}[{_key(entity)}]" + (f"@{context}" if context else ""),
        "metric": metric, "family": f"{metric}@{context}", "entity": entity, "label": label or entity,
        "value": float(value), "unit": unit, "decimals": decimals, "aliases": list(aliases),
        "metric_terms": list(metric_terms), "generic": list(generic), "nouns": list(nouns),
        "run_id": run_id, "source": source, "requires_term": requires_term,
    }


def public_facts(facts: Iterable[dict[str, Any]]) -> dict[str, Any]:
    """The compact table sent to the model (and MCP clients) with a tool result: quote these values exactly."""
    facts = [f for f in facts if f]
    return {"columns": ["metric", "entity", "value", "unit"],
            "rows": [[f["metric"] + (f"@{f['family'].split('@', 1)[1]}" if f["family"].split("@", 1)[1] else ""), f["entity"],
                      display_value(f), display_unit(f)] for f in facts],
            "run_ids": sorted({f["run_id"] for f in facts if f.get("run_id")})}


def display_value(fact: dict[str, Any]) -> float | int:
    """The value as the model should quote it; whole numbers (counts) stay integers, so "232 pairs", not "232.0"."""
    value = fact["value"] * 100 if fact["unit"] == "share" else fact["value"]
    decimals = fact.get("decimals", 1)
    return int(round(value)) if decimals == 0 else round(value, decimals)


def display_unit(fact: dict[str, Any]) -> str:
    return "%" if fact["unit"] == "share" else ("" if fact["unit"] in ("score", "count", "p") else fact["unit"])


def format_fact(fact: dict[str, Any]) -> str:
    value = display_value(fact)
    decimals = fact.get("decimals", 1)
    text = f"{value:,.{decimals}f}" if decimals else f"{int(round(value)):,}"
    unit = display_unit(fact)
    sep = "" if unit in ("%", "") else " "
    run = f"; run {fact['run_id']}" if fact.get("run_id") else ""
    return f"{fact['label']}: {text}{sep}{unit} ({fact['source']}{run})"


# ---------------------------------------------------------------- answer parsing

NUMBER_RE = re.compile(r"(?<![\w.,])([-−+]?)(\d{1,3}(?:,\d{2,3})*,\d{3}(?:\.\d+)?(?![\d,])|\d+(?:\.\d+)?)(?![\w.]\d)")
UNITS = [
    ("%", re.compile(r"\s?(?:%|per ?cent\b)", re.I)),
    ("pp", re.compile(r"\s?(?:percentage points?|pp\b)", re.I)),
    ("µg/m²", re.compile(r"\s?(?:µg|μg|ug)\s?/\s?(?:m²|m2)\b", re.I)),
    ("µg/m³", re.compile(r"\s?(?:µg|μg|ug|micrograms?)\s?(?:/|per)\s?(?:m³|m3|m\^3|cubic met(?:re|er))", re.I)),
    ("t/yr", re.compile(r"\s?(?:t|tonnes?|tons?)\s?(?:/\s?(?:yr|year)|\s+(?:per|a)\s+year)\b", re.I)),
    ("kg/yr", re.compile(r"\s?kg\b", re.I)),
    ("°C", re.compile(r"\s?(?:°\s?C|degrees? c(?:elsius)?\b)", re.I)),
    ("m²", re.compile(r"\s?(?:m²|m2\b|square met(?:re|er)s?)", re.I)),
    ("km", re.compile(r"\s?(?:km|kilomet(?:re|er)s?)\b", re.I)),
]
COMPATIBLE = {"%": {"%", "share"}, "µg/m³": {"µg/m³", "µg/m³/yr"}, "kg/yr": {"kg/yr"}, "t/yr": {"t/yr"}, "°C": {"°C"},
              "m²": {"m²"}, "pp": {"pp"}, "µg/m²": set(), "km": set()}
YEAR_IN_EVIDENCE = re.compile(r"(?<!\d)((?:19|20)\d{2})(?!\d)")
TOP_N = re.compile(r"\btop[- ]$", re.I)
NOUN_RE = re.compile(r"[\s-]{0,2}([a-zA-Z][a-zA-Z-]{2,})")
NOT_NOUNS = {"per", "and", "or", "to", "in", "of", "on", "for", "vs", "versus", "than", "with", "at", "from", "over", "by", "the",
             "a", "an", "is", "was", "were", "are", "while", "but", "lower", "higher", "more", "less", "fewer", "above", "below"}
SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"'(\[])|\n+")
CLAUSE_SPLIT = re.compile(r",\s|;\s|\s(?:and|while|whereas|but|versus|vs\.?|compared (?:with|to))\s", re.I)
NEGATION = re.compile(r"\b(?:not|no|never|cannot|can't|isn't|aren't|doesn't|don't|does not|do not|did not|didn't|rather than|"
                      r"instead of|neither|nor|without|unlike|nothing)\b", re.I)
METRIC_WORDS = re.compile(r"\b(?:accuracy|precision|recall|hit rate|false[- ]alarm|F1|AUC|ROC|Brier|MAE|RMSE|R2|share|p-value|"
                          r"Mann[- ]Kendall|slope|tau|objective|cooling|canopy|prevalence|correlation|Spearman|rho)\b|\bp\s*[=<>]", re.I)
MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], start=1)}
ISO_DATE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
DMY_DATE = re.compile(r"\b(\d{1,2})\s+(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?,?\s+(\d{4})\b", re.I)
MDY_DATE = re.compile(r"\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+(\d{1,2}),?\s+(\d{4})\b", re.I)

# Conclusions the method rules out, each checked per sentence and skipped when the sentence is negated.
GAP = r"(?:[^.]|\.(?=\d))"  # any character within one sentence; the decimal point of "PM2.5" does not end it


def _rule(pattern: str) -> re.Pattern[str]:
    return re.compile(pattern.replace("[^.]", GAP), re.I)


CONCLUSIONS = [
    ("source_apportionment", _rule(r"\b(?:is|are|represents?|constitutes?|gives?|provides?|measures?|shows?)\b[^.]{0,40}\bsource apportionment\b"),
     "The fire share is a model sensitivity, not measured source apportionment."),
    ("fires_cause", _rule(r"\b(?:crop |stubble )?fires?\b[^.]{0,30}\b(?:caused?|are responsible for)\b[^.]{0,25}\d"),
     "B1 estimates a model sensitivity to fire features; it does not show that fires caused a stated share."),
    ("live_forecast", _rule(r"\b(?:tomorrow(?:'s)?|next[- ]day)\b[^.]{0,60}\b(?:will be|will reach|will exceed|is forecast|is expected to)\b|"
                                 r"\bforecasts? (?:for )?tomorrow\b"),
     "B2 is a historical evaluation; there is no live forecast."),
    ("trees_cut_ambient", _rule(r"\b(?:trees?|planting|canopy|plan)\b[^.]{0,60}\b(?:will|would)\b[^.]{0,20}\b(?:reduce|lower|cut|improve)\b"
                                     r"[^.]{0,30}\b(?:ambient|air quality|concentrations?|pollution levels?|aqi)\b"),
     "B3 is a conditional deposition estimate, not a change in ambient PM2.5."),
    ("pm_in_priority", _rule(r"\bpm\s?(?:2\.5|10)\b[^.]{0,40}\b(?:raises?|increases?|changes?|affects?|drives?)\b[^.]{0,25}\bpriority\b"),
     "PM2.5 is context only; it never changes the campus priority."),
    ("lst_is_air", _rule(r"\b(?:LST|land surface temperature)\b[^.]{0,30}\bis (?:the )?air temperature\b"),
     "Land surface temperature is not air temperature."),
]


def _clean(text: str) -> str:
    """Markdown emphasis, code and math marks removed (they sit between numbers and units)."""
    return re.sub(r"[*_`$]+", "", text)


def _mask(text: str) -> str:
    masked = text
    for pattern in (*STRIP_PATTERNS, DMY_DATE, MDY_DATE):
        masked = pattern.sub(lambda m: " " * len(m.group(0)), masked)
    return masked


def _unit_after(text: str, end: int) -> tuple[str | None, str | None]:
    tail = text[end:end + 40]
    for unit, pattern in UNITS:
        if pattern.match(tail):
            return unit, None
    noun = NOUN_RE.match(tail)
    if noun and noun.group(1).lower() not in NOT_NOUNS:
        return None, noun.group(1).lower()
    return None, None


def _value_matches(target: float, decimals: int, sign: str, value: float, unit: str) -> bool:
    candidates = [value, value * 100] if unit == "share" else [value]
    tolerance = 0.5 * 10 ** (-decimals) + 1e-9
    for candidate in candidates:
        if sign in ("-", "−") and candidate > 0:
            continue
        if sign == "+" and candidate < 0:
            continue
        magnitude = abs(candidate)
        if abs(round(magnitude, decimals) - target) <= tolerance or abs(magnitude - target) <= tolerance:
            return True
        if decimals == 0 and int(magnitude) == target:
            return True
    return False


def _sign_conflict(target: float, decimals: int, sign: str, value: float, unit: str) -> bool:
    """The magnitude matches but the written sign contradicts the fact."""
    return bool(sign) and not _value_matches(target, decimals, sign, value, unit) and _value_matches(target, decimals, "", value, unit)


def _unit_ok(unit: str | None, noun: str | None, fact: dict[str, Any]) -> bool:
    if unit is not None:
        return fact["unit"] in COMPATIBLE.get(unit, {unit})
    if noun is not None:
        # "200 runs" is not a 200% gain; a count fact may name the nouns it is written with.
        if fact["unit"] == "count":
            return not fact.get("nouns") or any(noun.startswith(n) for n in fact["nouns"])
        return fact["unit"] in ("score", "p")
    return True


def _comparable(target: float, fact: dict[str, Any]) -> bool:
    expected = abs(display_value(fact))
    if expected == 0:
        return target < 1
    return abs(target - expected) / expected <= 0.5


def _mentions(text: str, facts: list[dict[str, Any]]) -> list[tuple[int, int, dict[str, Any]]]:
    out = []
    for fact in facts:
        for alias in fact["aliases"]:
            for match in re.finditer(alias, text, re.I):
                out.append((match.start(), match.end(), fact))
    return out


def _metric_filter(text: str, facts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Facts whose metric terms appear in the clause; all of them when the clause names no metric of theirs."""
    named = [f for f in facts if any(re.search(term, text, re.I) for term in f.get("metric_terms") or [])]
    return named or facts


def _at(mentions: list[tuple[int, int, dict[str, Any]]], best: tuple[int, int, dict[str, Any]]) -> list[dict[str, Any]]:
    """Every fact named at the chosen mention (an alias can name several facts of one entity, or two tools' entities)."""
    out: list[dict[str, Any]] = []
    for start, end, fact in mentions:
        if start < best[1] and end > best[0] and fact not in out:
            out.append(fact)
    return out


def _named_facts(clause: str, clause_start: int, position: int, sentence: str, facts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Facts of the entity named next to a figure: the nearest mention in its clause, else the nearest preceding
    mention in its sentence, else the nearest following one."""
    local = _mentions(clause, facts)
    if local:
        pos = position - clause_start
        best = min(local, key=lambda m: min(abs(m[0] - pos), abs(m[1] - pos)))
        return _at(local, best)
    mentions = _mentions(sentence, facts)
    before = [m for m in mentions if m[1] <= position]
    if before:
        return _at(mentions, max(before, key=lambda m: m[1]))
    after = [m for m in mentions if m[0] >= position]
    if after:
        return _at(mentions, min(after, key=lambda m: m[0]))
    return []


def _term_in(fact: dict[str, Any], text: str) -> bool:
    return any(re.search(term, text, re.I) for term in fact.get("metric_terms") or [])


def _in_bag(target: float, decimals: int, values: list[float]) -> bool:
    tolerance = 0.5 * 10 ** (-decimals) + 1e-9
    for value in values:
        for candidate in (abs(value), abs(value) * 100):
            if abs(round(candidate, decimals) - target) <= tolerance or abs(candidate - target) <= tolerance:
                return True
            if decimals == 0 and int(candidate) == target:
                return True
    return False


def _dates(text: str) -> list[tuple[str, str]]:
    found = []
    for m in ISO_DATE.finditer(text):
        found.append((m.group(0), f"{m.group(1)}-{m.group(2)}-{m.group(3)}"))
    for m in DMY_DATE.finditer(text):
        found.append((m.group(0), _iso(m.group(3), m.group(2), m.group(1))))
    for m in MDY_DATE.finditer(text):
        found.append((m.group(0), _iso(m.group(3), m.group(1), m.group(2))))
    return [(literal, iso) for literal, iso in found if iso]


def _iso(year: str, month: str, day: str) -> str | None:
    try:
        return date(int(year), MONTHS[month[:3].lower()], int(day)).isoformat()
    except (KeyError, ValueError):
        return None


def _evidence_dates(sources: Iterable[Any]) -> set[str]:
    out: set[str] = set()

    def walk(value: Any) -> None:
        if isinstance(value, str):
            out.update(iso for _, iso in _dates(value))
        elif isinstance(value, dict):
            for item in value.values():
                walk(item)
        elif isinstance(value, (list, tuple)):
            for item in value:
                walk(item)
    for source in sources:
        walk(source)
    return out


def _evidence_years(sources: Iterable[Any]) -> set[str]:
    """Years named anywhere in the evidence: values, strings and keys (e.g. "test_2025")."""
    out: set[str] = set()

    def walk(value: Any) -> None:
        if isinstance(value, bool) or value is None:
            return
        if isinstance(value, str):
            out.update(YEAR_IN_EVIDENCE.findall(value))
        elif isinstance(value, int) and 1990 <= value <= 2100:
            out.add(str(value))
        elif isinstance(value, dict):
            for key, item in value.items():
                walk(str(key))
                walk(item)
        elif isinstance(value, (list, tuple)):
            for item in value:
                walk(item)
    for source in sources:
        walk(source)
    return out


def _segments(text: str) -> list[tuple[int, str]]:
    out, start = [], 0
    for match in SENTENCE_SPLIT.finditer(text):
        out.append((start, text[start:match.start()]))
        start = match.end()
    out.append((start, text[start:]))
    return [(s, seg) for s, seg in out if seg.strip()]


def _clauses(sentence: str) -> list[tuple[int, str]]:
    out, start = [], 0
    for match in CLAUSE_SPLIT.finditer(sentence):
        out.append((start, sentence[start:match.start()]))
        start = match.end()
    out.append((start, sentence[start:]))
    return out


# ---------------------------------------------------------------- the check


def check_answer(answer: str, facts: Iterable[dict[str, Any]], sources: Iterable[Any] = (), extra_numbers: Iterable[float] = (),
                 extra_text: Iterable[str] = ()) -> dict[str, Any]:
    facts = [f for f in facts if f]
    sources = list(sources)
    bag: list[float] = [float(v) for v in METHOD_CONSTANTS] + [float(v) for v in extra_numbers]
    for source in sources:
        _flatten(source, bag)
    for fact in facts:
        bag.append(fact["value"])
    known_dates = _evidence_dates([*sources, *extra_text])
    known_years = _evidence_years([*sources, *extra_text]) | {iso[:4] for iso in known_dates}
    count_nouns = {n for f in facts for n in f.get("nouns") or []}
    text = _clean(answer)
    masked = _mask(text)
    claims: list[dict[str, Any]] = []
    for s_start, sentence in _segments(text):
        s_masked = masked[s_start:s_start + len(sentence)]
        clauses = _clauses(sentence)
        names = [(start, end) for start, end, _ in _mentions(sentence, facts)]
        for match in NUMBER_RE.finditer(s_masked):
            sign, literal = match.group(1), match.group(2).replace(",", "")
            decimals = len(literal.split(".")[1]) if "." in literal else 0
            target = float(literal)
            unit, noun = _unit_after(sentence, match.end())
            if "." not in literal and target <= SMALL_INTEGER_LIMIT and unit != "%":
                continue
            position = match.start(2)
            if any(start <= match.start() and match.end() <= end for start, end in names):
                continue  # part of an entity's name ("fires within 200 km"), not a claim
            if decimals == 0 and not sign and TOP_N.search(sentence[max(0, match.start() - 6):match.start()]):
                # a cut-off ("the top 40 cells"), not a value of the entity named nearby: checked against the evidence only
                in_evidence = _in_bag(target, 0, bag)
                claims.append({"text": match.group(2), "value": target, "unit": None, "sentence": sentence.strip()[:240],
                               "status": "supported" if in_evidence else "unsupported",
                               **({} if in_evidence else {"reason": "This figure does not appear in the retrieved data."})})
                continue
            if (decimals == 0 and len(match.group(2)) == 4 and 1990 <= target <= 2100 and unit is None
                    and not any(noun and noun.startswith(n) for n in count_nouns)):
                # a year: checked like a date, against the years the retrieved data contain
                if known_years and match.group(2) not in known_years:
                    claims.append({"text": match.group(2), "value": None, "unit": "year", "sentence": sentence.strip()[:240],
                                   "status": "unsupported_date", "expected": None,
                                   "reason": "This year does not appear in the retrieved data."})
                continue
            c_start, clause = next(((cs, c) for cs, c in clauses if cs <= position < cs + len(c) + 1), (0, sentence))
            claim = {"text": (sign + match.group(2) + (unit or "")).strip(), "value": -target if sign in ("-", "−") else target,
                     "unit": unit, "sentence": sentence.strip()[:240], "status": "supported"}
            claims.append(_classify(claim, target, decimals, sign, unit, noun, clause, c_start, position, sentence, facts, bag))
        for literal, iso in _dates(sentence):
            if known_dates and iso not in known_dates:
                claims.append({"text": literal, "value": None, "unit": "date", "sentence": sentence.strip()[:240],
                               "status": "unsupported_date", "expected": None,
                               "reason": "This date does not appear in the retrieved data."})
        if not NEGATION.search(sentence) and not sentence.rstrip().endswith("?"):
            for rule, pattern, reason in CONCLUSIONS:
                if pattern.search(sentence):
                    claims.append({"text": pattern.search(sentence).group(0)[:80], "value": None, "unit": None,
                                   "sentence": sentence.strip()[:240], "status": "unsupported_conclusion", "rule": rule,
                                   "reason": reason})
    figures = [c for c in claims if c.get("unit") not in ("date", "year") and c["status"] != "unsupported_conclusion"]
    problems = [c for c in claims if c["status"] in PROBLEMS]
    if problems:
        status = "unverified_figures"
    elif not figures:
        status = "no_figures"
    else:
        status = "verified"
    return {"status": status, "checked": len(figures),
            "unverified": list(dict.fromkeys(c["text"] for c in problems))[:8],
            "claims": claims[:40], "problems": problems[:12],
            "grounded": sum(1 for c in claims if c["status"] == "verified")}


def _classify(claim, target, decimals, sign, unit, noun, clause, c_start, position, sentence, facts, bag):
    def with_fact(status: str, fact: dict[str, Any], **extra) -> dict[str, Any]:
        claim.update(status=status, metric_id=fact["id"], entity=fact["entity"], run_id=fact.get("run_id"), source=fact["source"], **extra)
        return claim

    in_bag = _in_bag(target, decimals, bag)
    # Facts such as a model's MAE count only when the sentence names their metric (a concentration is not an error).
    facts = [f for f in facts if not f.get("requires_term") or _term_in(f, clause) or _term_in(f, sentence)]
    own = _named_facts(clause, c_start, position, sentence, facts)
    if own:
        named_metric = [f for f in own if any(re.search(t, clause, re.I) for t in f.get("metric_terms") or [])]
        if named_metric:
            scoped = named_metric
        elif METRIC_WORDS.search(clause) and any(f.get("metric_terms") for f in own):
            scoped = []  # the clause names a metric these facts do not cover (e.g. accuracy): not a structured claim
        else:
            scoped = own
        for fact in scoped:
            if _unit_ok(unit, noun, fact) and _value_matches(target, decimals, sign, fact["value"], fact["unit"]):
                return with_fact("verified", fact)
        for fact in scoped:
            if unit and fact["unit"] not in COMPATIBLE.get(unit, {unit}) and _value_matches(target, decimals, sign, fact["value"], fact["unit"]):
                return with_fact("unit_mismatch", fact, expected=display_value(fact), expected_unit=display_unit(fact),
                                 reason=f"The data give this value in {display_unit(fact) or 'no unit'}, not {unit}.")
            if _unit_ok(unit, noun, fact) and _sign_conflict(target, decimals, sign, fact["value"], fact["unit"]):
                return with_fact("sign_mismatch", fact, expected=display_value(fact), reason="The sign contradicts the data.")
        usable = [f for f in scoped if _unit_ok(unit, noun, f)]
        for fact in usable:
            others = [o for o in facts if o["family"] == fact["family"] and o not in own
                      and _value_matches(target, decimals, sign, o["value"], o["unit"])]
            if others:
                return with_fact("swapped", fact, expected=display_value(fact), belongs_to=others[0]["entity"],
                                 reason=f"The data give {display_value(fact)}{display_unit(fact)} for {fact['entity']}; "
                                        f"{claim['text']} is the value for {others[0]['entity']}.")
        for fact in usable:
            crossed = [o for o in own if o not in scoped and o["entity"] == fact["entity"] and _unit_ok(unit, noun, o)
                       and _value_matches(target, decimals, sign, o["value"], o["unit"])]
            if crossed:
                return with_fact("swapped", fact, expected=display_value(fact), belongs_to=f"{crossed[0]['entity']}: {crossed[0]['metric']}",
                                 reason=f"The data give {display_value(fact)}{display_unit(fact)} for the {fact['metric']} of "
                                        f"{fact['entity']}; {claim['text']} is its {crossed[0]['metric']}.")
        if in_bag:
            return claim  # in the evidence under another label: supported, not a structured claim
        comparable = [f for f in usable if _comparable(target, f)]
        if comparable:
            fact = min(comparable, key=lambda f: abs(abs(display_value(f)) - target))
            return with_fact("contradicted", fact, expected=display_value(fact),
                             reason=f"The data give {display_value(fact)}{display_unit(fact)} for {fact['entity']}.")
    else:
        matching = [f for f in facts if _unit_ok(unit, noun, f) and _value_matches(target, decimals, sign, f["value"], f["unit"])]
        for family in dict.fromkeys(f["family"] for f in matching):
            members = [f for f in facts if f["family"] == family]
            distinct = {display_value(f) for f in members}
            generic = any(re.search(g, sentence, re.I) for f in members for g in f.get("generic") or [])
            if generic and len(distinct) > 1:
                fact = next(f for f in matching if f["family"] == family)
                return with_fact("ambiguous", fact, candidates=[{"entity": f["entity"], "value": display_value(f)} for f in members],
                                 reason="The figure is not tied to a named entity, and the entities of this metric have different values.")
        if matching:
            return with_fact("matched", matching[0])
    if in_bag or target == 0:
        return claim
    claim.update(status="unsupported", reason="This figure does not appear in the retrieved data.")
    return claim


# ---------------------------------------------------------------- correction and suppression


def correction_prompt(report: dict[str, Any], facts: list[dict[str, Any]]) -> str:
    lines = ["Your previous answer contains statements that do not match the GreenPulse data:"]
    for problem in report["problems"][:8]:
        lines.append(f"- \"{problem['text']}\" ({problem['status'].replace('_', ' ')}): {problem.get('reason', '')}")
    lines += ["",
              "Rewrite the whole answer. Use only figures from the tool results or the table below, copied exactly. Write the "
              "entity (model, baseline, monitor, zone or plan) next to every figure. Do not compute new figures. Do not claim "
              "source apportionment, a live forecast or a change in ambient PM2.5. Keep the follow-up block.", "",
              "Verified facts (active runs):", "| id | entity | value | unit |", "|---|---|---|---|"]
    for fact in facts[:40]:
        lines.append(f"| {fact['id']} | {fact['entity']} | {display_value(fact)} | {display_unit(fact)} |")
    return "\n".join(lines)


def suppress(answer: str, report: dict[str, Any], facts: list[dict[str, Any]]) -> tuple[str, list[str]]:
    """Drop the statements with problems; append the relevant deterministic facts. Returns (answer, removed)."""
    bad_sentences = {p["sentence"] for p in report["problems"]}
    kept_blocks, removed = [], []
    for block in re.split(r"\n", answer):
        clean_block = _clean(block)
        sentences = _segments(clean_block)
        if not sentences:
            kept_blocks.append(block)
            continue
        flagged = [s for _, s in sentences if s.strip()[:240] in bad_sentences]
        if not flagged:
            kept_blocks.append(block)
            continue
        removed.extend(s.strip() for s in flagged)
        survivors = [s.strip() for _, s in sentences if s.strip()[:240] not in bad_sentences]
        if survivors and not block.lstrip().startswith(("|", "-", "*", "1", "2", "3", "4", "5", "6", "7", "8", "9")):
            kept_blocks.append(" ".join(survivors))
    kept = "\n".join(kept_blocks).strip()
    families = {p.get("metric_id", "").split("[")[0] for p in report["problems"] if p.get("metric_id")}
    relevant = [f for f in facts if f["metric"] in families] or facts
    lines = [format_fact(f) for f in relevant[:12]]
    meaningful = len(re.findall(r"[A-Za-z]{3,}", kept)) >= 12
    note = (f"{len(removed)} statement{'s' if len(removed) != 1 else ''} removed because {'its' if len(removed) == 1 else 'their'} "
            "figures or claims did not match the GreenPulse data.")
    if not meaningful:
        body = ("I could not produce an answer whose figures all match the GreenPulse data, so the relevant figures are listed "
                "directly from the data instead.")
        text = body + ("\n\n" + "\n".join(f"- {line}" for line in lines) if lines else "")
    else:
        text = kept + f"\n\n_{note}_" + ("\n\nFigures from the data:\n" + "\n".join(f"- {line}" for line in lines) if lines else "")
    return text, removed
