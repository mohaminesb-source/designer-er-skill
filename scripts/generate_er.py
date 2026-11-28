#!/usr/bin/env python3
"""
Generate a designER (.er) file from a compact JSON specification.

The output is the JSON document that designer.polito.it (designER 1.0.258)
writes when you press Save.  It can be loaded with "Open project" / Ctrl+O.

Usage:
    python generate_er.py spec.json -o project.er
    python generate_er.py spec.json            # writes project.er next to spec
    python generate_er.py --format            # print the spec schema

Spec schema (all coordinates optional, auto-layout is used when omitted):

{
  "entities": [
    {
      "name": "STUDENT",
      "x": -400, "y": -150,                  // optional, canvas coords
      "attributes": [
        {"name": "id", "identifier": true},
        {"name": "name"},
        {"name": "address", "attributes": [   // composite attribute
          {"name": "street"}, {"name": "city"}
        ]},
        {"name": "phone", "cardinality": "0_N"}   // multivalued
      ]
    }
  ],
  "relationships": [
    {
      "name": "ENROLLS",
      "x": 0, "y": -150,                     // optional
      "attributes": [{"name": "grade"}],
      "participations": [
        {"entity": "STUDENT", "cardinality": "0_N"},
        {"entity": "COURSE",  "cardinality": "0_N"}
      ]
    }
  ],
  "generalizations": [
    {"parent": "PERSON", "type": "t_e", "children": ["STUDENT", "PROFESSOR"]}
  ]
}

Cardinalities: "0_1", "1_1", "0_N", "1_N".
Generalization types: "p_e" (partial/exclusive), "p_o" (partial/overlapping),
                      "t_e" (total/exclusive), "t_o" (total/overlapping).
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys

# ---------------------------------------------------------------------------
# Constants mirrored from the application bundle
# ---------------------------------------------------------------------------

CARDINALITIES = {"0_1", "1_1", "0_N", "1_N"}
GENERALIZATION_TYPES = {"p_e", "p_o", "t_e", "t_o"}

# Canvas geometry (designER draws entities 180x100, relationship diamonds 188x100)
ENTITY_HALF_W = 90
ENTITY_HALF_H = 50
RELATION_HALF_W = 94
RELATION_HALF_H = 50
ATTR_RADIUS = 165          # distance of an attribute from its parent's centre
SUBATTR_RADIUS = 95
ENTITY_SPACING_X = 430
ENTITY_SPACING_Y = 340


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def sanitize_name(value: str, *, upper: bool = False) -> str:
    """Mirror Entity.setName / Relationship.setName / Attribute.setName."""
    value = str(value).strip()
    value = re.sub(r"\s+", "_", value)
    value = re.sub(r"[^A-Za-z0-9_]", "", value)
    value = re.sub(r"^\d+", "", value)
    if upper:
        value = value.upper()
    if not value:
        raise ValueError(f"invalid (empty after sanitizing) name: {value!r}")
    return value


def sanitize_role(value: str) -> str:
    """Mirror Participation.setRole."""
    value = re.sub(r"\s", "_", str(value).strip())
    value = re.sub(r"[^A-Za-z0-9_]", "", value)
    value = re.sub(r"^\d+", "", value)
    return value


class Builder:
    def __init__(self, spec: dict):
        self.spec = spec
        self.items: list[dict] = []
        self.next_id = 1
        self.entity_ids: dict[str, int] = {}
        self.relationship_ids: dict[str, int] = {}
        self.attribute_ids: dict[int, dict[str, int]] = {}
        self.entity_attrs: dict[str, list[dict]] = {}
        self.entity_pos: dict[str, tuple[float, float]] = {}
        self.rel_pos: dict[str, tuple[float, float]] = {}
        self.generalization_ids: dict[str, int] = {}
        self.child_entities: set[str] = set()

    # -- ids -------------------------------------------------------------
    def new_id(self) -> int:
        value = self.next_id
        self.next_id += 1
        return value

    # -- validation ------------------------------------------------------
    def validate(self):
        entities = self.spec.get("entities", [])
        relationships = self.spec.get("relationships", [])
        generalizations = self.spec.get("generalizations", [])

        if not isinstance(entities, list) or not isinstance(relationships, list):
            raise ValueError("'entities' and 'relationships' must be lists")

        names = set()
        for ent in entities:
            name = sanitize_name(ent["name"], upper=True)
            if name in names:
                raise ValueError(f"duplicate entity/relationship name: {name}")
            names.add(name)
        for rel in relationships:
            name = sanitize_name(rel["name"], upper=True)
            if name in names:
                raise ValueError(f"duplicate entity/relationship name: {name}")
            names.add(name)

        for gen in generalizations:
            if gen.get("type", "p_e") not in GENERALIZATION_TYPES:
                raise ValueError(
                    f"invalid generalization type {gen.get('type')!r} "
                    f"(use one of {sorted(GENERALIZATION_TYPES)})"
                )
            for child in gen.get("children", []):
                self.child_entities.add(sanitize_name(child, upper=True))

        # entity identifier rules
        for ent in entities:
            name = sanitize_name(ent["name"], upper=True)
            attrs = ent.get("attributes", [])
            has_id = any(a.get("identifier") for a in attrs)
            if name in self.child_entities and has_id:
                raise ValueError(
                    f"entity {name} is a generalization child and must not "
                    f"have an identifier attribute"
                )
            if name not in self.child_entities and not has_id:
                raise ValueError(
                    f"entity {name} has no identifier attribute; add "
                    f'"identifier": true to one attribute'
                )

        for rel in relationships:
            name = sanitize_name(rel["name"], upper=True)
            parts = rel.get("participations", [])
            if len(parts) < 2:
                raise ValueError(
                    f"relationship {name} needs at least 2 participations"
                )
            if len(parts) > 3:
                raise ValueError(
                    f"relationship {name} can have at most 3 participations"
                )
            if len(parts) == 3:
                for p in parts:
                    if not str(p.get("cardinality", "0_N")).endswith("_N"):
                        raise ValueError(
                            f"ternary relationship {name} requires all "
                            f"cardinalities to have maximum N"
                        )
            ents = [sanitize_name(p["entity"], upper=True) for p in parts]
            recursive = len(parts) == 2 and ents[0] == ents[1]
            for p, ent in zip(parts, ents):
                if ent not in names:
                    raise ValueError(
                        f"relationship {name} references unknown entity {ent}"
                    )
                if p.get("cardinality", "0_N") not in CARDINALITIES:
                    raise ValueError(
                        f"invalid cardinality {p.get('cardinality')!r} in {name} "
                        f"(use one of {sorted(CARDINALITIES)})"
                    )
                if p.get("externalIdentifier"):
                    if recursive:
                        raise ValueError(
                            f"external identification is not allowed on "
                            f"recursive relationship {name}"
                        )
                    if rel.get("attributes"):
                        raise ValueError(
                            f"relationship {name} uses external identification "
                            f"and therefore cannot have attributes"
                        )
            if recursive:
                for p in parts:
                    if not p.get("role"):
                        raise ValueError(
                            f"recursive relationship {name} requires a role on "
                            f"every participation"
                        )

    # -- layout ----------------------------------------------------------
    def compute_layout(self):
        entities = self.spec.get("entities", [])
        relationships = self.spec.get("relationships", [])

        # entity positions
        missing = [e for e in entities if "x" not in e or "y" not in e]
        if missing:
            cols = max(1, math.ceil(math.sqrt(len(entities))))
            rows = math.ceil(len(entities) / cols)
            for index, ent in enumerate(entities):
                name = sanitize_name(ent["name"], upper=True)
                if "x" in ent and "y" in ent:
                    self.entity_pos[name] = (float(ent["x"]), float(ent["y"]))
                    continue
                col = index % cols
                row = index // cols
                x = (col - (cols - 1) / 2) * ENTITY_SPACING_X
                y = (row - (rows - 1) / 2) * ENTITY_SPACING_Y
                self.entity_pos[name] = (x, y)
        else:
            for ent in entities:
                name = sanitize_name(ent["name"], upper=True)
                self.entity_pos[name] = (float(ent["x"]), float(ent["y"]))

        if self.entity_pos:
            cx = sum(p[0] for p in self.entity_pos.values()) / len(self.entity_pos)
            cy = sum(p[1] for p in self.entity_pos.values()) / len(self.entity_pos)
        else:
            cx = cy = 0.0
        self.centre = (cx, cy)

        # relationship positions
        for rel in relationships:
            name = sanitize_name(rel["name"], upper=True)
            if "x" in rel and "y" in rel:
                self.rel_pos[name] = (float(rel["x"]), float(rel["y"]))
                continue
            points = []
            for p in rel.get("participations", []):
                ent = sanitize_name(p["entity"], upper=True)
                if ent in self.entity_pos:
                    points.append(self.entity_pos[ent])
            if points:
                self.rel_pos[name] = (
                    sum(p[0] for p in points) / len(points),
                    sum(p[1] for p in points) / len(points),
                )
            else:
                self.rel_pos[name] = (cx, cy)

    def attribute_positions(self, parent_xy, parent_kind, count, parent_abs=None):
        """Return a list of (x, y) offsets relative to the parent centre."""
        if count == 0:
            return []
        px, py = parent_xy
        cx, cy = self.centre
        dx, dy = px - cx, py - cy
        if abs(dx) < 1e-6 and abs(dy) < 1e-6:
            base = -math.pi / 2
        else:
            base = math.atan2(dy, dx)
        radius = ATTR_RADIUS if parent_kind in ("entity", "relationship") else SUBATTR_RADIUS
        if parent_kind == "entity":
            radius = ATTR_RADIUS
        elif parent_kind == "relationship":
            radius = ATTR_RADIUS + 10
        else:
            radius = SUBATTR_RADIUS

        if count == 1:
            angles = [base]
        else:
            span = math.radians(min(200, 52 * count))
            start = base - span / 2
            angles = [start + span * i / (count - 1) for i in range(count)]
        return [(radius * math.cos(a), radius * math.sin(a)) for a in angles]

    # -- item construction ----------------------------------------------
    def add_entities_and_relationships(self):
        for ent in self.spec.get("entities", []):
            name = sanitize_name(ent["name"], upper=True)
            eid = self.new_id()
            self.entity_ids[name] = eid
            x, y = self.entity_pos[name]
            self.items.append({
                "__type": "Entity",
                "_id": eid,
                "_name": name,
                "_x": round(x),
                "_y": round(y),
                "_mag": bool(ent.get("mag", False)),
            })

        for rel in self.spec.get("relationships", []):
            name = sanitize_name(rel["name"], upper=True)
            rid = self.new_id()
            self.relationship_ids[name] = rid
            x, y = self.rel_pos[name]
            self.items.append({
                "__type": "Relationship",
                "_id": rid,
                "_name": name,
                "_x": round(x),
                "_y": round(y),
            })

    def add_attributes_recursive(self, owner_name, owner_id, owner_xy, attrs,
                                 parent_abs_xy, parent_kind, store):
        """Create attributes (and their subattributes) for one owner."""
        positions = self.attribute_positions(owner_xy, parent_kind, len(attrs))
        for attr, (ox, oy) in zip(attrs, positions):
            name = sanitize_name(attr["name"], upper=False)
            aid = self.new_id()
            store.setdefault(owner_id, {})[name] = aid
            identifier = bool(attr.get("identifier", False))
            external = bool(attr.get("externalIdentifier", False))
            cardinality = attr.get("cardinality", "1_1")
            if cardinality not in CARDINALITIES:
                raise ValueError(
                    f"invalid attribute cardinality {cardinality!r} on {name}"
                )
            if identifier or external:
                cardinality = "1_1"
            abs_xy = (parent_abs_xy[0] + ox, parent_abs_xy[1] + oy)
            self.items.append({
                "__type": "Attribute",
                "_id": aid,
                "_name": name,
                "_identifier": identifier,
                "_externalIdentifier": external,
                "_cardinality": cardinality,
                "_parentId": owner_id,
                "_x": round(ox),
                "_y": round(oy),
            })
            subs = attr.get("attributes", [])
            if subs:
                self.add_attributes_recursive(
                    owner_name, aid, abs_xy, subs, abs_xy, "attribute", store
                )

    def add_attributes(self):
        for ent in self.spec.get("entities", []):
            name = sanitize_name(ent["name"], upper=True)
            attrs = ent.get("attributes", [])
            if attrs:
                self.add_attributes_recursive(
                    name, self.entity_ids[name], self.entity_pos[name], attrs,
                    self.entity_pos[name], "entity", self.entity_attrs
                )
        for rel in self.spec.get("relationships", []):
            name = sanitize_name(rel["name"], upper=True)
            attrs = rel.get("attributes", [])
            if attrs:
                self.add_attributes_recursive(
                    name, self.relationship_ids[name], self.rel_pos[name], attrs,
                    self.rel_pos[name], "relationship", self.entity_attrs
                )

    def add_participations(self):
        for rel in self.spec.get("relationships", []):
            name = sanitize_name(rel["name"], upper=True)
            rid = self.relationship_ids[name]
            for p in rel.get("participations", []):
                ent = sanitize_name(p["entity"], upper=True)
                cardinality = p.get("cardinality", "0_N")
                external = bool(p.get("externalIdentifier", False))
                if external:
                    cardinality = "1_1"
                role = sanitize_role(p.get("role", ""))
                self.items.append({
                    "__type": "Participation",
                    "_id": self.new_id(),
                    "_entityId": self.entity_ids[ent],
                    "_tableId": None,
                    "_relationshipId": rid,
                    "_cardinality": cardinality,
                    "_externalIdentifier": external,
                    "_role": role,
                })

    def add_generalizations(self):
        for gen in self.spec.get("generalizations", []):
            parent = sanitize_name(gen["parent"], upper=True)
            if parent not in self.entity_ids:
                raise ValueError(f"generalization parent {parent} does not exist")
            gid = self.new_id()
            self.generalization_ids[parent] = gid
            self.items.append({
                "__type": "Generalization",
                "_id": gid,
                "_type": gen.get("type", "p_e"),
                "_entityId": self.entity_ids[parent],
            })
            for child in gen.get("children", []):
                cname = sanitize_name(child, upper=True)
                if cname not in self.entity_ids:
                    raise ValueError(
                        f"generalization child {cname} does not exist"
                    )
                self.items.append({
                    "__type": "GeneralizationChild",
                    "_id": self.new_id(),
                    "_entityId": self.entity_ids[cname],
                    "_generalizationId": gid,
                })

    # -- ER code ---------------------------------------------------------
    def er_code(self) -> str:
        by_type: dict[str, list[dict]] = {}
        for item in self.items:
            by_type.setdefault(item["__type"], []).append(item)
        id_to_item = {item["_id"]: item for item in self.items}

        def attr_code(attr, indent):
            text = attr["_name"]
            tags = []
            if attr["_identifier"]:
                tags.append("id")
            if attr["_externalIdentifier"]:
                tags.append("external")
            if attr["_cardinality"].startswith("0_"):
                tags.append("optional")
            if attr["_cardinality"].endswith("_N"):
                tags.append("multi")
            if tags:
                text += " (" + ", ".join(tags) + ")"
            subs = [i for i in by_type.get("Attribute", [])
                    if i["_parentId"] == attr["_id"]]
            if subs:
                inner = ",\n".join(
                    indent + "    " + attr_code(s, indent + "    ")
                    for s in subs
                )
                text += " {\n" + inner + "\n" + indent + "}"
            return text

        def owner_attrs(owner_id):
            return [i for i in by_type.get("Attribute", [])
                    if i["_parentId"] == owner_id]

        def participation_code(p):
            ent = id_to_item[p["_entityId"]]
            text = ent["_name"]
            if p["_role"]:
                text += ' "' + p["_role"] + '"'
            card = p["_cardinality"].replace("_", "..")
            card = (card.replace("0", "zero").replace("1", "one")
                        .replace("N", "many"))
            text += ": " + card
            if p["_externalIdentifier"]:
                text += " external"
            return text

        chunks = []
        entities = by_type.get("Entity", [])
        if entities:
            lines = ["/* Entities */"]
            for ent in entities:
                text = "entity " + ent["_name"]
                attrs = owner_attrs(ent["_id"])
                if attrs:
                    text += " {\n    " + ",\n    ".join(
                        attr_code(a, "    ") for a in attrs
                    ) + "\n}"
                lines.append(text)
            chunks.append("\n".join(lines))

        relationships = by_type.get("Relationship", [])
        if relationships:
            lines = ["/* Relationships */"]
            for rel in relationships:
                text = "relationship " + rel["_name"]
                parts = [p for p in by_type.get("Participation", [])
                         if p["_relationshipId"] == rel["_id"]]
                if parts:
                    text += " (\n    " + ",\n    ".join(
                        participation_code(p) for p in parts
                    ) + "\n)"
                attrs = owner_attrs(rel["_id"])
                if attrs:
                    text += " {\n    " + ",\n    ".join(
                        attr_code(a, "    ") for a in attrs
                    ) + "\n}"
                lines.append(text)
            chunks.append("\n".join(lines))

        generalizations = by_type.get("Generalization", [])
        if generalizations:
            lines = ["/* Generalizations */"]
            for gen in generalizations:
                parent = id_to_item[gen["_entityId"]]
                children = [
                    id_to_item[c["_entityId"]]
                    for c in by_type.get("GeneralizationChild", [])
                    if c["_generalizationId"] == gen["_id"]
                ]
                text = parent["_name"] + " <= {\n    " + ",\n    ".join(
                    c["_name"] for c in children
                ) + "\n} ("
                text += (gen["_type"].upper()
                         .replace("P", "partial").replace("T", "total")
                         .replace("E", "exclusive").replace("O", "overlapping")
                         .replace("_", ", "))
                text += ")"
                lines.append(text)
            chunks.append("\n".join(lines))

        return "\n\n".join(chunks).strip()

    # -- assembly --------------------------------------------------------
    def build(self) -> dict:
        self.validate()
        self.compute_layout()
        self.add_entities_and_relationships()
        self.add_attributes()
        self.add_participations()
        self.add_generalizations()

        model = {
            "uid": self.next_id,
            "erCode": self.er_code(),
            "sqlCode": "",
            "itemsArray": self.items,
            "itemsMap": {str(item["_id"]): item for item in self.items},
            "sqlLinearCode": "",
        }

        empty_model = lambda: {
            "uid": 1,
            "erCode": "",
            "sqlCode": "",
            "itemsArray": [],
            "itemsMap": {},
            "sqlLinearCode": "",
        }

        return {
            "_main": {
                "step": "erDesign",
                "restructuringHappened": False,
                "draftSaved": True,
                "showMenu": False,
                "showModal": False,
                "containerWidth": 500,
                "containerHeight": 580,
            },
            "erDesign": {
                "model": model,
                "edited": True,
                "sceneResetToken": None,
                "selectedItemId": None,
                "selectedTool": None,
                "oldRenamingValue": "",
                "renamingValue": "",
                "showRenamingInput": False,
                "showRenamingRoleInput": False,
                "showCardinalityMenu": False,
                "showGeneralizationTypeMenu": False,
                "showExportMenu": False,
                "showNotes": False,
            },
            "erRestructuring": {
                "model": empty_model(),
                "edited": False,
                "sceneResetToken": None,
                "selectedItemId": None,
                "oldRenamingValue": "",
                "renamingValue": "",
                "showRenamingInput": False,
                "showRenamingRoleInput": False,
                "showMultivalueAttributeMenu": False,
                "showCompositeAttributeMenu": False,
                "showGeneralizationMenu": False,
                "showExportMenu": False,
            },
            "erTranslation": {
                "model": empty_model(),
                "edited": False,
                "sceneResetToken": None,
                "selectedItemId": None,
                "oldRenamingValue": "",
                "renamingValue": "",
                "showRenamingInput": False,
                "showOneToManyTypeBRelationshipMenu": False,
                "showOneToOneTypeBRelationshipMenu": False,
                "showOneToOneTypeCRelationshipMenu": False,
                "showExportMenu": False,
            },
            "schemaDesign": {
                "model": empty_model(),
                "edited": False,
                "sceneResetToken": None,
                "selectedItemId": None,
                "oldRenamingValue": "",
                "renamingValue": "",
                "showRenamingInput": False,
                "showDataTypeOptions": False,
                "showReorderingMenu": False,
                "showExportMenu": False,
            },
            "editorData": None,
            "showNotesDataMenu": False,
        }


FORMAT_HELP = __doc__


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Generate a designER (.er) file from a JSON spec."
    )
    parser.add_argument("spec", nargs="?", help="input spec JSON file")
    parser.add_argument("-o", "--output", help="output .er path")
    parser.add_argument("--format", action="store_true", help="print the spec schema")
    args = parser.parse_args(argv)

    if args.format or not args.spec:
        print(FORMAT_HELP)
        return 0

    with open(args.spec, "r", encoding="utf-8") as handle:
        spec = json.load(handle)

    document = Builder(spec).build()

    output = args.output
    if not output:
        stem = os.path.splitext(os.path.basename(args.spec))[0]
        output = os.path.join(os.path.dirname(os.path.abspath(args.spec)), stem + ".er")

    with open(output, "w", encoding="utf-8") as handle:
        json.dump(document, handle, ensure_ascii=False, separators=(",", ":"))

    print(f"wrote {output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
