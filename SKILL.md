---
name: designer-er
description: Generate designER .er project files that open in https://designer.polito.it. Use when the user gives an ER exercise (entities, relationships, attributes, cardinalities, generalizations, external identifiers) and wants an .er file, a designER diagram, or asks how to make a file readable by the Politecnico di Torino designER site. Also use for reverse-engineering or validating .er files.
---

# designER `.er` generator

Turn an ER exercise into a `.er` file that the offline copy of
**designER 1.0.258** (`index.html` in this workspace) opens with
**Open project** / `Ctrl+O`.

The `.er` format is plain JSON (no compression, no encoding). A single line of
JSON is normal. It is the exact document produced by the app's `Save` button.

## When to use

- "Make a .er file for this exercise"
- "Generate the designER project for these entities"
- "I have an .er file, explain / check it"

## Preferred workflow (when you can run Python)

1. Extract from the exercise: entity names, attributes, identifier(s),
   relationship names, participating entities + cardinalities, relationship
   attributes, roles, external identification, generalization type and children.
2. Write a small **spec JSON** (schema below). Do **not** write the `.er` JSON
   by hand if you can call the script — the script handles ids, ordering,
   coordinate layout and validation.
3. Run:

   ```bash
   python scripts/generate_er.py spec.json -o project.er
   python scripts/validate_er.py project.er
   ```

4. Return the `.er` file to the user and tell them to open it with
   **Open project** in designER.

Paths are relative to this skill folder. Use absolute paths when the caller's
working directory is different.

## Spec JSON schema

```json
{
  "entities": [
    {
      "name": "STUDENT",
      "attributes": [
        {"name": "id", "identifier": true},
        {"name": "name"},
        {"name": "address", "attributes": [
          {"name": "street"}, {"name": "city"}
        ]},
        {"name": "phone", "cardinality": "0_N"}
      ]
    }
  ],
  "relationships": [
    {
      "name": "ENROLLS",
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
```

- Cardinalities: `"0_1"`, `"1_1"`, `"0_N"`, `"1_N"`. In exercises, `(0,N)` →
  `"0_N"`, `(1,1)` → `"1_1"`, `(0,1)` → `"0_1"`, `(1,N)` → `"1_N"`.
- Generalization types: `"p_e"` partial/exclusive, `"p_o"` partial/overlapping,
  `"t_e"` total/exclusive, `"t_o"` total/overlapping.
- Optional `x`, `y` on entities and relationships force positions. Otherwise
  entities are laid out on a grid and each relationship is placed at the
  centroid of its participating entities.
- Optional `role` on a participation; required for recursive relationships.
- Optional `externalIdentifier: true` on a participation (or an attribute of
  an externally identified entity).

See `references/er-file-format.md` for the complete file format.

## If you cannot run Python

Write the final `.er` JSON yourself using the template and field tables in
`references/er-file-format.md`. Rules that must not be broken:

- Five top-level objects are required: `_main`, `erDesign`, `erRestructuring`,
  `erTranslation`, `schemaDesign`, plus `editorData: null` and
  `showNotesDataMenu: false`.
- Everything lives under `erDesign.model.itemsArray`; each entry needs
  `"__type"` and underscore-prefixed fields.
- Ids are unique positive integers. `model.uid` must be larger than every id.
- **Order matters**: Entities/Relationships first, then Attributes (parents
  before subattributes), then Participations, then Generalizations and
  GeneralizationChildren. The renderer resolves parents by id in array order.
- Entity/relationship names are uppercase; attribute names keep their case;
  names allow only letters, digits and `_`.
- The file is a single JSON object serialized compactly. No Markdown fences.

`examples/university.er` is a complete, browser-verified sample.

## Domain constraints (the app shows errors otherwise)

- Every entity needs one identifier attribute — except a generalization child,
  which must have **no** identifier.
- A relationship needs 2 or 3 participations. A ternary relationship requires
  maximum cardinality `N` on all three.
- A recursive relationship needs a role on both participations and cannot use
  external identification.
- A relationship used for external identification cannot have attributes.
- Entities and relationships must have unique names.
- Generalization parent and children must be existing entities; a child cannot
  also be a parent.

## Verified example

`examples/university.json` → `examples/university.er` was loaded into designER
in a headless browser: no console errors, and all 5 entities, 4 relationships,
their attributes/cardinalities and the `(t,e)` generalization rendered.

## Troubleshooting

- *Blank diagram after opening* — JSON is invalid, or a top-level key is
  missing. Check with `python scripts/validate_er.py file.er`.
- *Attributes floating at random* — their `_x`/`_y` are offsets relative to
  the parent centre, not absolute canvas coordinates.
- *"No identifier" error on an entity* — add `{"name":"id","identifier":true}`.
- *"subset generalization" error* — a generalization with only one child must
  be `p_e`.
