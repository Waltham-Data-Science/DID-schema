# The v2 writer: a language-neutral spec

**State: a spec written to build a team decision. Nothing in this document is a
decision.** It builds Jess Haley's decision of 2026-12-18 [v2 writer design]
(`did_v2_go_forward_class_audit.md`), with [documents are versioned] and
[alternatives are ranked relations] (same document, same date) and the tenets
(`did_v2_tenets.md`, T1-T22), and the team's later answers to its questions and
to the writer builds (section "The writer answers" below). Where this spec says
more than those lines, the extra is marked one of two ways:

- **Builder's choice:** a mechanical detail the decision leaves open (a name, a
  shape, an order). The team catches these in review (CLAUDE.md rule 4,
  [questions are about meaning]).
- **Open question for the team:** a point about meaning. Each is listed in
  section 14 with a recommendation and is Proposed (not decided).

User-facing pieces (template layout, the preview and error report, the
term-registry viewer, the term suggestion flow) are Jess Haley's to design. This
spec says only what data each one produces; their look is **mockups to Jess**.

Issue: Waltham-Data-Science/did-schema#604. The implementations that follow it:
VH-Lab/NDI-matlab#1451 (MATLAB) and NDI-python. The term viewer and suggestions:
Waltham-Data-Science/did-schema#605. The v1 makers it replaces:
VH-Lab/NDI-matlab#1264 and the release plan, VH-Lab/NDI-matlab#788.

### Where the inputs stand (2026-12-19)

| input | where it is |
|---|---|
| [v2 writer design] | `did_v2_go_forward_class_audit.md` on `main` |
| [alternatives are ranked relations] | `did_v2_go_forward_class_audit.md` on `main` |
| [documents are versioned] | `did_v2_go_forward_class_audit.md` on `main` (did-schema PR #603, merged 2026-12-20), with the root-class fields `version`, `version_reason`, `version_by` and `retracted` in `schemas/did_v2/document.json` |
| database versioning API | DID-matlab `V2` after VH-Lab/DID-matlab#700 (merged 2026-12-19), and `commitBatch` (section 7.3) on DID-matlab `V2` since; at the commit did-schema's sibling lock names it is not yet: `did2.database.sqlitedb` methods `currentVersion`, `update`, `retract`, `history`, `getAt`, `createRelease`, `releases`, `releaseMembers`, `getAsOf`, `searchAsOf`, `changesSince`, `erase`, `erasures`; `search` leaves retracted documents out unless `IncludeRetracted` is true |
| document builder | DID-matlab `did2.build.document`, `did2.build.statement`, `did2.build.directedRelation`, `did2.build.term`, `did2.build.unregisteredTerms` |
| deterministic ids | DID-matlab `did2.convert.mintId` (SHA-256 of source, role and ordinal, in `did.ido`'s format) |
| NDI object layer | NDI-matlab `V2`: `ndi.entity(container, doc)`; `ndi.statement` and `ndi.relation` are to be built (VH-Lab/NDI-matlab#1451) |

### The writer answers

Decision lines in `did_v2_go_forward_class_audit.md` (all Jess Haley) that
track VH-Lab/NDI-matlab#1451 or Waltham-Data-Science/did-schema#604 and change
what this spec says. Each is cited by its tag where it applies.

| subject | decisions | section |
|---|---|---|
| natural keys | [every entity row has a local identifier], [dataset-level entities are keyed by dataset], [a product is dataset-level], [a statement key includes its conditions and value links], [a calculation key includes its inputs and parameters], [calculation inputs are ordered], [a value carries its statistics], [order is part of a relation key only where the child may repeat], settled by [order is never part of a relation key] | 4 |
| provenance | [every write records its provenance], [files belong to the data they hold], [mapping tables travel with the dataset] | 7.4 |
| files and arrays | [a row attaches a file with an @file column], [an @file column writes an opaque body], [a file row can leave the file in place] | 9.6 |
| pyramids | [the makers suggest pyramid levels for big data], [the default pyramid reductions]; with [pyramids are a data-body option] (tracked in VH-Lab/NDI-matlab#1007) | 9.7 |
| staged terms and bindings | [a listed staged term passes], [any field can take a suggested term], [staging an exact match is refused], [an unused staged term is not submitted], [a staged variable stages its binding], [bindings can be staged], [adding a value to a fixed list is a widening], [every staged variable stages its binding], [a refusal hints at its kind], [the writer checks every row against its binding], [term suggestions go through NDI Cloud], [an unsupported ontology files a lookup issue], [every term is checked] | 10 |
| a session with no dataset | [a session may stand alone] (tracked in VH-Lab/NDI-matlab#1505) | 4, 7.2 |
| placement (Q1, Q5) | [time places statements, participation places entities] (tracked in VH-Lab/NDI-matlab#1470) | 5.3 |
| retractions | [a retraction lists its dependents], [retracting a statement retracts the bodies it owns], [retracting an entity retracts the relations that place it] | 11 |

---

## 1. What the writer is

One batch writer writes every v2 document a person or an import creates outside
migration. It is hidden; people reach it through methods on three classes, plus
one batch entry point:

| class | methods |
|---|---|
| `ndi.entity` | `create`, `retract`, `template`, `preview`, `relate` |
| `ndi.statement` | `create`, `retract`, `template`, `preview` |
| `ndi.relation` (new) | `create`, `retract`, `template`, `preview` |
| `ndi.v2.batch` | writes rows of several kinds (entities, statements, relations) in one transaction |

`relate` is a convenience on `ndi.entity`: it writes a relation from an entity
through `ndi.relation.create`. Each class has only the methods that make sense
for it (from the decision).

Out of scope: migration (`did2.convert`), which writes its own documents; the
look of every user-facing piece (mockups to Jess); NDI Cloud's versions and
releases, which come after generic migration ([documents are versioned] (viii));
who may make a release (deferred by the decision).

**Builder's choice: language spelling.** The method and option names are the
same words in both languages. MATLAB uses them as written here (`create`,
`suggestTerms`, `IncludeRetracted`); Python uses the snake_case form of the same
word (`create`, `suggest_terms`, `include_retracted`). Tables are MATLAB
`table`s and pandas `DataFrame`s; structs are MATLAB structs and Python dicts.

## 2. The calls

Every write call has the same shape. In neutral pseudocode:

    report = <class>.create(where, rows, Mode="update", Reason="", By="", StagedTerms=none,
                            StagedBindings=none, InputFile="", Inputs=none)
    report = <class>.preview(where, rows, <the same options>)
    report = <class>.retract(where, rows, Reason=<required>, By="", KeepDependents=false)
    T      = <class>.template(<kind>, <options>)
    report = ndi.entity.relate(where, child, relation, parent, <relation columns>)
    report = ndi.v2.batch(where, {entities: rows, statements: rows, relations: rows}, <options>)

- **`where` is only where to write.** It is a dataset or a session object; the
  writer writes into the v2 database it opens. Membership comes from relations
  and time, never from this argument (T21; the decision). A row is never placed
  in the session `where` names because `where` named it.
- **`rows`** is a table (default) or a struct array (section 9.4). Each row is
  one document.
- **`Mode`**: `update` (default), `create`, `retract` (section 6).
- **`Reason`** and **`By`**: the reason and the author of every new version and
  retraction in the call (section 6.3).
- **`StagedTerms`**: terms not yet in the registry, each with a label and a
  definition (section 10).
- **`StagedBindings`**: bindings staged with a staged variable, or widening a
  registered binding (section 10.2). **Builder's choice:** the option's name.
- **`InputFile`**: the file the rows were read from; its name and SHA-256 go
  into the commit log (section 7.4). **Builder's choice:** the option's name.
- **`Inputs`**: every file the rows were made from (the rows' file, a mapping
  table, a reshaping configuration, a probe map, ...), each listed in the
  commit log with its name, SHA-256 and original path, and each one marked
  `copy` kept by the database (section 7.4). `InputFile`, when given too, is
  the first of them. **Builder's choice:** the option's name and the `copy`
  flag.
- **`KeepDependents`**: a retraction leaves the documents that point at the
  retracted one in place ([a retraction lists its dependents]; section 11).
- **`preview`** is `create` with nothing written: it returns the report a commit
  would produce (section 7).
- **`retract`** is `create` with `Mode="retract"`; it needs a reason.

**Builder's choice: `relate`'s arguments.** `child` and `parent` are entity
objects, document ids or `local_identifier`s; `relation` is a term or the exact
name of a bound relation; the remaining relation columns (`order`, the time,
`notes`, ...) are name-value options (`order` is content, not key: section 4). It builds one relation row per
(child, parent) pair and calls `ndi.relation.create` with them. An entity
object's instance form `e.relate(relation, parent, ...)` writes into `e`'s own
database (the object already knows where it lives).

**Builder's choice: `template`'s arguments.** `ndi.entity.template(type)` takes
the entity type (a term or its exact name in the `did_entity_type` set);
`ndi.statement.template(direction, valueKind)` takes the direction
(`assertion`, `observation`, `manipulation`, `calculation`, or a named
calculator) and the value kind (`mass`, `term`, `dose`, ...);
`ndi.relation.template(relation)` takes the relation term, or nothing for a
template with a `relation` column. An optional `Variable` on the statement
template fixes the variable and narrows its value to the binding's closed list
when the binding has one.

## 3. Words used here

- **row**: one line of input; its **row number** is 1-based over the data rows
  (the header is not counted). A list sheet's rows are numbered the same way.
- **key**: the natural key of a row (section 4).
- **plan**: what a call would do, row by row; `preview` returns it and `create`
  commits it.
- **current version**: the stored version of an id, as
  `did2.database.sqlitedb.currentVersion` reads it.

## 4. Natural keys

From the decision: "natural keys are dataset + `local_identifier` for organisms,
sessions and epochs, owning session + `local_identifier` for other entities,
entity + variable + method + time for statements, and child + relation + parent
(+ order or time) for relations, so a re-run never duplicates". Later answers
change three of the four:

- [every entity row has a local identifier]: the writer requires
  `local_identifier` on every entity row it writes, whatever the type's binding
  requires; `name` stays the display name.
- [dataset-level entities are keyed by dataset]: "a dataset-level entity's
  natural key is dataset + `local_identifier`, as an organism's is" (people,
  organizations, strains and the other session-less kinds); [a product is
  dataset-level]: a product (schema:Product) "is keyed by dataset like a
  strain, so one product shared across sessions is one document".
- [a statement key includes its conditions and value links]: "a statement's
  natural key is entity + variable + method + time plus its conditions and its
  value's identifying edges (such as `formulation_id` and `ingredient_id`)".
- [a value carries its statistics]: a quantity value's `aggregate` (what the
  value is: mean, median, maximum, ...; absent for a single measurement) is
  "part of the statement's key", so a mean and a median of one quantity are
  two statements.
- [a calculation key includes its inputs and parameters]: "a calculation's
  natural key includes its `input_id` set and its method's canonical
  parameters, so one technique run on two inputs, or with two parameter
  settings, gives two calculations"; [calculation inputs are ordered]: "a
  calculation's key uses its inputs in their given order, not sorted, so 'A
  minus B' and 'B minus A' are two calculations".
- [order is never part of a relation key] (which settles [order is part of a
  relation key only where the child may repeat]): "no relation lets the same
  child appear more than once under one parent, so a relation's `order` is
  never part of its natural key: changing it writes a new version of the same
  relation; a pipeline that repeats a step uses two method documents with the
  same parameters, one per position".

| kind | key | notes |
|---|---|---|
| organism, session, recording epoch | dataset + `local_identifier` | the dataset is the one `where` writes into. A session written with no dataset is its own scope |
| dataset-level entity | dataset + `local_identifier` | the entity types of the binding registry's `session_less_kinds` (dataset, person, organization, grant, study, ...), strains (Organism Strain, NCIT:C14419) and products (schema:Product). A study (NCIT:C63536) is dataset-level ([the four experimental units]: "it is dataset-level and links to its sessions and subjects by relations") and is on `session_less_kinds` ([a study is on the dataset-level list]) |
| any other entity | owning session + `local_identifier` | the owning session is named by the row's `session` column, which also places the entity there (section 5.3) |
| statement | class + entity + variable + method + time + conditions + the value's identifying edges + the value's `aggregate` | assertions have no time |
| calculation | the statement key + its inputs, in the order given + its method's parameters | |
| relation | class + child + relation + parent, + time when given | `order` is content, never key |

`local_identifier` is a required column of every entity template, the key
column; a row without one is refused.

**A session may stand alone.** [a session may stand alone]: "a session may
exist with no dataset (T21 reads "at most one dataset"; its entities are
scoped by the session, as the writer spec's key table says); sessions that
share subjects are written into a dataset from the first write, the normal
path for an ongoing lab, and the writer never creates a dataset itself; ...
the writer warns when a local identifier it writes already exists in another
dataset-less session". So, when the call writes into a session with no
dataset, the writer looks up each entity `local_identifier` it writes in the
database's other dataset-less sessions and, for each one found, adds an entry
to the report's `warnings` (section 7.2) naming the identifier and both
sessions. A warning does not refuse the row: the two stay two entities, which
`sameAs` (T18) joins if they turn out to be one; filing never changes an id.
(**Builder's choice**: the exact-match lookup, the `warnings` entry and that a
warning refuses nothing.)

### 4.1 How a key is compared

**Builder's choice:**

- A `local_identifier` is compared exactly (case-sensitive), after trimming
  leading and trailing white space. Nothing else is normalised.
- A term is compared by node; a term with no node (a staged term, section 10)
  by its label, exactly.
- **entity** in a statement key is the resolved entity id (section 5), so the
  same entity reached by id or by `local_identifier` is the same key.
- **method** is `method_id` when given, else `method.term`'s node, else empty.
  Method parameters are not part of a statement's key; they are part of a
  calculation's (below).
- **time** is `time_reference_id` when given, else the inline time: its frame
  id, `origin_relation`, `start` and `end` in canonical form (seconds, or the
  ISO 8601 text as written with its zone). An absent time is empty.
- **conditions** are the statement's `conditions` entries, each in canonical
  JSON (section 6.1), compared as a set: their order on the list sheet does not
  matter. No conditions is the empty set.
- **the value's identifying edges** are the edges the value kind's own class
  declares (a dose's `formulation_id` and `ingredient_id`) and the statement's
  `value_id` edge (a value held in another document is a value link too, under
  [a statement key includes its conditions and value links]), each compared by
  the resolved target id; absent is empty.
- **aggregate** is the value's `aggregate` term, compared by node ([a value
  carries its statistics]); absent is empty. A value kind with no `aggregate`
  field has an empty one. The value's `statistics` entries are content, not
  key. NDI-matlab `+ndi/+v2/+writer/plan.m` `keyOf` does not yet compare
  `aggregate`; VH-Lab/NDI-matlab#1500 builds it.
- **inputs** (a calculation only) are its `input_id` targets, each the resolved
  target id, as a list in the order given ([calculation inputs are ordered]):
  {A, B} and {B, A} are two keys. The same inputs in the same order, given
  twice in one call, are a duplicate (section 4.3).
- **parameters** (a calculation only) are the inline method's `parameters`
  entries, each in canonical JSON (section 6.1), compared as a set ([a
  calculation key includes its inputs and parameters]). No parameters is the
  empty set.
- **class** is the document's class chain, as a sorted set. Two statements of
  different classes (an observation and a manipulation of the same variable,
  entity, method and time) are never the same statement, so the class is part
  of every statement and relation key.
- A relation's time is `time_reference_id` (a directed relation declares no
  inline time).
- A relation's `order` is not compared for the key. A row whose key is found
  and whose `order` differs is a changed content (section 6): a new version of
  the same relation.

So two treatments of one animal at one moment by one method that differ in
their formulation, or in their conditions, are two statements; a row that
re-ranks an alternative or moves a member writes a new version.

### 4.2 Ids

**Builder's choice:** a row whose key is found takes the stored document's id.
A row whose key is not found gets an id minted from the key, the way
`did2.convert.mintId` mints: `did.ido`'s format, the second half the first 16
hex digits of SHA-256 of `writer|<kind>|<key in canonical JSON>`, the first half
the next 16 hex digits. Two writes of the same key from different machines then
give the same id ([documents are versioned] (vii): ids from stable source keys).
A row may give `id` itself (a column named `id`); the key is still checked, and
a given id that disagrees with the id the key finds is refused.

### 4.3 Duplicates inside one call

Two rows with the same key in one call are refused, both row numbers named. A
re-run never duplicates: the second run finds every key and writes nothing, or
new versions where content changed (section 6).

## 5. Edges

From the decision: "an edge is given as a document id (`*_id` columns) or a
`local_identifier` (bare columns, with a `*_session` column where the scope
needs it), never a name, and an ambiguous or unresolved value is refused with
its row number".

### 5.1 Columns

For every edge `<e>_id` the class declares (`depends_on`), the template has:

| column | holds |
|---|---|
| `<e>_id` | a document id |
| `<e>` | a `local_identifier` |
| `<e>_session` | the owning session's `local_identifier`, the scope of `<e>` when the target is keyed by its owning session (not an organism, session, epoch or dataset-level entity: section 4) |

Examples: a statement's `entity_id` edge gives `entity_id`, `entity`,
`entity_session`; a relation's `child_id` and `parent_id` give `child_id`,
`child`, `child_session`, `parent_id`, `parent`, `parent_session`; an
interaction's `frame_id` gives `frame_id`, `frame` (a frame is an epoch, the
session or the dataset, all dataset-scoped, so no `frame_session`).

**Builder's choice:**

- The bare and `_session` columns appear only for edges whose declared target
  classes include `entity`: only entities have a `local_identifier`. An edge to
  a statement, value, method or time reference has only its `<e>_id` column.
- A bare edge column never collides with a field column: field columns are leaf
  paths, so a structure field such as `method` or `time_reference` is never a
  column itself (`method.term.node` is a field column, `method_id` an edge
  column).
- An edge the class declares as repeatable (`multiple`) takes a list sheet
  (section 9.3) with the same three columns.

### 5.2 Resolution

For each edge cell, in order:

1. `<e>_id` given: the id must name a stored document, or a document an earlier
   row of the same call creates. Its class must be one the edge allows.
2. `<e>` given: find the entities with that `local_identifier` in the scope
   (the dataset, for organisms, sessions, epochs and dataset-level entities;
   the session that `<e>_session` names, for others), among stored documents
   and rows of the same call. Exactly one must match.
3. Both given: they must name the same document.
4. Refused, with the row number, the column and the value: no match
   (`unresolved`), more than one (`ambiguous`), a disagreement (`edge
   disagrees`), a class the edge does not allow (`wrong target class`).

A name is never used to find a document (the decision). A value that matches no
`local_identifier` but matches an entity's `name` is still `unresolved`; the
report may say which entity has that name, so the person can fix the cell.

**Builder's choice:** retracted documents are not edge targets: an edge that
reaches only a retracted document is refused (`target retracted`) and the report
shows the retraction's reason ([v2 writer design]: "shown with their reason when
a link reaches one").

**Builder's choice:** a row may point at a document another row of the same call
creates (an organism and its species assertion in one `ndi.v2.batch`).
Resolution searches the call's planned documents and the stored ones together;
a key present in both is the same document.

### 5.3 The `session` column on an entity row

An entity of any kind but organism, session, epoch or a dataset-level kind
(section 4) is keyed by its owning session. Its row names that session in a `session` column (the session's
`local_identifier`). This is a lookup scope, not a stored field: v2 stores no
`session_id` (T21).

[time places statements, participation places entities] places an entity in a
unit "when a placed statement names it, or a relation states it (`participates
in` a session or an epoch, for any entity ...)", and "a group follows its
members". That answers Q1 and Q5 (section 14):

- **The row places the entity.** A session-keyed entity row that is not a group
  also writes a `participates in` (RO:0000056) relation from the entity to its
  `session`, a second document of the row listed in the preview, unless the
  call or the database already holds that relation.
- **`epoch`** (an optional column, not on a group's template): the
  `local_identifier` of a recording epoch of that session. The `participates
  in` relation then goes to the epoch, and the entity is in the session too
  (membership passes upward). An epoch that is not in the row's session is
  refused (`epoch not in session`).
- **A group** writes no relation of its own: it is placed through its members,
  by a `member of` row of the same call from a member placed in that session (or
  a placing relation from the group to the session).
- **A new session-keyed entity that nothing places is refused** (`not placed`):
  a re-run could not find it. It is placed by its participation, a placing
  relation row, an interaction of the same call framed by the session, or, for
  a group, its members.

## 6. Modes

From the decision: "the default mode is `update` (create, or a new version where
content changed), with `create` and `retract` (with a reason)".

| mode | key not found | key found, content the same | key found, content changed | key found, retracted |
|---|---|---|---|---|
| `update` (default) | create (version 1) | nothing written (`unchanged`) | new version | written again as a new version, with a reason ([alternatives are ranked relations]) |
| `create` | create (version 1) | refused (`exists`) | refused (`exists`) | refused (`exists`) |
| `retract` | refused (`not found`) | retract (new version, `retracted` true) | retract | refused (`already retracted`) |

### 6.1 What "content changed" means

**Builder's choice:** the row is built into its full document (section 8) and
compared with the current version, field by field, after both are put in
canonical JSON (keys sorted, numbers as written by the JSON encoder). Left out
of the comparison: `id`, `document_creation_timestamp`, `version`,
`version_reason`, `version_by`, `retracted`. An optional field the row leaves
blank is **absent** in the new version; it does not keep the stored value. So a
row is the whole document, not a patch. The one exception is a directed
relation's `order`: left blank, it is written as -1, its blank ("unordered";
`schemas/did_v2/relation/directed_relation.json`), as
`did2.build.directedRelation` writes it and VH-Lab/NDI-matlab#1542 made the
writer do.

### 6.2 Optimistic concurrency

[documents are versioned] (ii): an edit is "refused unless it is based on the
current version". The plan records, for every row that makes a new version, the
current version it was compared with. The commit passes that number as
`BasedOn` to the database; if another writer has written a newer version in
between, the database refuses (`did2:database:staleVersion`) and the whole
commit is rolled back.

### 6.3 Reasons and authors

Every new version and every retraction carries a reason ([documents are
versioned] (ii), (v); the database refuses one without:
`did2:database:noReason`). Version 1 needs none.

**Builder's choice:** the call's `Reason` applies to every row; a row may give
its own in the control column `@reason`. A plan with a new version or a
retraction and no reason for it is refused at preview, row by row. `By` (a
name, an ORCID iD or a program) goes into `version_by`; when the call gives
none, the writer uses the person configured for the NDI installation, and
leaves it absent when there is none.

## 7. Preview, then one transaction

From the decision: "every call can be previewed (`preview`, dry run) and commits
all or nothing, recording provenance".

### 7.1 Stages

Both `preview` and `create` run the same stages; `create` then commits.

1. **Read** the rows (table or struct), and any list sheets.
2. **Parse** every cell by its column's declared type (section 9.2).
3. **Terms and bindings**: check every term cell against the term registry
   and the call's staged terms, and every statement row against its
   variable's registered or staged binding (section 10).
4. **Edges**: resolve every edge cell (section 5.2).
5. **Derive** the fields the person does not give (section 9.1).
6. **Build** each document with `did2.build` (its validation, rules and strict
   modes as armed), and check relation endpoints.
7. **Key**: find each row's key in the database and in the call (section 4).
8. **Plan**: decide each row's outcome by the mode (section 6).

Every stage runs over every row before the call stops, so one preview lists
every problem, not only the first.

### 7.2 The report (data; the look is mockups to Jess)

Denominator first (CLAUDE.md rule 5):

| field | meaning |
|---|---|
| `rows` | how many rows were given (per sheet, for list sheets) |
| `outcomes` | counts by outcome: `create`, `new version`, `unchanged`, `retract`, `refused` (they sum to `rows`) |
| `per_row` | one entry per row: row number, outcome, the document id (minted or found), the class, the current version it was compared with, for a new version the fields that changed (path, old, new), the ids of every document the row writes (section 8), and for a retraction its dependents (section 11) |
| `refusals` | one entry per problem: row number, sheet, column, the cell as given, a code (`unresolved`, `ambiguous`, `wrong type`, `not in registry`, `exists`, `stale`, ...), a sentence, and for a binding refusal its hint and both fixes (section 10.3) |
| `staged_terms` | the staged terms the plan uses, which rows use each, and the registered terms that may match each (section 10.1) |
| `staged_bindings` | the staged bindings the plan uses or stages, and which rows use each (section 10.2) |
| `warnings` | one entry per warning: row number, sheet, a code (`local identifier in another dataset-less session`), a sentence, and what it names (the identifier and both sessions, section 4); a warning refuses nothing and does not stop the commit |
| `pyramid_suggestions` | one per array value too big to show at screen resolution in one read and given without levels: the levels suggested and why (section 9.7) |
| `documents` | the documents the commit would write, counted by class (a row can write more than one: section 8) |
| `committed` | false for `preview`; for `create`, true only when the transaction committed |

A call with any refusal commits nothing (**Builder's choice**: no "skip the bad
rows"; a v1 maker that skipped them silently is the failure this replaces,
VH-Lab/NDI-matlab#1264).

### 7.3 The transaction

A commit writes every planned document (new documents, new versions,
retractions) in one database transaction: within one database, all of it, or
nothing.

**The database method.** `did2.database.sqlitedb.add` writes a list in one
transaction; `update` and `retract` each write one document in a transaction
of its own. A batch with adds, new versions and retractions needs one
transaction across all three. **Builder's choice:** the database method
`commitBatch` takes the three lists (with each new version's `BasedOn`, reason
and author) and commits them together, with the same refusals as `add`,
`update` and `retract`. It is on DID-matlab `V2`; at the commit did-schema's
sibling lock names it is not yet.

**A dataset with linked sessions.** [a linked session's documents are written to
its folder]: "A document that belongs to a linked session (its entities, their
participations, its statements) is written to that session's folder database,
whether it is added through the session, the dataset or the v2 writer; only
dataset-level documents and the link itself are written to the dataset's
database." So one call may write to several databases. **Builder's choice
(reported to the team):** two database files cannot share one transaction, so
each database commits on its own: one `commitBatch` per database written, the
linked sessions' folders first and the dataset's last, each with the call's
provenance. A new version or a retraction goes to the database that holds the
document. The call stops at the first part refused; `REPORT.parts` lists each
database's part (its adds, new versions, retractions and whether it committed),
and `REPORT.partial` is true when an earlier part had already committed (its
documents stay). `committed` is true only when every part committed.

### 7.4 Provenance

Each new version carries `version`, `version_reason` and `version_by`
(written by the database, [documents are versioned]). The commit itself is
recorded as [every write records its provenance] decided: "every write of the
v2 writer is recorded in a commit log inside the database, one row per write
(when, by whom, the writer software and its version, the input file's name and
SHA-256, the ids and versions written), beside the erasure log, not as a v2
document; every document version names the write that produced it; and a
release exports the log entries of the versions it holds (for example as a PROV
summary), so a published dataset carries its provenance".

- The writer passes the call's provenance with the commit: `By`, the writer
  software and its version, the input files (none when the rows did not come
  from a file), and the call that made the write. The database writes the log
  row and links each version it writes to it, in the same transaction.
- **The input files.** [files belong to the data they hold]: "files are
  attached only to the documents whose data they hold; the probe-map file and
  the input file list go to the write's provenance (each input file's name,
  SHA-256 and original path)". So the commit lists every file the rows were
  made from (`InputFile` and `Inputs`, section 2), in the order given, each
  with its name, SHA-256 and original path; the same file given twice is
  listed once.
  A path that names a file on this computer is hashed, and a SHA-256 the
  caller gives must match its bytes; a file not on this computer needs its
  SHA-256 given. The report lists the inputs (`inputs`), in a preview too.
- **Kept copies.** [mapping tables travel with the dataset]: "the mapping
  tables and reshaping configuration a write uses are named among its input
  files in the commit's provenance, and the database keeps a copy of each,
  stored by its SHA-256 beside the commit log (not as a v2 document), so a
  later user adding sessions reuses exactly what the lab used". An input
  marked `copy` is checked against its SHA-256 and kept in the database's
  input store under that SHA-256, in the same commit; a copy already stored
  is shared, and a mismatch refuses the commit.
- **What the commit records, as built** (VH-Lab/NDI-matlab#1513, squash
  e0cfcb91, `ndi.v2.writer.run` and `ndi.v2.writer.inputList`; the database
  side VH-Lab/DID-matlab#754, squash 0a466d48, `did2.database.sqlitedb`):
  - The list goes to `commitBatch`'s `Provenance.inputs`, one entry per input
    (`name`, `sha256`, `path`, `copy`), and the database writes one
    `commit_inputs (commit_id, position, name, sha256, path, kept)` row per
    input, in the order given, in the commit's transaction. The commit log's
    one-file columns `input_name` and `input_sha256` still hold the first
    input's name and SHA-256, for readers of the one-file form.
  - A kept copy is the file `<database folder>/inputs/<sha256>` (the input
    store), never a v2 document; `inputPath(sha256)` reads it back, and is an
    error, never an empty path, when no commit kept that file. A call that
    writes nothing keeps no copy and writes no input rows.
  - A database with no input list or input store records one input file only.
    A call to one that would write something with more than one input, or
    with any input marked `copy`, is refused (`no input store`) and commits
    nothing: the provenance [files belong to the data they hold] and
    [mapping tables travel with the dataset] ask for is never silently cut to
    one file.
  - Nothing about the inputs is written into the log's `notes`, which is prose
    for people. `ndi.v2.writer.commitInputs` reads a commit's inputs back from
    the list, or from the one-file columns of an older commit (its path then
    reads as empty).
  - This is how a migration's probe-map file or an import's file list is
    recorded when the import goes through the writer: in the commit's inputs,
    not as bodies ([files belong to the data they hold]; in migration the
    wiring files stay the epoch's own file bodies, [wiring files stay the
    epoch's files in migration]).
- **Builder's choice:** the report of a committed call carries the log row's
  id (`commit_id`).
- The log and the version link are a DID-matlab change (section 16).

## 8. What one row writes

| row of | writes |
|---|---|
| entity template | one `entity` document |
| statement template | one statement document (direction + value kind, T2/T3) |
| relation template | one `directed_relation` document |
| `ndi.v2.batch` | the union, in one transaction |

**Builder's choice:** one row writes one document, its own. Anything else the
person means to say about an entity (its species, strain, sex, its session) is a
statement or relation row of its own, in the same `ndi.v2.batch` when it should
land together. The exceptions are decided ones, and the preview lists every
document a row writes:

- a statement row with an `@file` or `@location` column also writes the
  `opaque_body` it owns ([a row attaches a file with an @file column], [an
  @file column writes an opaque body], [a file row can leave the file in
  place]; section 9.6);
- a statement row whose value is given as an array (`@data`) also writes the
  `sampled_body` it owns, and one more per pyramid level (section 9.6, 9.7);
- a retraction also retracts the bodies a retracted statement owns and the
  relations that place a retracted entity (section 11).

- a session-keyed entity row (not a group) also writes the `participates in`
  relation that places it, unless it is already held (section 5.3).

## 9. Templates

From the decision: "templates are generated from the did-schema class files:
columns are field paths, cells are parsed by the field's declared type, derived
fields are left out, lists go on a second sheet; templates are tables by
default, with table/struct converters".

**Builder's choice:** a template is generated when it is asked for, from the
class files the writer's schema cache has loaded (`DID_SCHEMA_PATH`), not stored
as a file. It cannot drift from the schema. A template can be saved to a
spreadsheet file for people to fill in (one sheet per table); the layout of that
file is mockups to Jess.

### 9.1 Columns

A template's main table has:

1. **Control columns** (**Builder's choice**, prefixed `@` so no field can
   collide): `@row` (an optional label the list sheets point at; default: the
   row number) and `@reason` (section 6.3). A statement template also has
   `@file`, `@location` and `@format` (section 9.6, [a row attaches a file
   with an @file column], [a file row can leave the file in place]) and, when
   the template is asked for with the option `Data`, `@data` (section 9.6).
2. **Key columns** first, then every other column, in the class chain's
   root-first order.
3. **One column per leaf field path** of the class chain (for a statement: the
   direction's chain followed by the value kind's chain). A path walks through
   structures and value cells with dots: `mass.source_numeric`,
   `mass.tolerance.minus`, `time_reference.value.start.datetime`.
   An ontology term is two leaves, `<path>.node` and `<path>.name`
   (section 9.2).
4. **Edge columns** (section 5.1).

**Left out (derived)**, **Builder's choice** of which fields count as derived:

| field | derived how |
|---|---|
| `id` | found by the key, or minted (section 4.2) |
| `document_creation_timestamp` | the commit time |
| `version`, `version_reason`, `version_by`, `retracted` | the database (section 6) |
| `document_class` and the chain | from the template |
| `entity_type`, in an entity template for one type | from the template's type |
| `variable`, in a statement template with `Variable` given | from the template |
| a value cell's canonical number (`grams`, `seconds`, `celsius`, ...) | from `source_numeric` and `source_unit` with the registry's `canonical_unit` and `factor`. A person may instead give the canonical column only (then no source is written); the template carries it as an optional column, after the source columns |
| the other half of a term (`node` from `name`, or `name` from `node`) | from the registry |
| `data_type`, `datum_order` | from the value kind when it is a typed cell; asked for only when the value is an untyped array |

Every other declared field is a column, required or optional as the class file
says.

### 9.2 Parsing a cell by its declared type

| declared type | a cell is | refused when |
|---|---|---|
| `char`, `string` | the text as given, trimmed | never (an empty cell is absent) |
| `integer` | a whole number | not a whole number, or outside a declared `minimum` |
| `double`, `number` | a number | not a number, or outside a declared bound |
| `number_or_text` | a number when the whole cell parses as one, else the text | never |
| `boolean` | `true`/`false`, `1`/`0`, `yes`/`no` (any case) | anything else |
| `timestamp` | ISO 8601 with a zone | not ISO 8601 |
| a `datetime` cell | ISO 8601 at the precision written; `zone` its own column | not ISO 8601 |
| `matrix` | a JSON array, or a single number | not a numeric JSON array |
| `did_uid` | an id in `did.ido` form | not that form |
| `ontology_term` | `.node` a CURIE, `.name` a label; either is enough when the registry holds the term; a bound field accepts only the binding's values | neither given; node and name disagree with the registry; not in a closed list; not in the registry and not staged (section 10) |
| a field with `enum` | one of the listed values | anything else |
| a union (`time` or `datetime`) | the columns of each alternative; exactly one alternative filled | both or neither (when required) |

**Builder's choice:** a statement's own value is one cell per row. A series is
one cell holding a JSON array in the canonical (or `source_numeric`) column,
with one unit, as the numeric shape keeps it (`did_v2_numeric_shape_plan.md`).

### 9.3 Lists on a second sheet

A field that holds a list (a structure field that is not `mustBeScalar`, such as
`conditions`, `method.parameters`, `global_identifiers`, `roles`,
`dose.ingredients`, `dimensions`, `covariates`) gets its own sheet.

**Builder's choice:** the sheet is named by the field path. Its columns are
`@row` (the main table row it belongs to: the `@row` label, or the row number),
`@index` (its position in the list, 1-based; default: sheet order within a
`@row`), then the list entry's own leaf paths, parsed the same way. A list of
plain values (`global_identifiers`) has one column, `value`. A list inside a
list entry (rare) gets its own sheet with `@row` pointing at the outer sheet's
row.

### 9.4 Tables and structs

Tables are the default form of rows and templates. **Builder's choice:** two
converters, `toStruct(T, sheets)` and `toTable(S)`. The struct form is one
struct per row with the field paths expanded into nested fields
(`s.mass.tolerance.minus`) and lists as arrays in place; edges are fields named
as their columns (`s.entity`, `s.entity_session`). Every write call accepts
either form.

### 9.5 Column information for the layout

For Jess's template layout and for checking, the template also returns one
record per column: `path`, `declared type`, `required`, `allowed values` (a
closed binding list), `unit choices` (from `unit_bindings` when the variable has
one), `documentation` (the class file's text), and `derived from` (for the
optional canonical columns). The look is mockups to Jess.

### 9.6 Files and arrays: a row's data body

[a row attaches a file with an @file column]: "a template row attaches a file
with an `@file` control column naming its path; the row's statement gets a data
body (`opaque_body` or `sampled_body`, T6) it owns, written in the same
all-or-nothing commit, and a missing file refuses the commit". [an @file column
writes an opaque body]: "A row's `@file` column always writes an `opaque_body`;
a `sampled_body` comes from a value given as an array. To be revisited only if
an import needs NDI to read raw binary files directly."

- **`@file`**: the path of the file to attach. The row's statement gets an
  `opaque_body` it owns (its `owner_id` edge points at the statement), and the
  statement's value is that body, so its value columns stay blank. The file is
  ingested into the database in the same commit; a path that names no file is
  refused at preview, with its row.
- **`@location`** (**Builder's choice**: the column's name): [a file row can
  leave the file in place]: "a writer file row can record a file by location
  without copying it into the database, as `ndi.setup.V2.attachFile`
  `'Ingest', false` does". The row gets the same `opaque_body` an `@file` row
  gets, with the same id, but the body records the file's full path (a
  relative path is taken from the current folder) and nothing is copied into
  the database. For a file recorded by location its path is content: the same
  bytes at a new path write a new version of the same body (a file that moves
  is a new version of the same file record, not a new record). For an `@file`
  file the path is not content. The body's id is minted from its owner and its
  role, not from the column, so a row that changes from `@file` to
  `@location` (or back) also writes a new version of the same body. As built
  (VH-Lab/NDI-matlab#1513, squash e0cfcb91, `ndi.v2.writer.plan`): only a
  statement row attaches a file, and the file must exist when the call runs;
  a retraction names the statement only and needs no file.
- **`@format`** (**Builder's choice**): the attached file's format, a
  registered term (its node or name). `opaque_body` requires `format`
  (`require_inherited`), so a row with `@file` or `@location` and no `@format`
  is refused.
- **`@data`** (**Builder's choice**: the column's name and shape): the value
  given as an array, which writes a `sampled_body` the statement owns. The cell
  holds the array, its dimensions (one per array dimension, each with its term
  and extent), the covariates known along them (such as the sample times), and
  optionally its pyramid levels (section 9.7). The array's element type is the
  body's data type. Like `@file`, it leaves the value columns blank. It is a
  structured cell, not text: it is given in the struct form of the rows
  (section 9.4).
- A row gives at most one of `@file`, `@location` and `@data` (a row giving
  both `@file` and `@location` is refused, `file and location`).

### 9.7 Pyramid levels

[pyramids are a data-body option] (tracked in VH-Lab/NDI-matlab#1007): "the v2
writer gets an option to write pyramid-style data bodies for big data". Each
level is a `redundant` `sampled_body` that sits on the full-resolution body it
reduces, a reduction of the full data ([a pyramid level is a reduction of the
full data], [pyramid levels are coarser versions of the signal they sit on]);
the statistics a level may name are those of [the statistics a pyramid level
names]. Those lines (all tracked in VH-Lab/NDI-matlab#1007) say what a level
holds; this section says only how a writer row asks for levels.

- **Asking for levels.** The `@data` cell may list its levels, each with its
  reduction factor along each dimension and its reduction (a statistic, or the
  min/max envelope), and for an anti-aliased decimation its filter. The writer
  computes every level from the full data and writes it in the same commit.
- **Suggestions.** [the makers suggest pyramid levels for big data]: "The
  writer's plan and preview suggest pyramid levels for a data body too large to
  show at screen resolution in one read (about a million samples per channel
  for a time series, or about 4,096 pixels on a side or a deep stack for an
  image), with as many levels, at a fixed factor, as it takes for the coarsest
  to fit a screen width (about 2,000 samples, or 1,024 pixels on a side). The
  person accepts or overrides; nothing is added without them." An `@data` cell
  with no levels writes none; the report lists the suggestion
  (`pyramid_suggestions`: the row, the levels, and a sentence saying why), and
  the person accepts it by passing those levels back, or gives their own.
  **Builder's choice:** the thresholds as written: a time series is a body with
  a dimension of at least 1,000,000 samples along time; only that dimension is
  reduced, by a factor of 10 per level, until it has at most 2,000 samples. An
  image is a body with at least two spatial dimensions, one of more than 4,096
  positions or more than 4,096 x 4,096 in all; each spatial dimension of more
  than 1,024 positions is halved per level until it has at most 1,024. Other
  dimensions (channels, frames) are never reduced and never make a body big.
  The cell may say `suggested` (take the suggestion as it is) or `none` (write
  no level and stop the suggestion).
- **The default reduction.** [the default pyramid reductions]: "the reduction a
  suggested pyramid level names by default is the min/max envelope (its
  length-2 dimension of minimum observed value (STATO:0000150) and Maximum
  (NCIT:C25564)) for a time series; the median (NCIT:C28007) for an image,
  taken as the lower of the two middle values on an even block, so every value
  is one the block holds and the level keeps the image's type; and the mode
  (NCIT:C53320) for a logical image (a mask). Every level keeps its body's
  element type. The suggestion always shows the reduction, and the person can
  change it."

## 10. Terms

From the decision: "terms not in the registry may be staged (label + definition)
and submitted with `suggestTerms`, and a release refuses staged terms; a
term-registry viewer is built".

- Every term cell is checked against the term registry
  (`schemas/registry/did_v2_term_registry.json`, via DID-matlab's
  `TermRegistry` strict mode). A term the registry holds passes.
- [every term is checked]: "Every term the writer writes is checked against its
  registered or staged binding, a data body's dimension term included".
- A term the registry does not hold passes only when it is staged (section
  10.1). Otherwise it is refused (`not in registry`) with its row, and the
  refusal shows the registered terms that may match it.

### 10.1 Staged terms

- **What may be staged.** [any field can take a suggested term]: "Every
  vocabulary field may take a staged term, a statement's variable included."
  [adding a value to a fixed list is a widening]: "A field with a fixed list of
  values (a relation's name, an entity's `type`, a variable's listed `values`)
  can take a staged value: adding a value to the list is a binding widening,
  staged and reviewed the same way, and a release waits for it like any staged
  term" (section 10.2).
- **How.** The `StagedTerms` option is a table with `label` and `definition`
  (both required) and, optionally, `ontology` (where the person thinks it
  belongs) and `node` (a candidate CURIE).
- **Registered terms first** ([any field can take a suggested term]): "Before a
  new term is staged, the writer and its interface show the registered terms
  that may match and ask the user to confirm none does, then guide them to a
  term in an existing ontology, and only then to a new EMPTY term (T19's
  order)." So a staged term is refused until the person has answered both:
  - [staging an exact match is refused]: "Staging a label that is the name or
    an exact synonym of a registered term is refused, naming the registered
    term; weaker matches are shown as suggestions only."
  - when registered terms may match, the staged row confirms none does;
  - when a search of existing ontologies finds a term with that label, the
    staged row confirms it is not the meaning, or gives its node instead.
  **Builder's choice:** the two confirmations are the `StagedTerms` columns
  `no_registered_match` and `no_ontology_match` (true or false); the ranking
  of "may match" (name, then synonym, then shared words, then containment) and
  the look of the flow are mockups to Jess.
- **A listed staged term passes.** [a listed staged term passes]: "A term the
  database already lists as staged and open passes in a later writer call
  without being staged again; staging it again with a different definition is
  still refused."
- **Builder's choice:** a staged term is written into the document as
  `{node: "", name: <label>}` (the shape `did2.build.term('', name)` already
  takes). The database keeps a list of the staged terms in use: label,
  definition, optional ontology and node, the field paths that use it, who
  staged it and when. This list is database state, not a v2 document; a commit
  adds the call's staged terms to it in the same transaction.

### 10.2 Staged bindings

- [a staged variable stages its binding]: "Staging a variable also stages its
  binding, at least its value kind and unit, through the same contribution
  workflow as terms ([one contribution workflow for terms and bindings]); the
  writer checks rows using the variable against that staged binding until both
  are registered." [every staged variable stages its binding]: the same for a
  condition's or covariate's variable; [every term is checked]: "staging a
  dimension term stages its binding".
- [bindings can be staged]: "A binding can be staged when it is new (a
  registered variable that has none) or widens an existing binding without
  changing what its values mean (another statement direction, another accepted
  source unit, a wider ontology branch for a term); existing statements stay
  valid and new ones are checked against the widened row until it is
  registered. A new value kind for an existing variable is refused: the writer
  says why and offers, in T19's order, a registered variable that fits, a term
  from an existing ontology, or staging a new, more specific variable with its
  own binding. Changing a registered variable's kind is a registry change
  through the contribution workflow, not something an import stages."
- **Builder's choice:** a staged binding is a row of the `StagedBindings`
  option: the variable (or, for a fixed list, the field), the value kind, the
  directions, the units, the ontologies of its terms, and the values it adds to
  a fixed list. A staged value written into a fixed list stages its widening
  itself. Like staged terms, the database lists the open staged bindings, and a
  later call's rows are checked against them.

### 10.3 Every row is checked against its binding

[the writer checks every row against its binding]: "The writer checks each
statement row against its variable's registered or staged binding (direction,
unit, ontology, value kind) and refuses a row outside it". A refusal never
stages anything. [a refusal hints at its kind]: "The person decides whether a
refusal is a row to change or a change to stage, and nothing is staged by a
refusal." Each binding refusal carries a hint and both fixes:

| refused | hint |
|---|---|
| a unit | a likely gap when it is a unit of the same quantity as an allowed one; a likely error when unknown or of another quantity |
| a direction | a likely error when a rule settles it (an assertion with a time, T21); otherwise can't tell |
| a term outside the binding's ontologies | a likely error when a term with the same label is in an allowed ontology; otherwise can't tell |
| a new value kind | points to a better-fitting or new variable |

**Builder's choice:** a refusal's `hint` is one of `likely error`, `likely gap`,
`can't tell` or `another variable`, with `hint_reason` (the check it rests on)
and `fixes` (`row`: how to change the row; `stage`: what to stage instead). A
unit's quantity is read as the registry's `canonical_unit`. [the writer checks
every row against its binding] also says: "Before each dataset import (Haley,
Dabrowska, Babu), its rows are run through `preview` and the refusals are
brought to Jess Haley, sorted into likely row errors and likely registry gaps,
before the import runs."

### 10.4 Submission, release and resolution

- **`suggestTerms(where)`** gathers the staged terms and bindings the database
  holds into one submission: per term, the label, the definition, the optional
  ontology and node, the fields that use it, how many current documents use it,
  and one example row; and the open staged bindings.
- [an unused staged term is not submitted]: "A staged term that no current
  document uses is left out of the submission suggestTerms builds and is
  reported as unused; it stays on the database's list."
- [an unsupported ontology files a lookup issue]: "`suggestTerms` marks a
  staged term whose suggested ontology is unsupported (not in
  ndi-ontology-matlab, not a prefix did-schema knows)", and the relay files the
  lookup issue.
- [term suggestions go through NDI Cloud]: "A user needs no GitHub account to
  suggest a term or binding. `ndi.v2.suggestTerms` builds the submission and,
  for now, saves it to a file; a signed-in user sends it through an NDI Cloud
  endpoint, which files the issues ... An issue names the submitter by their
  NDI Cloud name, never their email." The relay and its review flow are
  Waltham-Data-Science/did-schema#605 and Waltham-Data-Science/ndi-cloud-node#177;
  the button and the flow's look are mockups to Jess.
- **A release refuses staged terms:** `createRelease` refuses while any current,
  not retracted document holds a staged term, and names them ([adding a value
  to a fixed list is a widening]: a release waits for a staged widening too).
  **Builder's choice:** this check is in the database's `createRelease` (a
  DID-matlab change).
- **Builder's choice:** when a staged term is registered, the writer's
  `resolveStagedTerms(where, map)` (label to node) writes a new version of each
  document that uses it, with the reason "staged term <label> registered as
  <node>", in one transaction.

The term-registry viewer (Waltham-Data-Science/did-schema#605) produces, per
term: node, name, definition, status, where it is used, and which fields accept
it. Its look is mockups to Jess.

## 11. Retracted documents

From the decisions: a document is retracted, not deleted, with a reason
([documents are versioned] (v)); "retracted documents are hidden from searches
by default, shown with their reason when a link reaches one, and listed in the
changes-since-release report" ([v2 writer design]); "a retracted document may be
written again, as a new version with a reason" ([alternatives are ranked
relations]).

- `retract` writes a new version with `retracted` true (the database's
  `retract`). Earlier versions stay readable (`history`, `getAt`).
- Searches leave retracted documents out by default: `search(q)` already does;
  `IncludeRetracted` shows them.
- A link that reaches a retracted document shows it with its reason: the object
  layer reads it with `get` (which still returns it) and shows `version_reason`.
  The writer refuses a new edge to it (section 5.2).
- `changesSince(release)` lists a retraction as a change with `retracted` true
  and the reason (it does today).
- A retracted key found in `update` mode is written again (section 6).

### 11.1 Dependents

[a retraction lists its dependents] (the answer to Q6): "the preview of a
retraction lists every current document that points at the retracted one, and
the retraction is refused unless those are retracted in the same call or the
call says `KeepDependents`; dependents that stay show the retraction's reason
through the link."

Two kinds of dependent are retracted with it, not asked for:

- [retracting a statement retracts the bodies it owns]: "Retracting a statement
  also retracts the data bodies it owns, and the preview lists them first".
- [retracting an entity retracts the relations that place it]: "Retracting an
  entity also retracts the relations that place it (its participation, its
  membership), and the preview lists them first".

So a retraction's `per_row` entry lists, in order, the bodies or placing
relations retracted with it, then every other current document that points at
it; the call is refused unless each of those others is retracted by a row of
the same call, or `KeepDependents` is true; the refusal names each dependent
that stays by its id. **Builder's choice:** a document that points at a placing
relation retracted with an entity is a dependent of that retraction too.

## 12. Treatments and measurements are statements

From the decision: "treatments and measurements are statements written through
the statement template". A treatment is a `manipulation` and a measurement an
`observation` (an assertion when it has no time), each with the value kind its
value has (`dose`, `mass`, `term`, ...). There is no treatment or measurement
template of their own: `ndi.statement.template("manipulation", "dose")` is the
treatment template. Which variable, method and value kind each v1 treatment or
measurement class becomes is what its migrator's decided targets say
(`schemas/registry/did_v2_migration_decisions.json`), not this spec.

## 13. Worked examples

The examples show the columns they use; a generated template has every column
of section 9.1, and the blank ones are left out here for space. Ids are shown
shortened.

### 13.1 An entity table: three mice

`ndi.entity.template("organism")`, filled in. `entity_type` is fixed by the
template and is not a column.

| @row | local_identifier | name | notes |
|---|---|---|---|
| m1 | mouse_0001 | Mouse 1 | |
| m2 | mouse_0002 | Mouse 2 | ear tag lost on day 3 |
| m3 | mouse_0003 | Mouse 3 | |

Sheet `global_identifiers`:

| @row | @index | value |
|---|---|---|
| m1 | 1 | RRID:IMSR_JAX:000664 |

`ndi.entity.create(dataset, T)` on an empty dataset: preview `rows` 3,
`outcomes` {create: 3}. A second run with the same table: {unchanged: 3},
nothing written. A third run with Mouse 2's note changed and
`Reason="corrected note"`: {unchanged: 2, new version: 1}, and `per_row` for
row 2 lists `notes` old and new.

The document row 1 writes (the root-class fields as the database writes them;
`version` as [documents are versioned] adds it):

```json
{
  "document_class": {"class_name": "entity", "superclasses": ["document"]},
  "depends_on": [],
  "id": "41a6c0e2d9b7f305_8c1e...",
  "document_creation_timestamp": "2026-12-19T15:02:11Z",
  "version": 1,
  "entity_type": {"node": "COB:0000022", "name": "organism"},
  "local_identifier": "mouse_0001",
  "name": "Mouse 1",
  "global_identifiers": ["RRID:IMSR_JAX:000664"]
}
```

Their species is a statement and their sessions are relations: rows of the
statement and relation templates, in the same `ndi.v2.batch` when they should
land together.

### 13.2 A statement table: body weight, a value with sub-fields

`ndi.statement.template("observation", "mass", Variable=<Body Weight>)`.
`variable` is fixed by the template. The value cell `mass` has sub-fields: the
number as measured (`source_numeric`, `source_unit`), `approximate`, and a
`tolerance` with `minus` and `plus`. The canonical `mass.grams` is derived.

| @row | entity | mass.source_numeric | mass.source_unit.name | mass.tolerance.minus | mass.tolerance.plus | time_reference.value.start.datetime | time_reference.value.start.zone | frame |
|---|---|---|---|---|---|---|---|---|
| w1 | mouse_0001 | 24.1 | gram | 0.05 | 0.05 | 2026-12-01T09:30 | America/New_York | session_2026_12_01 |
| w2 | mouse_0002 | 22.7 | gram | 0.05 | 0.05 | 2026-12-01T09:34 | America/New_York | session_2026_12_01 |

`entity` needs no `entity_session` (organisms are dataset-scoped); `frame`
names a session (dataset-scoped) by `local_identifier`. The key of row w1 is
(mouse_0001's id, NCIT:C81328, no method, frame session_2026_12_01 +
2026-12-01T09:30 America/New_York, conditions {fasting: true}, no value links)
([a statement key includes its conditions and value links]: a mass has no
identifying edges of its own).

Sheet `conditions`:

| @row | @index | variable.name | logical |
|---|---|---|---|
| w1 | 1 | fasting | true |
| w2 | 1 | fasting | true |

The document row w1 writes:

```json
{
  "document_class": {"class_name": "observation",
                     "superclasses": ["interaction", "statement", "document", "mass", "value", "data"]},
  "depends_on": [{"name": "entity_id", "document_id": "41a6c0e2d9b7f305_8c1e..."},
                 {"name": "frame_id", "document_id": "<session_2026_12_01's id>"}],
  "id": "<minted from the key>",
  "document_creation_timestamp": "2026-12-19T15:04:40Z",
  "variable": {"node": "NCIT:C81328", "name": "Body Weight"},
  "mass": [{"grams": 24.1,
            "source_numeric": 24.1,
            "source_unit": {"node": "om:gram", "name": "gram"},
            "tolerance": {"minus": 0.05, "plus": 0.05}}],
  "time_reference": {"value": {"start": {"datetime": "2026-12-01T09:30",
                                         "zone": "America/New_York"}}},
  "conditions": [{"variable": {"node": "ZECO:0000114", "name": "fasting"},
                  "logical": true}]
}
```

(`depends_on` is shown in the shape `did2.build.document` writes; the
`superclasses` list is abbreviated to names.) A row giving 24100 `milligram`
writes the same `grams` (24.1), with `source_numeric` 24100 and `source_unit`
milligram, so it is a changed version of row w1's document, not a new one: the
key has not changed.

### 13.3 A relation table: mice in a cohort, in order

`ndi.relation.template(<member of>)`. `member of` is an ordered relation
(`relation_bindings`), and a group is "another entity", keyed by its owning
session, so the parent needs `parent_session`. `order` is content, not key
([order is never part of a relation key]): each row's key is (child,
`member of`, cohort_A).

| @row | child | parent | parent_session | order |
|---|---|---|---|---|
| r1 | mouse_0001 | cohort_A | session_2026_12_01 | 0 |
| r2 | mouse_0002 | cohort_A | session_2026_12_01 | 1 |
| r3 | mouse_0003 | cohort_A | session_2026_12_01 | 2 |

`order` is counted from 0, as `did2.build.directedRelation` counts it.
A later run that swaps rows r1 and r2's orders writes a new version of each of
those two relations (`changed`: `order`), not two more relations.
If `cohort_A` is not found in that session the rows are refused:

| row | column | value | code | sentence |
|---|---|---|---|---|
| 1 | parent | cohort_A | unresolved | no entity with local_identifier "cohort_A" in session "session_2026_12_01" |
| 2 | parent | cohort_A | unresolved | (same) |
| 3 | parent | cohort_A | unresolved | (same) |

and nothing is written. With the group entity written first (or in the same
`ndi.v2.batch`), row r1 writes:

```json
{
  "document_class": {"class_name": "directed_relation", "superclasses": ["relation", "document"]},
  "depends_on": [{"name": "child_id", "document_id": "41a6c0e2d9b7f305_8c1e..."},
                 {"name": "parent_id", "document_id": "<cohort_A's id>"}],
  "id": "<minted from the key>",
  "document_creation_timestamp": "2026-12-19T15:06:02Z",
  "relation": {"node": "RO:0002350", "name": "member of"},
  "order": 0
}
```

## 14. Open questions for the team

Each is about meaning; each recommendation is Proposed (not decided) unless a
decision line follows it.

**Q1. How is an entity keyed by its owning session (section 4) placed in that
session, so a re-run finds it by (session, `local_identifier`)?** T21 places
subjects and rigs by `participates in`, epochs by `isPartOf`, and probes,
elements and groups by the documents that name them. A group or probe the
writer creates before anything names it has no session membership yet, so the
key cannot find it on a re-run. This is the team's open question about entities
that only relations point at (the session-index question).
*Recommendation:* decide that question first; until then, the writer refuses an
entity row of such a type unless the same call also writes the document that
places it in the row's `session`.
*Settled by Jess Haley, 2026-12-22 [time places statements, participation places entities] (`did_v2_go_forward_class_audit.md`): the row's `participates in` relation, a placing relation, an interaction framed by the session, or for a group its members, place the entity; an entity nothing places is refused (section 5.3).*

**Q2. What records a commit's provenance?** [v2 writer design] says every
commit records provenance. Each version carries `version_by` and
`version_reason`; nothing records the call itself (which file, which writer
version, which rows).
*Recommendation:* a commit log in the database (one row per commit: when, by
whom, the writer's software and version, the input file's name and SHA-256, the
ids and versions written), beside the erasure log, rather than a v2 document.
The alternative, a v2 document per commit like the `migration` record, would
put the write history in every export.
*Decided by Jess Haley, 2026-12-21 [every write records its provenance] (`did_v2_go_forward_class_audit.md`).*

**Q3. Is entity + variable + method + time enough for a statement?** Two
treatments of one animal at one moment by one method (two drugs injected
together) share all four, and differ only in their value (the dose's
formulation) or their conditions. With the decided key, the second row is
refused as a duplicate, or in `update` mode overwrites the first on a re-run.
*Recommendation:* add the statement's conditions and its value's identifying
edges (`formulation_id`, `ingredient_id`) to the key; or decide that such
statements must differ by method or time.
*Decided by Jess Haley, 2026-12-20 [a statement key includes its conditions and value links] (`did_v2_go_forward_class_audit.md`): the recommendation above.*

**Q4. When is a relation's `order` part of its key?** The decision adds `order`
"or time" to the relation key. For `member of`, order is a position: the same
child at two positions is two relations. For "alternative for", order is a rank
([alternatives are ranked relations]): re-ranking an alternative should be a new
version of the same relation, not a second relation beside the old one.
*Recommendation:* order is part of the key only when the binding says the child
may appear more than once under one parent; otherwise order is content, and a
changed order is a new version.
*Decided by Jess Haley, 2026-12-21 [order is part of a relation key only where the child may repeat] (`did_v2_go_forward_class_audit.md`), then settled by Jess Haley, 2026-12-21 [order is never part of a relation key]: no relation lets the same child appear more than once under one parent, so `order` is never part of a relation's key (section 4).*

**Q5. Does an entity row's `session` column write the relation that places the
entity?** For a subject or rig, T21's placing fact is a `participates in`
relation; for an epoch, `isPartOf`. A person filling in an entity table expects
the session column to place the entity.
*Recommendation:* yes, for the types whose binding places them by one relation
(subjects and rigs: `participates in`; epochs: `isPartOf`): the row writes that
relation too when it is absent, listed in the preview as a second document of
the row. Membership still comes from a relation, never from `where`.
*Settled by Jess Haley, 2026-12-22 [time places statements, participation places entities] (`did_v2_go_forward_class_audit.md`): yes; the row writes `participates in` to its session, or to the epoch its `epoch` column names; a group is placed by its members (section 5.3).*

**Q6. What does retracting a document do to the documents that point at it?** A
retracted organism may have statements, relations and calculations pointing at
it.
*Recommendation:* the preview lists every current document that points at the
retracted one; the retraction is refused unless those are retracted in the same
call, or the call says `KeepDependents` (then they stay, and a link from them
shows the retraction's reason).
*Decided by Jess Haley, 2026-12-20 [a retraction lists its dependents] (`did_v2_go_forward_class_audit.md`): the recommendation above; with [retracting a statement retracts the bodies it owns] and [retracting an entity retracts the relations that place it] (section 11.1).*

**Q7. How does a template row attach a file or a data body?** The makers the
writer replaces (images, the lightsheet pyramid, spatial gene expression, source
files: VH-Lab/NDI-matlab#1264) write files. The decision does not say how a row
carries bytes.
*Recommendation:* a `@file` control column naming a path; the row's statement
gets a body (`opaque_body` or `sampled_body`, T6) owned by it, written in the
same transaction, with the file ingested as `did2.database.sqlitedb.add` does
today.
*Decided by Jess Haley, 2026-12-21 [a row attaches a file with an @file column] (`did_v2_go_forward_class_audit.md`); the body is always an `opaque_body` by [an @file column writes an opaque body] (section 9.6).*

**Q8. What is the key of an entity whose type does not require a
`local_identifier`?** `entity_type_bindings` requires `local_identifier` only
of organisms, sessions and recording epochs; the other types require `name` (or
nothing). The decided keys use `local_identifier` for every entity, and the
edge rule never resolves by name.
*Recommendation:* the writer requires `local_identifier` on every entity row it
writes (the key column), whatever the type's binding requires; `name` stays the
display name.
*Decided by Jess Haley, 2026-12-20 [every entity row has a local identifier] (`did_v2_go_forward_class_audit.md`): the recommendation above.*

## 15. Builder's choices, in one list

For review; each is described where it is marked above.

1. Method and option names are the same words in MATLAB and Python, snake_case
   in Python (section 1).
2. `relate`'s and `template`'s arguments (section 2).
3. Key comparison: exact `local_identifier` after trimming; terms by node;
   method by `method_id` or node, parameters not in the key; time in canonical
   form (section 4.1).
4. Ids found by key, else minted from the key with SHA-256 in `did.ido` form;
   a given `id` must agree with the key (section 4.2).
5. Bare and `_session` edge columns only for edges that can reach an entity;
   repeatable edges on a list sheet (section 5.1).
6. Retracted documents are not edge targets; a row may point at a document
   created in the same call (section 5.2).
7. "Content changed" is a canonical-JSON comparison of the whole built
   document; a blank optional cell is absent in the new version (section 6.1).
8. `Reason` per call, `@reason` per row; `By` defaults to the configured person
   (section 6.3).
9. Any refusal commits nothing (section 7.2).
10. One new database method commits adds, new versions and retractions in one
    transaction (section 7.3).
11. One row writes its own document, plus the bodies of `@file`, `@data` and
    pyramid levels, an entity's placing relation, and what a retraction
    retracts with it (section 8).
12. Templates generated at call time from the loaded schema (section 9).
13. Control columns `@row`, `@index`, `@reason`, `@file`, `@location`,
    `@format` and `@data` (sections 9.1, 9.6).
14. The derived-field list (section 9.1).
15. The cell-parsing table, and a series as one JSON-array cell (section 9.2).
16. List sheets named by field path, keyed by `@row` and `@index` (section 9.3).
17. `toStruct` / `toTable` and the struct shape (section 9.4).
18. Staged terms written as `{node: "", name: label}` and listed in database
    state; the confirmations `no_registered_match` and `no_ontology_match`; the
    release check in `createRelease`; `resolveStagedTerms` (section 10).
19. The `StagedBindings`, `InputFile` and `Inputs` option names and the
    `copy` flag; a staged binding's columns (sections 2, 7.4, 10.2).
20. A refusal's `hint`, `hint_reason` and `fixes` (section 10.3).
21. `@format` required with `@file` or `@location`; `@data`'s shape (section 9.6).
22. The pyramid suggestion thresholds and factors (section 9.7).
23. A committed report's `commit_id` (section 7.4).
24. The class chain is part of every statement and relation key (section 4.1).
25. One commit per database across a dataset's linked folders, with
    `REPORT.parts` and `REPORT.partial` (section 7.3).
26. The dataset-less-session warning is a `warnings` entry of the report, found
    by exact `local_identifier` among the database's other dataset-less
    sessions, and never a refusal (sections 4, 7.2).

## 16. What the implementations need that does not exist yet

| piece | repository |
|---|---|
| one transaction for adds, new versions and retractions (section 7.3) | DID-matlab (`commitBatch`, on `V2`; not yet at the locked commit) |
| `createRelease` refusing staged terms; the staged-term and staged-binding lists (section 10) | DID-matlab |
| the commit log, and each version's link to the write that produced it (section 7.4) | DID-matlab |
| the commit's input list and the input store (section 7.4) | DID-matlab (`commitBatch`'s `Provenance.inputs` and `inputPath`, on `V2`; not yet at the locked commit) |
| `aggregate` in a statement's key (section 4.1) | NDI-matlab (VH-Lab/NDI-matlab#1500) |
| `ndi.statement`, `ndi.relation`, `ndi.v2.batch`, the template generator, the writer | NDI-matlab (VH-Lab/NDI-matlab#1451), NDI-python |
| the term viewer and the `suggestTerms` submission | did-schema #605 |
| the v1 makers refusing to write into a v2 dataset, naming the replacement call | NDI-matlab (VH-Lab/NDI-matlab#1264) |

**Builder's choice: shared test cases.** Both implementations should pass the
same cases: the three examples of section 13 (with their refusals, their re-run
and their changed-version runs) written as input tables and expected reports.
Where those cases live is left to the first implementation's PR.
