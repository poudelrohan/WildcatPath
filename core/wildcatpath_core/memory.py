"""Memory: facts a student tells WildcatPath about themselves ("I'm a CS junior").

The rewrite step (chat.py) asks the model for search keywords AND these facts
in one JSON reply. This module:

    parse_rewrite(reply)              -> (keywords, facts)  cleans the model's reply
    merge_facts(memory, facts, when)  -> new memory         newer facts win

Memory shape (stored per student, Phase 7.5):

    {
      "major":          {"value": "Computer Science", "said_at": "2026-12-18T14:02:11Z"},
      "minor":          {...}, "classification": {...}, "catalog_year": {...}, "gpa": {...},
      "courses": {"CS 340": {"name": "...", "status": "done", "grade": "B", "said_at": "..."}},
      "notes":   [{"text": "wants to graduate in spring 2028", "said_at": "..."}]
    }
"""

import json
import re

SINGLE_FIELDS = ("major", "minor", "classification", "catalog_year", "gpa")
CLASSIFICATIONS = {"freshman", "sophomore", "junior", "senior", "graduate"}
COURSE_STATUSES = {"done", "in_progress", "planned"}
GRADES = re.compile(r"^(A|A-|B\+|B|B-|C\+|C|C-|D\+|D|D-|F|P|W|I)$")
COURSE_CODE = re.compile(r"^([A-Z]{2,4})\s*(\d{3}[A-Z]?)$")
CATALOG_YEAR = re.compile(r"^(\d{4})\s*[-–/]\s*(\d{2}|\d{4})$")
MAX_TEXT = 100  # longest major, minor or course name we keep
MAX_NOTE = 200
MAX_NOTES = 20  # oldest notes are dropped past this


# ---- parse_rewrite: the model's reply -> (keywords, facts) ----


def parse_rewrite(reply: str) -> tuple[str, dict]:
    """Keywords and cleaned facts from the model's JSON reply.

    The model sometimes wraps JSON in ```json fences or answers in plain text.
    The chat must never break because of that: anything that isn't valid JSON
    is treated as plain keywords (first line) with no facts.
    """
    text = reply.strip()
    start, end = text.find("{"), text.rfind("}")
    try:
        data = json.loads(text[start:end + 1]) if start != -1 and end > start else None
    except json.JSONDecodeError:
        data = None
    if not isinstance(data, dict):
        first_line = text.splitlines()[0].strip() if text else ""
        return first_line, {}

    keywords = str(data.get("keywords") or "").strip()
    keywords = keywords.splitlines()[0].strip() if keywords else ""
    return keywords, clean_facts(data.get("facts"))


def clean_facts(raw) -> dict:
    """Only the fields we know, with valid values. Anything doubtful is dropped.

    A single field set to null means the student said it no longer applies
    ("I dropped my minor"); it's kept as None so merge_facts removes it.
    """
    if not isinstance(raw, dict):
        return {}
    facts: dict = {}
    for name in SINGLE_FIELDS:
        if name in raw:
            value = raw[name] if raw[name] is None else _clean_single(name, raw[name])
            if value is not None or raw[name] is None:
                facts[name] = value
    courses = [c for c in map(_clean_course, _as_list(raw.get("courses"))) if c]
    if courses:
        facts["courses"] = courses
    notes = [n for n in map(_clean_note, _as_list(raw.get("notes"))) if n]
    if notes:
        facts["notes"] = notes
    return facts


def _as_list(value) -> list:
    return value if isinstance(value, list) else []


def _clean_single(name: str, value):
    if name == "gpa":
        try:
            gpa = float(value)
        except (TypeError, ValueError):
            return None
        return round(gpa, 2) if 0.0 <= gpa <= 4.0 else None
    if not isinstance(value, str) or not value.strip():
        return None
    value = " ".join(value.split())
    if name == "classification":
        value = value.lower()
        return value if value in CLASSIFICATIONS else None
    if name == "catalog_year":
        match = CATALOG_YEAR.match(value)
        if not match:
            return None
        first, second = match.groups()
        second = second if len(second) == 4 else first[:2] + second  # "2026-27" -> 2027
        return f"{first}-{second}" if int(second) == int(first) + 1 else None
    return value[:MAX_TEXT]  # major, minor


def _clean_course(raw) -> dict | None:
    if not isinstance(raw, dict) or not isinstance(raw.get("code"), str):
        return None
    match = COURSE_CODE.match(raw["code"].strip().upper())
    if not match:
        return None
    course = {"code": f"{match.group(1)} {match.group(2)}"}  # "cs340" -> "CS 340"
    status = str(raw.get("status") or "").strip().lower().replace(" ", "_").replace("-", "_")
    if status in COURSE_STATUSES:
        course["status"] = status
    grade = str(raw.get("grade") or "").strip().upper()
    if GRADES.match(grade):
        course["grade"] = grade
        course.setdefault("status", "done")  # a grade means it's finished
    name = raw.get("name")
    if isinstance(name, str) and name.strip():
        course["name"] = " ".join(name.split())[:MAX_TEXT]
    return course


def _clean_note(raw) -> str | None:
    if not isinstance(raw, str):
        return None
    note = " ".join(raw.split())
    return note[:MAX_NOTE] if note else None


# ---- merge_facts: old memory + new facts -> new memory ----


def merge_facts(memory: dict, facts: dict, said_at: str) -> dict:
    """A new memory dict; the old one is not changed.

    - single fields: the newer value wins; None removes it
    - courses: matched by code, so "in progress" then "done, B" stays one entry
    - notes: no repeats (case ignored), only the newest MAX_NOTES kept
    """
    merged = {key: value for key, value in memory.items()}

    for name in SINGLE_FIELDS:
        if name not in facts:
            continue  # not mentioned: no change
        if facts[name] is None:
            merged.pop(name, None)
        else:
            merged[name] = {"value": facts[name], "said_at": said_at}

    if facts.get("courses"):
        courses = {code: dict(c) for code, c in memory.get("courses", {}).items()}
        for course in facts["courses"]:
            entry = courses.get(course["code"], {})
            entry.update({k: v for k, v in course.items() if k != "code"})
            entry["said_at"] = said_at
            courses[course["code"]] = entry
        merged["courses"] = courses

    if facts.get("notes"):
        notes = list(memory.get("notes", []))
        seen = {n["text"].lower() for n in notes}
        for text in facts["notes"]:
            if text.lower() not in seen:
                notes.append({"text": text, "said_at": said_at})
                seen.add(text.lower())
        merged["notes"] = notes[-MAX_NOTES:]

    return merged


# ---- memory_for_prompt: memory -> lines the model reads ----

STATUS_WORDS = {"done": "done", "in_progress": "taking now", "planned": "planned"}


def memory_for_prompt(memory: dict) -> str:
    """What we know about the student, one fact per line, for the <student> block."""
    labels = {"major": "Major", "minor": "Minor", "classification": "Classification",
              "catalog_year": "Catalog year", "gpa": "GPA"}
    lines = [f"{label}: {memory[name]['value']}" for name, label in labels.items() if name in memory]
    for code, course in sorted(memory.get("courses", {}).items()):
        parts = [code + (f" ({course['name']})" if course.get("name") else "")]
        if course.get("status"):
            parts.append(STATUS_WORDS.get(course["status"], course["status"]))
        if course.get("grade"):
            parts.append(f"grade {course['grade']}")
        lines.append("Course: " + ", ".join(parts))
    lines += [f"Note: {note['text']}" for note in memory.get("notes", [])]
    return "\n".join(lines)


# ---- forget_facts: the student removes facts on the memory page ----


def forget_facts(memory: dict, items: list) -> dict:
    """A new memory without the listed facts. Each item is one of:
    {"field": "gpa"}, {"course": "CS 340"} or {"note": "works part-time"}.
    Unknown or malformed items are ignored."""
    forgotten = {key: value for key, value in memory.items()}
    for item in items if isinstance(items, list) else []:
        if not isinstance(item, dict):
            continue
        if item.get("field") in SINGLE_FIELDS:
            forgotten.pop(item["field"], None)
        elif isinstance(item.get("course"), str) and forgotten.get("courses"):
            courses = {k: v for k, v in forgotten["courses"].items() if k != item["course"]}
            forgotten["courses"] = courses
            if not courses:
                forgotten.pop("courses")
        elif isinstance(item.get("note"), str) and forgotten.get("notes"):
            notes = [n for n in forgotten["notes"] if n["text"] != item["note"]]
            forgotten["notes"] = notes
            if not notes:
                forgotten.pop("notes")
    return forgotten
