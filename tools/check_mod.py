#!/usr/bin/env python3
"""Szybka kontrola moda przed wydaniem. Uruchom z dowolnego miejsca:

    python tools/check_mod.py

Niczego nie zmienia. BLAD = do poprawy (kod wyjscia 1), UWAGA = do przejrzenia.
"""
import collections
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT_DIRS = ("common", "customizable_localization", "decisions", "events",
               "history", "interface", "map", "missions", "music", "sound")
TOKEN = re.compile(r'#[^\n]*|"[^"]*"|\{|\}|=|[^\s{}=#"]+')
LOC = re.compile(r'^\s*([^\s:#"]+):\d*\s*"(.*)"')
SOURCE_EXT = (".psd", ".pdn", ".xcf", ".xlsx", ".bak")
UTF8_OK = {"interface/credits.txt"}

errors, warnings = [], []


def files(*dirs):
    for d in dirs:
        for path, _, names in os.walk(os.path.join(ROOT, d)):
            for name in sorted(names):
                full = os.path.join(path, name)
                yield full, os.path.relpath(full, ROOT).replace(os.sep, "/")


def is_blank(full):
    """Pusty plik tylko wygasza plik vanilli o tej samej nazwie."""
    with open(full, "rb") as fh:
        return not code_only(fh.read().decode("cp1252", "replace")).strip()


def code_only(text):
    """Tekst bez komentarzy (# w cudzyslowie to nie komentarz)."""
    return TOKEN.sub(lambda m: "" if m[0][0] == "#" else m[0], text)


events = collections.defaultdict(list)
for full, rel in files(*SCRIPT_DIRS):
    if not rel.endswith((".txt", ".gui", ".gfx", ".asset")):
        continue
    with open(full, "rb") as fh:
        raw = fh.read()
    if b"\xef\xbf\xbd" in raw:
        errors.append(f"{rel}: utracone znaki (U+FFFD), przywroc z gita")
    elif not raw.isascii() and rel not in UTF8_OK:
        try:
            if not code_only(raw.decode("utf-8")).isascii():
                errors.append(f"{rel}: zapisany w UTF-8, a gra czyta Windows-1252")
        except UnicodeDecodeError:
            pass
    text = raw.decode("cp1252", "replace")
    depth, head, block = 0, [], None
    for m in TOKEN.finditer(text):
        t = m[0]
        if t[0] == "#":
            continue
        if t == "{":
            if depth == 0:
                block = head[-2] if len(head) > 1 else None
            depth += 1
            head = []
        elif t == "}":
            depth -= 1
            head = []
            if depth < 0:
                line = text.count("\n", 0, m.start()) + 1
                errors.append(f"{rel}:{line}: o jedna klamre }} za duzo")
                break
        else:
            head.append(t)
            if (depth == 1 and rel.startswith("events/") and head[-3:-1] == ["id", "="]
                    and block in ("country_event", "province_event")):
                events[t].append(rel)
    if depth > 0:
        errors.append(f"{rel}: brakuje {depth} zamykajacych klamer")

for ident, where in events.items():
    if len(where) > 1:
        errors.append(f"event {ident} zdefiniowany {len(where)}x: {', '.join(sorted(set(where)))}")

texts = collections.defaultdict(list)
for full, rel in files("localisation"):
    if not rel.endswith(".yml"):
        continue
    with open(full, "rb") as fh:
        raw = fh.read()
    if not raw.startswith(b"\xef\xbb\xbf"):
        errors.append(f"{rel}: brak BOM, gra zignoruje plik")
    zone = "replace" if "/replace/" in rel else "zwykle"
    for line in raw.decode("utf-8-sig", "replace").splitlines():
        m = LOC.match(line)
        if m:
            texts[zone, m[1]].append(m[2])
clash = sum(len(set(v)) > 1 for v in texts.values())
if clash:
    warnings.append(f"lokalizacja: {clash} kluczy ma kilka roznych tekstow")

provinces = collections.defaultdict(list)
for full, rel in files("history/provinces"):
    m = re.match(r"\d+", os.path.basename(rel))
    if m and not is_blank(full):
        provinces[int(m[0])].append(os.path.basename(rel))
for ident, names in sorted(provinces.items()):
    if len(names) > 1:
        warnings.append(f"prowincja {ident} ma kilka plikow: {', '.join(names)}")

tags = set()
for full, rel in files("common/country_tags"):
    with open(full, encoding="cp1252") as fh:
        tags |= set(re.findall(r"^\s*(\w{3})\s*=", code_only(fh.read()), re.M))
history = collections.defaultdict(list)
for full, rel in files("history/countries"):
    if is_blank(full):
        continue
    history[os.path.basename(rel)[:3]].append(os.path.basename(rel))
for tag, names in sorted(history.items()):
    if tag not in tags:
        errors.append(f"history/countries/{names[0]}: tag {tag} nie istnieje (wielkosc liter?)")
    elif len(names) > 1:
        warnings.append(f"tag {tag} ma kilka plikow historii: {', '.join(names)}")

for full, rel in files("gfx", "common"):
    if rel.lower().endswith(SOURCE_EXT):
        warnings.append(f"{rel}: plik zrodlowy, gracze pobiora go niepotrzebnie")

for label, rows in (("UWAGA", warnings), ("BLAD", errors)):
    for row in rows:
        print(f"{label}  {row}")
print(f"\n{len(events)} eventow, {len(tags)} tagow | bledy: {len(errors)}, uwagi: {len(warnings)}")
sys.exit(bool(errors))
