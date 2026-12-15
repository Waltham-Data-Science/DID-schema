#!/usr/bin/env python3
"""Which v1 classes the six corpora hold, as a committed measurement.

WHY. [generic migration means every class is settled] (Jess Haley, 2026-12-10)
point (2), as amended by [corpora first] (2026-12-11): a v1 class the corpora
contain needs a settled v2 home, and a class absent from them gets its home
later. [the carry register lists v1 passthroughs] (2026-12-15) makes the tools
report each class the carry register carries whole as v1 as "not done" when a
corpus holds it and "deferred" when none does. That needs the corpora's class
census, which is not on a developer machine or a CI runner: the corpus zips
are. So the census is measured once from the zips and committed here with each
zip's sha256 and its document count (the denominator), like the other
snapshots in tools/ (decision_issues.json, open_work_issues.json).

A class the snapshot does not list for a corpus is ABSENT from it: the census
counts every document's `document_class.class_name`, so absence is measured,
over that corpus's document count. With no snapshot, or a snapshot that read
no document, every answer is "not measured", never "absent".

    python3 tools/corpus_class_census.py                # print the snapshot
    python3 tools/corpus_class_census.py --zips DIR     # re-measure DIR/*.zip

The zips are the corpora DID-matlab's corpus workflows read (20211116, B, Dab,
JH, PRED, Soph). Re-measuring rewrites tools/corpus_class_census.json; commit
it deliberately. This file is not a gate.
"""
import argparse
import datetime
import hashlib
import json
import os
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
SNAPSHOT = os.path.join(HERE, "corpus_class_census.json")

HELD, ABSENT, NOT_MEASURED = "held", "absent", "not measured"


def load(path=None):
    """The committed snapshot, or None when there is none."""
    path = path or SNAPSHOT
    if not os.path.exists(path):
        return None
    with open(path) as fh:
        blob = json.load(fh)
    if not isinstance(blob, dict) or not isinstance(blob.get("corpora"), dict):
        raise TypeError(f"{path} exists but carries no `corpora` map")
    return blob


def presence(v1_class, census):
    """(state, {corpus: n}) for one v1 class.

    `held`: at least one corpus holds a document of the class (the map names
    each corpus that does, with its count). `absent`: the census read documents
    in every corpus it lists and none is of the class. `not measured`: no
    census, or a corpus in it read no document (absence there would be the
    absence of a measurement)."""
    if not census or not census.get("corpora"):
        return NOT_MEASURED, {}
    held = {}
    blind = []
    for name, c in sorted(census["corpora"].items()):
        if not c.get("documents"):
            blind.append(name)
            continue
        n = (c.get("by_class") or {}).get(v1_class, 0)
        if n:
            held[name] = n
    if held:
        return HELD, held
    if blind:
        return NOT_MEASURED, {}
    return ABSENT, {}


def denominator(census):
    """'<corpus> <documents>, ...' for the census, the line every report starts with."""
    if not census or not census.get("corpora"):
        return "no corpus census"
    return ", ".join(f"{name} {c.get('documents', 0):,}"
                     for name, c in sorted(census["corpora"].items()))


def measure_zip(path):
    """{documents, unreadable_json, sha256, by_class} for one corpus zip."""
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    by_class, docs, bad = {}, 0, 0
    with zipfile.ZipFile(path) as zf:
        for nm in zf.namelist():
            if not nm.endswith(".json") or "__MACOSX" in nm:
                continue
            try:
                p = json.loads(zf.read(nm))
            except (ValueError, UnicodeDecodeError):
                bad += 1
                continue
            if not isinstance(p, dict):
                bad += 1
                continue
            p = p.get("document_properties", p)
            cn = ((p.get("document_class") or {}) if isinstance(p, dict) else {}).get("class_name")
            if not cn:
                bad += 1
                continue
            docs += 1
            by_class[cn] = by_class.get(cn, 0) + 1
    return {"zip": os.path.basename(path), "sha256": h.hexdigest(),
            "documents": docs, "json_files_not_a_document": bad,
            "by_class": dict(sorted(by_class.items()))}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--zips", help="directory of the corpus zips to re-measure")
    ap.add_argument("--out", default=SNAPSHOT)
    a = ap.parse_args(argv)
    if a.zips:
        zips = sorted(f for f in os.listdir(a.zips) if f.endswith(".zip"))
        if not zips:
            print(f"no .zip in {a.zips}: nothing measured, snapshot left alone")
            return 1
        corpora = {z[:-4]: measure_zip(os.path.join(a.zips, z)) for z in zips}
        blob = {
            "what": ("Per corpus, the number of v1 documents of each "
                     "`document_class.class_name` (tools/corpus_class_census.py)."),
            "measured": datetime.datetime.now(tz=datetime.timezone.utc).date().isoformat(),
            "corpora": corpora,
        }
        with open(a.out, "w") as fh:
            json.dump(blob, fh, indent=2)
            fh.write("\n")
    census = load(a.out)
    if census is None:
        print("DENOMINATOR: no corpus census snapshot; every class is not measured")
        return 0
    print(f"DENOMINATOR: {len(census['corpora'])} corpus/corpora, documents read: "
          f"{denominator(census)} (measured {census.get('measured', '?')})")
    for name, c in sorted(census["corpora"].items()):
        print(f"  {name}: {c.get('documents', 0):,} documents, "
              f"{len(c.get('by_class') or {})} classes, sha256 {c.get('sha256', '?')[:12]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
