# designER `.er` file format (v1.0.258)

Reverse engineered from `Files/js/app.js`. The file is the JSON returned by
`serializeState()` and written by the Save button. Loading calls
`JSON.parse` then `_deserializeState`, which rehydrates four stores from their
`model` objects.

## Top-level shape

```json
{
  "_main": {
    "step": "erDesign",
    "restructuringHappened": false,
    "draftSaved": true,
    "showMenu": false,
    "showModal": false,
    "containerWidth": 500,
    "containerHeight": 580
  },
  "erDesign": { "model": { ... }, "edited": true, ...ui flags },
  "erRestructuring": { "model": { ... }, "edited": false, ...ui flags },
  "erTranslation":   { "model": { ... }, "edited": false, ...ui flags },
  "schemaDesign":    { "model": { ... }, "edited": false, ...ui flags },
  "editorData": null,
  "showNotesDataMenu": false
}
```

`_main.step` should be `"erDesign"` to show the ER diagram immediately.
The other three stores must be present (their `__replace` methods dereference
them) but can have empty models.

## Model object

```json
{
  "uid": 33,
  "erCode": "...",
  "sqlCode": "",
  "itemsArray": [ ...items... ],
  "itemsMap": { "1": {"...": "..."} },
  "sqlLinearCode": ""
}
```

- `uid`: next free id; must be greater than every `_id` in `itemsArray`.
- `itemsArray`: ordered list of diagram items (see below).
- `itemsMap`: optional duplicate of `itemsArray` keyed by id; the loader
  ignores it, but the app writes it.
- `erCode`: ER source text shown in the ER-code export. On load it is not
  recomputed, so supply it if you want the export to be correct.
- `sqlCode`, `sqlLinearCode`: only meaningful for `schemaDesign`.

## Item types

All items carry `"__type"` and `_id`. `_model` is a function in memory and is
never serialized. Only the fields below are read by `fromObject`.

### Entity (`erDesign`)

| Field | Type | Meaning |
|---|---|---|
| `_id` | int | unique id |
| `_name` | string | uppercase, `[A-Za-z0-9_]` |
| `_x`, `_y` | int | centre of the entity box (canvas coords, rounded) |
| `_mag` | bool | generated from a multivalued attribute |

Entity boxes render 180 px wide (min) × 100 px tall.

### Relationship

| Field | Type | Meaning |
|---|---|---|
| `_id` | int | unique id |
| `_name` | string | uppercase |
| `_x`, `_y` | int | centre of the diamond |

Diamond is 188 × 100 px.

### Attribute

| Field | Type | Meaning |
|---|---|---|
| `_id` | int | unique id |
| `_name` | string | case preserved |
| `_identifier` | bool | internal identifier (underlined / filled circle) |
| `_externalIdentifier` | bool | part of an external identifier |
| `_cardinality` | string | `"0_1"`, `"1_1"`, `"0_N"`, `"1_N"` |
| `_parentId` | int | id of Entity, Relationship or parent Attribute |
| `_x`, `_y` | int | **offset from parent centre**, not absolute coords |

Composite attributes are just attributes whose `_parentId` is another
attribute. A child inherits its cardinality from its parent at render time.
Identifier and external-identifier attributes implicitly use `1_1`.

### Participation

| Field | Type | Meaning |
|---|---|---|
| `_id` | int | unique id |
| `_entityId` | int | participating Entity |
| `_tableId` | null | used only in relational steps; `null` in `erDesign` |
| `_relationshipId` | int | participating Relationship |
| `_cardinality` | string | `"0_1"`, `"1_1"`, `"0_N"`, `"1_N"` |
| `_externalIdentifier` | bool | external identification |
| `_role` | string | role name (required for recursive relationships) |

### Generalization

| Field | Type | Meaning |
|---|---|---|
| `_id` | int | unique id |
| `_type` | string | `"p_e"`, `"p_o"`, `"t_e"`, `"t_o"` |
| `_entityId` | int | parent Entity |

### GeneralizationChild

| Field | Type | Meaning |
|---|---|---|
| `_id` | int | unique id |
| `_entityId` | int | child Entity |
| `_generalizationId` | int | parent Generalization |

### Relational items (`schemaDesign`)

`Table`: `_id`, `_name`, `_x`, `_y`, `_mag`.
`Column`: `_id`, `_name`, `_type`, `_identifier`, `_unique`, `_nullable`,
`_tableId`, `_tableIndex`.
`ForeignKey`: `_id`, `_referencingColumnId`, `_referencedColumnId`.

Data types come from: `integer`, `text`, `varchar(100)`, `real`, `numeric`,
`date`, `datetime`, `blob`, `json`, `boolean`.

## Store UI state (copy these verbatim)

`erDesign`:
```json
{"edited": true, "sceneResetToken": null, "selectedItemId": null,
 "selectedTool": null, "oldRenamingValue": "", "renamingValue": "",
 "showRenamingInput": false, "showRenamingRoleInput": false,
 "showCardinalityMenu": false, "showGeneralizationTypeMenu": false,
 "showExportMenu": false, "showNotes": false}
```

`erRestructuring`:
```json
{"edited": false, "sceneResetToken": null, "selectedItemId": null,
 "oldRenamingValue": "", "renamingValue": "", "showRenamingInput": false,
 "showRenamingRoleInput": false, "showMultivalueAttributeMenu": false,
 "showCompositeAttributeMenu": false, "showGeneralizationMenu": false,
 "showExportMenu": false}
```

`erTranslation`:
```json
{"edited": false, "sceneResetToken": null, "selectedItemId": null,
 "oldRenamingValue": "", "renamingValue": "", "showRenamingInput": false,
 "showOneToManyTypeBRelationshipMenu": false,
 "showOneToOneTypeBRelationshipMenu": false,
 "showOneToOneTypeCRelationshipMenu": false, "showExportMenu": false}
```

`schemaDesign`:
```json
{"edited": false, "sceneResetToken": null, "selectedItemId": null,
 "oldRenamingValue": "", "renamingValue": "", "showRenamingInput": false,
 "showDataTypeOptions": false, "showReorderingMenu": false,
 "showExportMenu": false}
```

## Ordering rule (important)

The renderer walks `itemsArray` in order and resolves referenced items by id
from items already rendered. Therefore use this order:

1. `Entity` and `Relationship`
2. `Attribute` (top-level before sub-attributes)
3. `Participation`
4. `Generalization`
5. `GeneralizationChild`

## Validation rules enforced by the app

| Rule | Error shown |
|---|---|
| Entity/relationship names unique | name conflict |
| Entity has an internal or external identifier | "The entity has no internal or external identifier." |
| Child entity has no identifier | "A child entity must not have any internal or external identifier." |
| Relationship has ≥ 2 participations | "The relationship must have at least two participations..." |
| Relationship has ≤ 3 participations | "A relationship can have a maximum of three participating entities." |
| Ternary ⇒ all max cardinalities N | "A ternary relationship requires all participation cardinalities to have maximum value N." |
| Recursive ⇒ roles on every participation | "A recursive relationship requires participation roles to be specified." |
| External identification ⇒ no relationship attributes, not recursive | — |
| Generalization with one child ⇒ `p_e` | "The 'subset' generalization must have the properties (p,e)." |
| Identifier attributes ⇒ `1_1` | — |

## Name sanitizing performed by the app on user input

Entity/Relationship: spaces → `_`, drop non-alphanumeric/underscore, drop
leading digits, uppercase. Attribute/role: same but case preserved.
The loader does not sanitize, so generate already-sanitized names.
