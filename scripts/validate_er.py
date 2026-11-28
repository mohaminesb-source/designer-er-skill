#!/usr/bin/env python3
"""Check a designER (.er) file for structural / semantic problems.

Usage: python validate_er.py project.er
Exit code 0 = OK, 1 = problems found.
"""

from __future__ import annotations

import json
import sys

REQUIRED_TOP = [
    "_main", "erDesign", "erRestructuring", "erTranslation",
    "schemaDesign", "editorData", "showNotesDataMenu",
]
TYPES = {
    "Entity", "Relationship", "Attribute", "Participation",
    "Generalization", "GeneralizationChild", "Table", "Column", "ForeignKey",
}
FIELDS = {
    "Entity": {"_id", "_name", "_x", "_y", "_mag"},
    "Relationship": {"_id", "_name", "_x", "_y"},
    "Attribute": {"_id", "_name", "_identifier", "_externalIdentifier",
                  "_cardinality", "_parentId", "_x", "_y"},
    "Participation": {"_id", "_entityId", "_tableId", "_relationshipId",
                      "_cardinality", "_externalIdentifier", "_role"},
    "Generalization": {"_id", "_type", "_entityId"},
    "GeneralizationChild": {"_id", "_entityId", "_generalizationId"},
    "Table": {"_id", "_name", "_x", "_y", "_mag"},
    "Column": {"_id", "_name", "_type", "_identifier", "_unique",
               "_nullable", "_tableId", "_tableIndex"},
    "ForeignKey": {"_id", "_referencingColumnId", "_referencedColumnId"},
}
CARDINALITIES = {"0_1", "1_1", "0_N", "1_N"}


def validate(doc: dict) -> list[str]:
    errors: list[str] = []
    for key in REQUIRED_TOP:
        if key not in doc:
            errors.append(f"missing top-level key: {key}")

    design = doc.get("erDesign") or {}
    model = design.get("model") or {}
    items = model.get("itemsArray")
    if not isinstance(items, list):
        return errors + ["erDesign.model.itemsArray is not a list"]

    by_id = {}
    seen_order = set()
    for index, item in enumerate(items):
        kind = item.get("__type")
        if kind not in TYPES:
            errors.append(f"item {index}: unknown __type {kind!r}")
            continue
        missing = FIELDS[kind] - set(item)
        if missing:
            errors.append(f"item {index} ({kind}): missing {sorted(missing)}")
        iid = item.get("_id")
        if iid in by_id:
            errors.append(f"duplicate item id {iid}")
        by_id[iid] = item
        seen_order.add(iid)

        if kind in ("Entity", "Relationship", "Table"):
            if not item.get("_name"):
                errors.append(f"item {index}: empty name")
        if kind in ("Attribute", "Participation", "Generalization",
                    "GeneralizationChild", "Column", "ForeignKey"):
            for ref in ("_parentId", "_entityId", "_relationshipId",
                        "_generalizationId", "_tableId",
                        "_referencingColumnId", "_referencedColumnId"):
                if ref in item and item[ref] is not None and item[ref] not in seen_order:
                    errors.append(
                        f"item {index} ({kind}): {ref}={item[ref]} references "
                        f"an item that is not earlier in itemsArray"
                    )
        if kind == "Attribute" and item.get("_cardinality") not in CARDINALITIES:
            errors.append(f"attribute {item.get('_name')}: bad cardinality")
        if kind == "Participation" and item.get("_cardinality") not in CARDINALITIES:
            errors.append(f"participation {iid}: bad cardinality")

    entities = [i for i in items if i.get("__type") == "Entity"]
    relationships = [i for i in items if i.get("__type") == "Relationship"]
    attributes = [i for i in items if i.get("__type") == "Attribute"]
    participations = [i for i in items if i.get("__type") == "Participation"]
    generalizations = [i for i in items if i.get("__type") == "Generalization"]

    names = {}
    for item in entities + relationships:
        name = item.get("_name")
        if name in names:
            errors.append(f"duplicate entity/relationship name {name!r}")
        names[name] = item["_id"]

    children = set()
    for item in items:
        if item.get("__type") == "GeneralizationChild":
            children.add(item["_entityId"])

    for ent in entities:
        has_id = any(a.get("_identifier") and a.get("_parentId") == ent["_id"]
                     for a in attributes)
        if ent["_id"] in children and has_id:
            errors.append(
                f"entity {ent['_name']} is a generalization child and must "
                f"not have an identifier"
            )
        if ent["_id"] not in children and not has_id:
            errors.append(f"entity {ent['_name']} has no identifier")

    for rel in relationships:
        parts = [p for p in participations if p["_relationshipId"] == rel["_id"]]
        if len(parts) < 2 or len(parts) > 3:
            errors.append(
                f"relationship {rel['_name']} has {len(parts)} participations "
                f"(must be 2 or 3)"
            )
        if len(parts) == 3:
            for p in parts:
                if not p["_cardinality"].endswith("_N"):
                    errors.append(
                        f"ternary relationship {rel['_name']} has a participation "
                        f"whose maximum cardinality is not N"
                    )
        ents = [p["_entityId"] for p in parts]
        if len(parts) == 2 and ents[0] == ents[1]:
            for p in parts:
                if not p["_role"]:
                    errors.append(
                        f"recursive relationship {rel['_name']} needs roles"
                    )
            if any(p["_externalIdentifier"] for p in parts):
                errors.append(
                    f"recursive relationship {rel['_name']} cannot use external identification"
                )
        if any(p["_externalIdentifier"] for p in parts):
            rel_attrs = [a for a in attributes if a["_parentId"] == rel["_id"]]
            if rel_attrs:
                errors.append(
                    f"relationship {rel['_name']} uses external identification "
                    f"and cannot have attributes"
                )

    for gen in generalizations:
        if gen.get("_type") not in {"p_e", "p_o", "t_e", "t_o"}:
            errors.append(f"generalization {gen['_id']}: bad _type")
        kids = [i for i in items
                if i.get("__type") == "GeneralizationChild"
                and i["_generalizationId"] == gen["_id"]]
        if len(kids) < 2:
            errors.append(
                f"generalization {gen['_id']} has fewer than 2 children"
            )

    uid = model.get("uid")
    if isinstance(uid, int) and by_id and uid <= max(by_id):
        errors.append(f"model.uid ({uid}) must be greater than every item id")

    return errors


def main(argv=None):
    argv = argv or sys.argv[1:]
    if not argv:
        print("usage: python validate_er.py project.er")
        return 2
    with open(argv[0], "r", encoding="utf-8") as handle:
        doc = json.load(handle)
    errors = validate(doc)
    if errors:
        print("PROBLEMS (structural errors or design issues):")
        for error in errors:
            print("  -", error)
        return 1
    print("OK: valid designER file")
    return 0


if __name__ == "__main__":
    sys.exit(main())
