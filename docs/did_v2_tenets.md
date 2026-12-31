# V_eta — Brainstorm J tenets (north star)

*The durable statement of WHY V_eta is shaped the way it is. Read this before adding a
class, folding a source, or arguing a disposition. The class-by-class SPEC is
`did_v2_SPEC.md`; the migration mechanics are `did_v2_migration_plan.md`; this file is the
principles those rest on. When a design question arises, answer it from these tenets —
do not re-derive from the class list.*

## Thesis (issue #69)

> **"The subject model, and one class family for everything about a subject."**

Brainstorm J is a **subject-centric, statement-based reduction** of the did_v1 document
zoo. did_v1 put meaning in ~100+ bespoke class names; J moves the meaning **out of the
class name and into the graph + the ontology**, and re-expresses everything as a small
orthogonal spine:

> **thin subjects  ×  one statement family  ×  data-type composites  ×  typed relations**,
> with vocabularies enforced by ontology bindings.

It develops from Brainstorm H, and keeps Brainstorm I's load-bearing idea — *identity is
off the class; the data-type/shape is the leaf and the property rides on `variable`* —
then rebuilds the subject side around it.

---

## v2 guidance (reference papers)

Two papers v2 follows. Each copy is kept unmodified in `docs/references/`, with a
note giving its citation and licence.

- **Bandrowski et al. 2016, "The Ontology for Biomedical Investigations."** PLoS ONE
  11(4): e0154556, doi:10.1371/journal.pone.0154556
  ([PDF](references/bandrowski_2016_obi.pdf), [note](references/bandrowski_2016_obi.md)).
  How an investigation is described (planned process, assay, device, specimen); OBI
  terms fill v2 vocabulary slots.
- **Lepsky et al. 2026, "A motif for domain-specific analysis applets that are easy to
  learn, reuse, test, and to compose into pipelines: application to vision science."**
  bioRxiv, doi:10.64898/2026.04.27.721136
  ([PDF](references/lepsky_2026_calculators.pdf), [note](references/lepsky_2026_calculators.md)).
  The NDIcalc-vis calculators whose outputs the v2 calculation classes must stay
  faithful to.

## The tenets

### T1 — The subject is a bare identity; there is no privileged level.
A `subject` is an id + optional `local_identifier` + `description`, and **no
`depends_on`**. Organism, slice, neuron, brain region, group, or recording device — all
are subjects, with **no kind-subclasses**. Every other property is *derived from the
graph*: group-ness from incoming `member_of` edges; kind from a `term` assertion;
"biological" from whether that kind term sits under an organism branch. (SPEC §1)

*Amended 2026-10-20 (from the Haley tenet audit, T-4; Jess Haley agreed; signed
by her 2026-10-21). Since the one-entity merge (signed 2026-10-08) the subject is an `entity`, and two
sentences above no longer describe it:*
- **Kind.** An entity's **coarse kind** is `entity.type`, a bound, required field (the 19
  types of `entity_type_bindings`: organism, culture, tissue, cell, group, device,
  material, session, dataset, …). Its **finer kind** (a species, a cell type, a plate kind,
  a bacterial patch) is one `term` assertion (`material type` for materials, the
  `subject_statement_bindings` variable, species for organisms, and the like; corrected by
  [stale text batch of 2026-12-27]): never a new class, never a free-text field.
- **Edges.** An entity has no edges of its own (`depends_on: []`): its optional
  `time_reference_id` went with [times are linked from the time, not the epoch] (an epoch's
  times are found by their `frame_id`, Jess Haley 2026-12-02) and [a preparation day is a
  preparation manipulation] (a thing's preparation day is a manipulation with its own time,
  Jess Haley 2026-12-03), `did_v2_go_forward_class_audit.md`; corrected by [stale text batch of 2026-12-27].
  It stores no session: which sessions it belongs to is stated, never stored as a field
  (T21). (From 2026-10-20 until the flat layout, every document carried a required
  `session_id` inherited from the root class, then named `base`; [session membership is
  stated, not stored] removed it, Jess Haley 2026-11-30,
  `did_v2_go_forward_class_audit.md`.) Everything ABOUT it is still a statement or a
  relation pointing in.

### T2 — Everything you can say about a subject is one `statement` family.
A statement binds a **`variable`** (what — an ontology term) to a **`value`**, about a
subject (or, since 2026-10-08, any entity), optionally at a **time**. Identity rides on `variable`, not the class, so one
query spans all statements. The family branches by *epistemic direction*:
`assertion` (timeless fact), `observation` (measured from),
`manipulation` (done to), `calculation` (derived/computed about). **A property that can
change during an entity's life is never an assertion; it is stated by an interaction,
which carries its time** (Jess Haley, 2026-10-22 [T2 time-varying property]: a
developmental stage is observed or calculated, never asserted). An
assertion has no act/series (rule `assertion_no_time_dimension`: no time dimension); an interaction (observation/manipulation/calculation) adds
`method` (the verb: `{term, parameters}`, the technique and the settings it ran with,
inline or by `method_id` to a standalone `method` document -- decided 2026-10-21 and
signed, `did_v2_method_plan.md` TEAM-SIGN-OFF [method]; `method` was a bare term beside a separate
`method_parameters` list until then; since 2026-10-22 an inline block beside `method_id`
may add settings only this run had, Jess Haley [method shared plus own]), an optional `instrument_id` (declared on
observation and manipulation, not on calculation: [no rig edges on calculations], Jess Haley
2026-12-11; corrected by [stale text batch of 2026-12-27]) and
`software_id`, and requires a `time_reference`. Its per-reading positions are the value's
`dimensions` and the `covariates` along them, declared on `data` (#73 item 65; the
`sample_time` block retired under the signed data_body model, 2026-08-14, built #73 item 21;
`keys` until 2026-10-22, data_body plan AMENDMENT 6). (SPEC §3–§5)

**Statements about any entity; the family loses `subject_`; `data_type` becomes `value`**
(2026-10-08, decided by Jess Haley). The family's classes are `statement`, `assertion`,
`interaction`, `observation`, `manipulation`, `calculation` (until then `subject_statement`,
`subject_assertion`, ...), and the edge naming what a statement is about is `entity_id`
(was `subject_id`), which may point at any `entity`, as a relation's ends already may. A
subject is still the usual case. A statement about a non-subject entity (a strain, a
session) says only what that entity's class has no field for: a fact the class can hold is
held there, never also as a statement (T17, each fact stated once). Whether an assertion
about a strain holds of the subjects of that strain is not yet decided. The abstract parent
of the value kinds, `data_type`, becomes `value`: a parent names what each child IS
(`entity`, `statement`, `relation`), and a temperature, a term or a model fit IS a value;
"data type" read as an encoding, which is `datum_type` (renamed `data_type` the same day).
*(This paragraph said the leaves keep their names (`temperature_observation`,
`term_assertion`); the next one removed the leaf classes.)*

**One entity class; statements by composition** (2026-10-08, built ahead of signature and signed the same day,
, `did_v2_entity_composition_plan.md`). An entity is something the science
describes, the named periods of an experiment included; configuration (what the software
needs to read the data) is its own class off the root class `document` (`base` until the
flat layout, [flat document layout is the target]). So every entity is one `entity` class
with a bound `type` (organism ... session, epoch, protocol): its fields are identity only
(`name`, `local_identifier`, `description`, `global_identifier`, and when it existed as a
`time_reference`), and what is true of it is a statement. A statement's class is its
direction, and its value kind is a mixin listed in its `superclasses`: there are no
`temperature_observation` or `term_assertion` classes any more, only an `observation` or an
`assertion` whose document also lists `temperature` or `term` (T3). `datum_type` is renamed
`data_type`. A strain is an entity, and a subject is `instance_of` it (T17).

**Observation vs calculation is decided by provenance, not by whether software ran**
(#73, 2026-09-23). A statement whose inputs are **other statements in the dataset** is a
`calculation` and records them in `input_id` (T15); a statement produced from data
held **outside** the dataset (an instrument, raw reads that are not stored) is a
`observation` and has no `input_id`. Almost every measurement is processed by
some pipeline, so "computed by software" cannot be the test; whether the inputs are in the
dataset can be read off the document. Consequences: there is no "computed observation";
among statements `input_id` is declared on `calculation` only (a `clock_alignment`, a
relation, also has one: the timeline it maps from, T15); a lossless re-assembly of stored
statements (`oneepoch`'s concatenation) is a calculation too.

**Repeated events** (2026-10-05). The time-reference rule (signed 2026-09-30) gives a
document's time references ONE instant or extent between them, so N occurrences are never
N time references on one document. What to do instead depends on what each occurrence
carries:
- **a one-off event** is its own statement with its own time reference;
- **a recurring event with its own measurements** (a worm's patch encounters) is a LIST
  statement whose value is the occurrences' onsets (along an occurrence dimension), plus one
  statement per measured quantity whose occurrence dimension takes its positions from that
  list (a `key` covariate, through `key_id`, T14), each holding one value per
  occurrence; the statements' own time reference is the span they cover;
- **a protocol that repeats an action on a schedule** (a stimulus sequence, five
  identical doses) is an `item` along a presentation dimension: `item_id` names what was
  done, `value.item` which one at each presentation, and covariates along that dimension
  say when each began (`onset time`), when it ended (`offset time`) and whether it was a
  control (`control condition`).

### T3 — A leaf class = a direction × a data type. This is the move that collapses the zoo.
Instead of hundreds of classes, **factor**: data-type composites (`mass`, `dose`,
`term`, `item`, …) × directions = one-word leaves (`mass_observation`,
`dose_manipulation`, `term_assertion`, `item_manipulation`,
`orientation_direction_tuning_calculation`). A new measurement is a new composite or a
new `variable`; it is **not** a new hand-written class. (SPEC §6)
*Since 2026-10-08 (statements by composition) there are no leaf classes: a leaf named here
is written as its direction plus its value kind (`observation` listing `mass`). Read every
`<kind>_<direction>` name in these tenets that way.*

**AMENDED 2026-10-08 -- the product is a document, not a class** (signed 2026-10-08,
`did_v2_entity_composition_plan.md` sec. 1). A statement document's class is its direction
and its `superclasses` list the value kind's chain after its own
(`observation` + `temperature`), so the direction × value product exists only in documents.
A direction declares `value_kind {root: value, count: 1}`; the validator accepts exactly one
kind. A NAMED class remains for each v1 calculator (the eight vision calculators,
`tuning_curve_calculation` ... `receptive_field_calculation`), so the calculator code
can name it. "A leaf is made when it is needed"
below is therefore moot for the joins: no join is ever made.

**AMENDED 2026-12-11 -- a named calculator is its typed output** (Decided by Jess Haley,
2026-12-11, `did_v2_go_forward_class_audit.md` [one real class per calculator], after
Lepsky et al. 2026, which requires each calculator to produce "a single well-defined
output document type" whose "form is rigorously specified" and which downstream
calculators find by type). The exception rests on that typed output, not on "the
calculator code names them": each named calculator keeps its own class, and the class
declares the calculator's own result fields with their units (for the tuning
calculators one field named for the calculator, `orientation_direction_tuning` and the
others, holding its significance, fits and the values read off the curve), while
`tuning_curve` keeps only what every tuning curve shares. Where two v1 writers produce
different outputs, each gets its own class. `receptive_field_calculation` holds its
result in data bodies and takes `value` directly ([receptive field value retires]).

**AMENDED 2026-12-27 -- a new analysis is a generic calculation** (Jess Haley, 2026-12-27,
`did_v2_go_forward_class_audit.md` [new calculators are generic]). The named classes above are the v1
calculators'. A new analysis is a generic `calculation` with a value kind, its method term
and parameters; a named class is added only by a schema PR when a shape is shared widely.

**A relation can be a leaf the same way** (#73 review item 70, 2026-09-29): relation × a
data type, e.g. `clock_alignment ⊂ relation, polynomial`, when the relation's own value is
its data. Like a statement leaf it holds the value inline, or points at a shared standalone
value by `value_id` (the gene-mapping `directed_relation` → a `score`), never both.

**A leaf is made when it is needed, not in advance** (team, 2026-09-25, #73 item 50).
Every value stays whether or not it has a leaf (a standalone data-type document is
valid content, T6). An `_observation`, `_manipulation`, `_assertion` or `_calculation`
leaf exists only once something needs it — a migrator or second pass writes it, or a
decision names it as a target — and is then made by combining that direction with the
value. No leaf is generated for every direction "just in case": a leaf nothing
writes reads as a supported case nobody has checked.

**Undimensioned values ride a bare self-describing body (no generic numeric value).**
`direction × value` is the norm — the value carries the meaning (`voltage`, `intensity`,
`tuning_curve`). But when a value is **raw numeric with no dimensioned meaning** (an
unknown-modality recording), do **not** invent a generic `array` /
`numeric` value — that would only duplicate `sampled_body` (T6, which is already
"self-describing: axis + typed datum"). Instead the value **is** a bare self-describing
`sampled_body`: its `dimensions` and `covariates` live on the body, its `data_type` on the value (#73 item 60), and
the `variable` carries the label.
The dimensioned data_types just *add* units on top. So: type it when you can (a modality → a
composite); otherwise the self-describing body is the value. *(This is why `array` was killed
and `ngrid` phases into `sampled_body`.)*

### T4 — Relationships are first-class documents; the graph carries structure.
`directed_relation` (ordered child→parent: `part of` (`part_of`), `member of` (`member_of`),
`wasDerivedFrom` (`derived_from`), …) + `undirected_relation` (`paired with` (`paired_with`),
`sameAs` (`same_as`)); a relation is a term, named by its stored label, [vocabulary nodes] (Jess Haley 2026-10-22, `did_v2_relation_inheritance_plan.md`), the
handle in parentheses. Relations are
**binary** — a many-way group is a reified subject + `member of` edges, never a list.
Endpoints are typed `depends_on`, so referential integrity and reverse lookup are
automatic. Containment and provenance live on this ancestry spine. (SPEC §2)

### T5 — Path S: a structure earns subjecthood only when it is a thing-in-itself.
A structure a value is **attributed to** becomes its own subject + `part of` (`part_of`; the
interaction's subject is the part); a structure merely **located** stays a
`term_observation` value (a spatial-relation `variable` + an atlas term). A brain region
is normally an *address* (a value), not a subject. (SPEC §4)

*Amended 2026-10-20 (from the Haley tenet audit, T-2; Jess Haley agreed; signed
by her 2026-10-21). `part of` was the only relation this tenet named, and that is how the Haley import
first made a bacterial patch `part of` its plate (#52) before finding it must be
`located in` it (#107).* *(Relations here and in T9, T17 and T18 are named by their stored
label, the binding registry's `handle` in parentheses at first use; corrected by
[stale text batch of 2026-12-27].)* **Pick the relation by what the child is:**
- a **portion of the parent's own material** (a slice of a brain, a punch of a culture)
  → `part of` (`part_of`);
- a **separate thing located in or on it** for a while (a patch on a plate, a worm on a
  patch, a plate in an incubator) → `located in` (`contained_in`), timed;
- **one of a group** (a worm of a cohort, a neuron of an ensemble) → `member of` (`member_of`);
- a **record filed under a record** (a session under a study, a study under a dataset)
  → `isPartOf` (`included_in`).

**Then read the relation's `passes`** (T17): every assertion that would reach the child
must be true of it, or the relation is wrong.

### T6 — Storage is orthogonal to meaning; there are exactly two data bodies.
A value is inline (in `value`), shared (the statement's `value_id` points at a standalone
data-type document), or in bodies (the boolean `external` is true, `data_body` until [data_body flag is external],
Jess Haley 2026-12-01, and data_body documents point up at it; `storage_mode` was deleted by #73 item 9). The same holds for a relation
leaf (T3): `value_id` present ⇒ its inline value and descriptors are empty. The value's descriptors —
`dimensions`, `covariates`, `data_type` — live on `value`, WITH THE VALUE, so a shared value
states its own encoding once. `data_body` has **exactly two** members:
`sampled_body` (raw bytes whose layout V_eta declares — `byte_order`, `datum_order`
(declared on `data`; corrected by [stale text batch of 2026-12-27]), `chunk`, `fill_value` — with `data_type` on the value it belongs to; `summary` dropped, #68;
partial-read, value-searchable) and `opaque_body` (bytes laid out by their own `format`:
TIFF, OME-Zarr, an archive; an opaque body must state its `format`, #73 audit 2 D6). One
exemption, recorded (#73 audit 2 D13): `demo` keeps a file record outside the two bodies,
because it reproduces v1 `demoNDI`, whose schema requires the file — a fixture class, not
data. A second, decided 2026-10-22 (Jess Haley [presentation file declared]): `item` and
`manipulation` declare an optional `presentation_time.bin`, the v1 stimulus file the
presentation's onset and offset covariates are read from, kept attached as their source. The two split by **who lays out the bytes**, not by whether
there is an array: both may carry `dimensions` and `covariates` (dimensions required on a
sampled body; on an opaque body they describe the array as its format presents it) and `conditions` (lightsheet
walkthrough L1/L3, 2026-09-25). Every carrier — timeseries,
dataseries, zarr, image, generic_file — phases into those; **encoding/format is a field,
not a class**. Timing splits: the anchor lives in `time_reference`, the per-sample
cadence rides beside the value. (SPEC §8)

**Dimensions, covariates and conditions.** A **dimension** is an axis of the *stored*
array — exactly those, in order, a length-1 axis included, and never a dimension for an axis
the array does not have; it says what the axis is (a term, not unique) and how long it is.
A **covariate** is what is known about the positions along one or more dimensions (their
times, labels, a control flag), named by dimension *index*; a dimension may have none. A
**condition** is a one-value fact true of every value (an electrode offset; a reduced
pyramid level's `summary statistic: maximum`), so a covariate never runs along no
dimension. A condition true of every body sits on the statement; one true of only one body
sits on that body. A condition's variable appears at most once across a statement's
conditions, its value's covariates and any one of its bodies'; two covariates may share a
variable when they differ in `along` or in `key` (a covariate is identified by all three:
Jess Haley, 2026-11-01, [covariate variable may repeat], did_v2_data_body_model_plan.md).
Bodies point at their owner (`owner_id`) and
the owner does not list them — adding a body never rewrites the statement — so that rule is
checked in batch.

**Entry shapes.** *(Added 2026-12-29, building D3 of Jess Haley's 2026-12-27
[one consistency batch], did_v2_go_forward_class_audit.md: "the four entry shapes named in
T6 and the field-name registry"; Waltham-Data-Science/did-schema#670.)* Conditions, method
parameters, a value's statistics, covariates, fit quantities and kind cells are entries in
four named shapes. `schemas/registry/did_v2_field_names.json` `entry_shapes` lists each
shape's slots and the declarations it covers, and `tools/field_name_census.py` checks them
(E6):
- the **condition entry**: a `variable` and one value form (`numeric` with its units and
  tolerance, `count`, `term`, `text` or `logical`); the shape of conditions, method
  parameters and a value's `statistics`;
- the **covariate entry**: a condition entry laid along dimensions (`along`, the
  regular-grid slots, `key` / `index`, `cyclic`); the shape of `covariates`;
- the **fit entry**: `variable`, `symbol`, the number and units, `power`, `statistics`; the
  shape of a fit's coefficients, constraints and variables;
- the **kind cell**: a value kind's canonical slot(s) with the source number and unit as
  written, `approximate`, `tolerance`, and for a quantity `aggregate` and `statistics`.

An entry's `term` is bound `keyed_by: variable`. That the entries are named shapes is
decided; the shape names, their slot lists and the declarations each covers are Proposed
(not decided), as the registry records.

*Amended 2026-10-22 (data_body plan AMENDMENT 6; Jess Haley, [tenets follow covariates]):*
`keys` became `dimensions` + `covariates` (the NetCDF/CF model), `complete` was deleted
(sparse data is one `row` dimension with covariates), and `item.value.offset` /
`item.value.control_item` became the covariates `offset time` and `control condition`.
Conditions stay on the statement. The passages in T2, T3, T6, T13, T14, T15, T16 and T19
that described keys were updated to match.

**Primary vs. derived (the cache rule; cross-ref T10/T12).** When representation *B* is
**losslessly derivable** from representation *A*, store *A* once at the **finest grain** and
treat *B* as a **rebuildable cache**, never as a second source of truth. A materialized cache
is still one of the two bodies (usually `sampled_body`), owned by a calculation whose
`input_id` edges name its sources (T10, T15), and it carries no authority — deleting it loses nothing, because it
regenerates from *A*. Store the source, project the view. *Example:* per-neuron spike trains
are the source of truth; an ensemble's combined (time, neuron) marked-point-process is a
derived cache for fast population reads, not primary data (see `did_v2_ensemble_plan.md`).
This is the storage-side face of T12 parsimony: never store the same information twice, but
a *marked, disposable* cache is a permitted performance exception, not a duplicate source.

*Amended 2026-10-20 (the Haley tenet audit's T-8; Jess Haley agreed; signed by her 2026-10-21).*
**Derivable means rebuildable from what is stored, including every choice the derivation
makes** (a reference, a floor, a model's settings). When a choice lives only in someone's
code, the derived value is stored too, with those choices as its method parameters (the
Haley import's relative density, decision #99: its reference and its floor are in no
stored document, so the density is stored beside the estimates).

**The cache marker (required).** A calculation's `input_id` edges (T15; `derived_from_#`
before it) are overloaded — T10 uses them for *authoritative* analysis outputs (a calculation
result IS the science), while a cache is *disposable*. A consumer must be able to tell them
apart, so a materialized cache carries an explicit **`redundant: true`** marker, on the
calculation or on its body. `redundant` ⇒ adds no information, regenerable exactly, no
authority, safe to drop and rebuild; absent ⇒ the product is authoritative (a T10
calculation). Never infer cache-ness from the presence of inputs. *(Named `is_cache` until 2026-09-24: "cache" reads as
transient and possibly stale, and collides with NDI's in-memory `ndi.cache`; `redundant` names
test 1 below directly, and T13 drops the `is_` prefix. Declared ONLY on `data_body` and
`calculation` — the only places a cache can exist: an observation's source is outside
the dataset, and assertions, manipulations and standalone content are not derived. Most
calculations are NOT redundant — a clustering or a fit depends on method, version and
randomness. Nothing may cite a redundant document as a provenance input.)*

**The cache-warrant test (parallel to T12's value-warrant).** Materializing a cache is the
*exception*; before minting one, all of the following must hold — else store only the source
and project on read:
  1. *Losslessly derivable* — the cache adds **no information** the source lacks (else it's a
     source, not a cache).
  2. *A real access need* — a concrete query/read pattern is materially cheaper against the
     cache than against the source at the expected scale (e.g. windowed population reads).
  3. *Marked & regenerable* — it carries `redundant` + its sources (`input_id` on a
     calculation), and a deterministic rebuild from the source exists.
  4. *Recorded reason* — the warranting access need is written next to it (as T12 requires for
     a new value). No silent caches.

  **For a redundant BODY** (amended, #73 audit 2 D6, 2026-09-29): its source is its owner's
  non-redundant body — no edge is needed to say so — and the recorded reason goes in the body's
  `description`. (A pyramid's coarser levels, or `pyraview`'s, are the case.)
  *Amended 2026-12-27* (Jess Haley, `did_v2_go_forward_class_audit.md` [pyramid mean levels may round]):
  every level keeps its body's element type ([the default pyramid reductions]), so a
  reduced level that stores a mean of an integer image holds rounded means. A level is a
  preview; the full-resolution body is exact.

**A standalone data-type document is CONTENT, NOT A CLAIM** (team, 2026-09-24). This is about
STANDALONE documents: a leaf that combines a claim with a data type (a statement leaf, or a
relation leaf such as `clock_alignment`, T3) is a claim that carries its value inline, and
`isa value` returning it is expected (#73 review item 70). A statement's
`value_id` means "my value lives in another document", so every `value` composite is
concrete: a shared command waveform, a stimulus, an image or a gene list is written once as a
standalone document, and each statement that uses it points at it by its `value_id` edge. The
standalone document says nothing about anything until a statement references it; the statement
carries the subject and the stance.

**One body per ARRAY; a file series where only the bytes split** (team, 2026-09-24). A new
`data_body` document where the array changes (each zoom level of a pyramid); a file-series
member where one array's bytes are cut into chunks (the tiles of one level). Every body's
`body_data` is a DID file series, so an unchunked body is simply member `body_data_0`. A file
held outside the database is a member recorded by location and not ingested.

### T7 — Roles are edges, not subclasses.
The measuring/manipulating device is a subject (kind asserted), linked by a typed
`instrument_id`. `entity_id` = patient, `instrument_id` = agent, `method` = verb. No
organism/cell/instrument/medium subclasses. (SPEC §8, D2)

**Worked example (instrument vs. subject).** Extracellular voltage recorded from a brain
slice with an electrode: the *slice* is the `subject` of the `voltage_observation` (the
**patient** — its voltage is what's measured); the *electrode* is a subject too (T1), but
here it plays the **instrument role**, referenced by `instrument_id` — it is *not* the
subject of the recording.

**The trap (do not fall in):** a device is its own subject, but it is **never the observed
subject of the value it helps measure**. Ask two questions: "Whose value is this?" → the
patient (`entity_id`); "What tool produced it?" → the instrument edge (`instrument_id`).
The same electrode is the *patient* only when the statement is *about the electrode itself*
(e.g., its measured impedance is a `voltage`/`resistance` observation whose `entity_id` is
the electrode). This is the difference between *observing with* a device and *observing* the
device.

### T8 — Controlled vocabularies are hard-validated, not advisory.
A `value_set` declares an admissible set (ontology root + descendants, or an enum); a
binding registry maps `variable` (and `method`+`variable`) → a value_set or a leaf; an
ontology-aware validator resolves term values against NCBITaxon/OBI/CL/CHEBI/UBERON/RO.
`must_refer` is **existence-only** (referential, not type-checked): the graph is loosely
typed and the *ontology* carries the semantics. (SPEC §7, D9)
An enumerated set's members are `{node, name}` terms, the same shape as the value they
check, never bare strings. A member with a `node` matches a value by node; a member
whose node is still empty (staged, no ontology id yet) matches by `name`. (#73 review
item 64, 2026-09-29.)

### T9 — Datasets and provenance are first-class, FAIR entities.
Entities of type `dataset`, `person`, `organization`, `funding`, `publication`, `session`,
and the physical entities (`subject` and `web_resource` until the 2026-10-08 entity merge;
a URL is now an entity's `global_identifier`) carry a `global_identifier`, with full openMINDS field parity and a
machine-readable crosswalk. Aggregation/authorship/funding are `directed_relation`s.
A bought item is a **`product`** entity (its vendor an `organization`, reached by `has_supplier` (`sold_by`); catalog number, lot):
chemicals and ready-made formulations point at it now, and instruments, plasmids and
strains are its expected later users (#73 item 59).

### T10 — The calculator motif: analysis outputs are calculations, migrated id-preserving.
(Lepsky et al.) A calculator produces **one** output document type — a
`calculation` leaf (direction × a result composite). Migration is **1→1 with
the v1 `base.id` (the `document`'s `id` in v2) and `depends_on` preserved**, never a
dissolution: dissolving a calc changes its id and dangles every downstream consumer (the 11,448-orphan lesson). Because
`must_refer` is existence-only, id-preservation keeps the provenance graph intact.

**Amendment (Jess Haley, 2026-10-28, `did_v2_go_forward_class_audit.md` [one calculation
per named calculator output], [absolute-value fits are fit entries]): several fits are
entries, not documents.** For the v1 named calculators (the NDIcalc-vis tuning
calculators and the other named v1 calculators), one calculator output is one v2
calculation even when it holds several fits: each fit is an entry of the
`model_fit` array (in the calculator's own result field since 2026-12-11, [one real class
per calculator]), naming its own `model`, with fixed parameters in `constraints` and a
`response_transform` when it was fitted to transformed responses (e.g. absolute value).
Splitting one output into several calculations would mint ids and dissolve it, which
this tenet forbids. The method does not repeat the fitted functions. Calculations that do
not come from a named v1 calculator are not bound by this amendment.

**Amendment (Jess Haley, 2026-12-27, `did_v2_go_forward_class_audit.md` [new calculators are generic]):
a new calculator writes a generic calculation.** A new analysis is a generic `calculation`
with a value kind, its method term and parameters (T3); it gets a named class only by a
schema PR, when its shape is shared widely.

### T11 — Naming grammar: one shape, one canonical name; nothing else in the name.
- **Leaf** = `<value>_<direction>` (snake_case; direction ∈
  `observation`/`manipulation`/`assertion`/`calculation`). *Since 2026-10-08 there are no
  leaf classes (T3): a statement's class is its direction and its value kind a mixin, so
  read a `<value>_<direction>` name as that pair; the grammar governs the names written
  in prose and the eight named calculators, each the name of a calculator's one typed
  output (T3, AMENDED 2026-12-11, [one real class per calculator]).* **Composite** = the bare
  `<value>`. **time_reference** = one `time_reference` class
  (the `<origin>_<mode>_reference` family collapsed to `absolute_time_reference` /
  `relative_time_reference`, #65, and those two to one, [one time reference class], Jess Haley
  2026-11-30; the leaves say "time", #73; corrected by [stale text batch of 2026-12-27]).
- The name encodes **only the data type and the stance**. It must **never** encode:
  cardinality (`scalar_`, `_series`), storage/format (`_data`, `_file`, `_zarr`), a
  device/method subtype (`_ndr`, `_mfdaq`, `_image`), or an instrument. Those are a
  `value` length, the `external` flag (`data_body` until [data_body flag is external]), a field, a `method`, or an edge — never a class name.
- **One canonical spelling per concept.** Every `{node, name}` value is the single `term`
  type (+ a binding), never a bespoke class per vocabulary entry (no `species`,
  `categorical_observation`, …). One direction-suffix set, used consistently.
- A name that reads like a sentence fragment about *how it was made or stored* is a smell:
  the how is `method`/`app`/the `external` flag, the where is an edge.

### T12 — When a new `value` is warranted (the parsimony test).
A new composite is the **last resort**, warranted only when the value has a **new
measurement structure or a new quantity dimension** that no existing composite can carry.
Before minting one, exhaust the cheaper axes — a new composite is wrong if the difference
is any of:
1. **Same shape, different meaning** → keep the composite, change the **`variable`**
   (and/or `method`). *(species vs strain are both `term` assertions; two different
   scores are both `score` observations with different `variable`.)*
2. **A controlled term** → `term_*` + a **binding** to a value_set. Never a class per
   vocabulary entry. **A term is anything with a namespace and an id** (`CL:0000617`,
   `ENSEMBL:ENSMODG00000020019`); when none exists, mint one. **A value meaningful only
   LOCALLY is a `label`** — a term without a node (the cell `label.label`, its text alone; `label.value = {name}` in this text until
   [stale text batch of 2026-12-27], and `label.name` until [three renames finished], Jess Haley 2026-12-28): a source
   cell identifier, a cluster number, a run's condition name (team, 2026-09-24). The
   test: shared or compared across datasets → a term; confined to one source or run →
   a label. So a cluster can never pass as a cell type: one is a label, the other a term.
3. **Same quantity, different cardinality / storage / format** → same composite; use a
   length-N `value` (or its bodies). *(a temperature series is `temperature`.)*
4. **A role or relationship** → a typed **edge** (`directed_relation`, `*_id`), not a
   value. *(donor, target region, parent group.)*

Mint a composite **only when 1–4 all fail** — i.e. a genuinely new **dimensioned
quantity** (its own unit: `mass`, `charge`, `pressure`) or a genuinely new **structured
object** (several co-varying fields that form one unit: a tuning curve, a dose).

**Amendment (2026-10-21, `did_v2_method_plan.md`; signed by TEAM-SIGN-OFF [method] there,
"T12/T13 amended"): a stimulus given as a RECIPE is a method, not a composite.**
A grating, a bar, a sparse-noise frame or an odour pulse protocol is a `method` document:
a method `term` ("drifting sinusoidal grating") plus its `parameters` (orientation, spatial
frequency, temporal frequency, contrast, waveform ...). The kind of stimulus is vocabulary
(rule 2), never a class per generator — the deleted `visual_grating` was one, and it did
not generalise beyond visual neuroscience. A stimulus given as WHAT WAS DELIVERED (a
movie's frames, a current trace, a measured light intensity) uses the value for that
quantity under rule 3 (`current`, ...): a measured light intensity is an `irradiance`
(W/m²), and `intensity` stays dimensionless (Jess Haley, 2026-10-22 [irradiance]).
When several near-identical structures differ only by an independent variable or a fit
form, **prefer one parameterized composite** (a single `tuning_curve` whose independent
variable is a field/`variable`) over a family of look-alike composites — **unless** a
downstream contract requires the split (e.g. T10's "one calculator → one document type").
If you split for such a contract, **record the reason** next to the classes; an
unexplained look-alike family is a T12 violation to revisit.

### T13 — Name at the concept's altitude: snake_case, wrapper-free, honestly stanced.
T11 fixes the *grammar* of a name (which slots, what must not appear); T13 governs the
*words and case* you actually choose — for both **class/`value` names and field
names**. A good name lets a reader predict its content and scope **without a qualifier or
a footnote**.

- **Case.** Every name we author — classes, `value`s, fields — is **`snake_case`**,
  lowercase. The *only* verbatim-cased strings are **external identifiers carried as
  values**: ontology CURIEs (`obi:0000750`), openMINDS term-set names. PascalCase/camelCase
  in a document block is a migration smell (snake-case it) unless it is such an external id.
- **Booleans name the property, with no `is_`/`has_` prefix** (team, 2026-09-24). A
  boolean field is named for the property it asserts: `approximate`, `cyclic`, `blank`, `mock`, `modulated_response`, `redundant` — never
  `is_approximate`, `is_blank`. The type already says it is a yes/no; the prefix adds
  nothing a reader needs. This was already the practice in every field V_eta designed
  (the value cell's `approximate`, 54 uses; axes' `regular`, 4) and the `is_` names were
  did_v1 carry-overs. **The one exemption is a did_v1 SOURCE TOMBSTONE**, which must keep
  the v1 writer's spelling verbatim so a passthrough still validates (`israster`,
  `is_unsupervised`, `has_score`, `has_planar_contour`, `isspike`, `do_filter` stay as
  v1 wrote them). `time_reference.is_approximate` is not renamed because the signed time
  model already deletes it (`did_v2_time_reference_model_plan.md`, "both go").
- **Right altitude — the rescue-qualifier rule** (the `visual_grating` rule until the
  proposed amendment of 2026-10-21, which deleted that class: a stimulus recipe is a
  `method` document, T12). Pitch the name at the level a domain expert names the thing.
  Two failure modes, both detectable by their tell:
  - **Too generic → needs a rescue qualifier.** If a base name only becomes usable with a
    bolted-on `_<type>` (`stimulus_parameters_grating`, `stimulus_parameters_bar`), the
    base was under-specified. Name the concept directly: **`tuning_curve`**, not
    `stimulus_response_tuning_curve_data`. A `_<qualifier>` added to make a vague base
    specific is the signal you named the *container*, not the *content*. (The lesson the
    old example taught still stands; the grating itself is now a method term, not a name.)
  - **Too specific → near-duplicate fragmentation.** If you would mint a separate class per
    minor variant, lift to the shared concept and push the variant onto a `variable`/field
    (T12). "As simple as possible, but no simpler": the shortest name that stays
    unambiguous and does not over-claim scope.
- **Name the content, not the container.** Drop altitude-noise wrapper words —
  `parameters`, `data`, `info`, `struct`, `table`, `record`, `metadata`, `object`,
  `properties`. They describe the box, not what is in it (`stimulus_parameter_table`,
  `stimulus_response_scalar_parameters` are v1 smells). **The spine's `data` is not a
  wrapper** (#73 review item 65): it is the parent that declares a value's array
  shape (`dimensions`, `covariates`, `key_id`) for both `value` and `data_body`, so
  the word names what those classes hold. A field holds a **role** — name the
  role: v1's generic `parameters` split into **`conditions`** (one-value facts true of
  every value — the experimental conditions, on a statement or on one body, T6) and
  the settings of a **`method`** (the algorithm config on an interaction);
  a per-stimulus mean is `response_mean`, not `value`.
  **Amendment (2026-10-21, `did_v2_method_plan.md`; signed by TEAM-SIGN-OFF [method]): `parameters` is
  allowed in exactly ONE place, inside `method` (`method.parameters`), where its owner
  names it** — the same reason `method_parameters` was accepted as a field name: the word
  is not a bare container when the field beside it (`method.term`) says whose parameters
  they are. Anywhere else it is still the container smell.
- **Abbreviate only when the short form is the *more* recognizable one.** `id`, `url`,
  `daq` earn it — the expansion is rarely spoken and the short form is unambiguous. `app`
  does not: prefer the clear full word (`software`). Expand whenever the full word removes
  ambiguity — and note that a longer word is not automatically clearer: `application` is
  *worse* than both, because in a neuroscience corpus it collides with "applying" a
  stimulus or drug. Pick the term that is shortest **among those that are unambiguous**.
- **The stance word must be TRUE, not convenient.** The direction —
  `observation` (measured *from*), `manipulation` (done *to*), `assertion` (declared),
  `calculation` (computed) — carries meaning, so a wrong one lies. Choose the suffix that
  matches the actual epistemic act; likewise a field's noun must match its semantics.

**Litmus:** could a reader who does not know this project's history *predict what the doc
holds and guess it's not something adjacent*, from the name alone? If they'd need to open
it, or if the name only works once you append a qualifier, re-pitch it.

- **No untyped `{name, value}` bags inside a composite.** A composite's fields must be
  **typed and named for their content**. A generic `{name, value}` (or `{name, value, units}`)
  array names nothing, is not queryable, and is the *field-level* form of the container-word
  smell this tenet forbids at the class level. A per-stimulus mean is `response_mean`, not a
  `{name:"mean", value:…}` entry; fit coefficients are a named `coefficients` block, not a
  `parameters` bag. When a set of things varies, distinguish by a controlled **term + a typed
  slot** (T8/T12), never by an unordered kv-bag. *(This killed the `derived_summary` bag and
  the `model_fit.parameters`-as-bag draft.)*
- **Infra reach.** The grammar (T11 + T13) applies to **⑦ acquisition/infra plumbing too**
  (`daqreader`, `syncgraph`, ingested caches) — infra is **not exempt** from "name the content,
  no container/format/cardinality/subtype words." The *only* concession: when an infra class
  name mirrors an external writer's string (NDI), the rename is a **cross-repo lockstep** change
  batched with the owning repo — same bar, coordinated landing (this is R5). Mirroring an
  implementation is not a license to keep a smelly name.

### T14 — Structure is declared, not conventional.
A convention that lives in prose, in examples, or in code literals is not a convention —
it is drift waiting to happen. **Anything a consumer must know in order to read a value is
declared in the schema.** This is T8's *"hard-validated, not advisory"* applied one level
down: T8 governs the vocabulary a value may take, T14 governs the value's own shape.

- **One payload slot.** Every `value` composite exposes its payload at exactly one
  field: **the kind cell**, named for its value kind (`mass`, `ph`, `voltage`; the role field
  `value` until [a quantity cell is named for its kind], Jess Haley 2026-12-02; corrected by
  [stale text batch of 2026-12-27]). This is what makes T3's `direction × value` factoring mechanical
  — `voltage.volts` means the same thing in a `voltage` observation and a `voltage` calculation,
  so one query spans both. Descriptors needed to *interpret* the payload (unit, dimensions) ride
  **inside** the cell, beside the value — never hoisted alongside it. *(A `voltage` cell
  carries `source_unit` next to `source_numeric` (`source_value` until [one shape for
  measured numbers], Jess Haley 2026-11-17, `did_v2_numeric_shape_plan.md`); by the same rule an inline raster carries
  its `dimensions` and `covariates` next to its pixels. Exception, #73 item 15: the value's storage type is
  `data_type`, stated ONCE on the value (#73 item 60), and colour/channels are read off the channel
  dimension. There is no `image` class: a raster is a value of what its pixels measure, #73
  item 51.)*
- **The cell layout is declared inline.** A named composite type (`voltage`, `count`,
  `ontology_term`, …) declares its sub-fields in the schema — the canonical value plus
  lossless source provenance — so the validator, the query-path generator, the viewer and
  the docs all read one source of truth. **A type that is only an enum string is
  undeclared**, and its internals are then known solely to whoever wrote the migrator.
- **Every canonical slot names its complete unit** (`grams`, `liters`, `molar`,
  `grams_per_liter`, `grams_per_gram`), never a unit implied by the field it sits in, so a
  reader can see which slot a source unit converts into (#73 item 59). A dimensionless
  quantity's slot is named for the quantity (`ph.value.ph`, `count.value.count`,
  `score.value.score`), never `value` (#73 audit 2 D10).
- **Canonical units are PRACTICAL SI**: the unit the field's practitioners actually use, not
  the strict SI base unit — `grams` (not kilograms), `liters`, `celsius`, `mmhg`, `degrees`
  (not radians), `percent_relative_humidity`. A source in any other unit is converted into the
  canonical slot, and `source_numeric`/`source_unit` keep what was written. One quantity has one
  canonical slot, except where it has incommensurable forms (`concentration`: `molar`,
  `grams_per_liter`, …). *(Until 2026-10-03 this rule lived only in builder text and plan
  amendments: mass became grams on 2026-09-23 (#73), angles degrees in #73 review item 44,
  humidity percent on 2026-10-03. The list was `_DIM_CANON` in the deleted
`tools/build_v_eta.py`; since 2026-10-22 it is `tools/canonical_units.py`, with each
slot's registered unit term, checked by `tools/check_term_registry.py` R11, and every
entry's `unit` is a bound registered term (Jess Haley [units bound]).)*
- **One value-cell pattern** (#73 audit 2 D10, jess 2026-09-29; `tolerance` added by CHANGE 7,
  signed 2026-10-02). Every value cell is
  `{<canonical slot>, source_numeric, source_unit, approximate, tolerance}`, all but the
  canonical slot optional (a date's raw text is `source_text`, [three renames finished]). A cell drops `source_numeric`/`source_unit` only when no conversion to
  the canonical slot exists (a count). A date is written at the precision the source had,
  so its text carries its granularity (a declared `precision` field until [the date leaf
  becomes datetime], Jess Haley 2026-12-03, dropped it) — precision is
  granularity, `approximate` is certainty, and a date carries both. *`precision` belongs to
  calendar dates only (2026-10-20, the Haley tenet audit's T-7; Jess Haley agreed;
  signed by her 2026-10-21): an instant or a quantity written at a coarser granularity (a time to the
  minute) takes a `tolerance` that covers it.* **`tolerance {minus,
  plus}`** is the stated bound, both ≥ 0 in the canonical unit, the true value lying in
  [value − minus, value + plus]; asymmetric where the uncertainty is one-sided; a bound, not
  a statistic; absent means none stated, `{0, 0}` means exact as given. Every dimensioned cell
  carries it, as do count, score and date cells (CHANGE 7 amendment 1); covariates and
  conditions carry it too, on a numeric entry ("do not" until [one shape for measured
  numbers], `did_v2_numeric_shape_plan.md` section 6; corrected by [stale text batch of 2026-12-27]). A measured spread (a standard deviation) is another statistic, so it is
  an entry of the value's `statistics` (next bullet), never a tolerance.
- **Another reading is a position; another statistic is an entry of the value's `statistics`**
  (#73 audit 2 D3, refining item 15; amended by [a value carries its statistics], Jess Haley
  2026-12-27, `did_v2_go_forward_class_audit.md`: "another statistic is a field" until then).
  A further reading of the same quantity (another trial, another stimulus level) is a position
  along a dimension, never a covariate. What a value is when it summarises several measurements
  (a mean, a median, a maximum) is its `aggregate` term, part of the statement's key; absent, it
  is a single measurement. A statistic reported alongside it (a standard deviation, a standard
  error, a range, a sample size) is an entry of the value's `statistics`, in the shared entry
  shape with its own unit, one number per position of the value. A confidence interval is two
  entries, lower and upper confidence limit, with no pair entry ([a confidence interval is two
  entries], Jess Haley 2026-12-29). A test's result (a p-value) is not a statistic of one value
  but its own `calculation`. *Tuning curves aside:* a `tuning_curve` keeps its named `mean`,
  `standard_deviation`, `standard_error`, per-trial `individual` and control fields, sized by
  the same dimensions; they mean what `aggregate` and `statistics` entries mean.
- **Readings that differ only by a label are one statement** (Jess, 2026-10-19). Values
  with the same subject, variable, method, method parameters, inputs, conditions, dimensions
  and covariates, differing only in one categorical fact (which body part, channel, sensor,
  period), are one statement with a dimension for that fact and a categorical (`term`)
  covariate along it. A condition is a fact true of every
  value; it never tells apart sibling statements that would otherwise be identical. They
  stay separate only when something else differs: another statistic, other inputs, or
  dimensions whose covariates hold different positions. *(A worm's head, midpoint and tail
  speed are one [frame x body part] statement; its median speed during and after each
  encounter is one [encounter x encounter period] statement; its median speed before the
  first encounter has no encounter dimension, so it stays its own.)*
- **A covariate lists its positions, or takes them from ONE document** (2026-10-05). A
  covariate states its positions itself (`origin` + `spacing`, `numeric`, `count`, `term`,
  `text` or `logical`; `numeric` replaced `quantity` and `matrix`, [one shape for measured
  numbers]), or takes them from another `value` document through the
  **`key_id`** edge, chosen by the covariate's `key` (`document` until 2026-11-01,
  [covariate key]): position *k* is entry *k* of that
  document's value, which names it.
  A list several statements share is stated once and the others take positions from it -- a
  gene list (a standalone `term`), a cell list (a `label` calculation), a worm's encounter
  onsets (a `time` calculation). `key_id` mirrors `value_id` ("my value lives in that
  document" / "these positions live in that document") and points only at a `value`, never
  at a subject, an entity or a body. *(`key_labels_id` / `labels_from` until 2026-10-05; a
  key's `positions_from` until 2026-10-22.)*
- **Declaration is what makes a field queryable.** A value is indexable exactly to the
  depth its structure is declared; undeclared internals are an opaque blob no matter how
  well named. "Typed" must mean *machine-readable*, not *documented*.
- **Counting starts at 0, everywhere, and is declared once** (team, 2026-09-24). An index
  base is exactly the kind of fact a reader cannot recover from the numbers themselves, so
  V_eta has ONE rule rather than a per-field note:
  - **every index is 0-based**: a position along a dimension, a covariate's `along` entry,
    a row of a document named by a covariate's `key` (`document` until 2026-11-01,
    `positions_from` until 2026-10-22, `labels_from` until 2026-10-05), a chunk number,
    `item.value.item` (`timed_sequence.value.presentation_order` until 2026-10-04);
  - *[SUPERSEDED FOR EDGES by T15, 2026-09-25: edges are no longer numbered at all. A
    position into a multi-edge is still 0-based — `presentation_order` value *k* is the
    *k*-th `item_id` entry — which is the first bullet above, not this one.]*
    **every numbered edge family is numbered from 0**: `time_reference_0`,
    `derived_from_0`, `presented_id_0`, … — so a 0-based index names its edge directly
    (`presentation_order` value *k* → `presented_id_k`);
  - **every file-series member is numbered from 0**: `body_data_0`, `body_data_1`, ….
  A family is declared as a `name_#` template carrying `multiple`, and the two always go
  together. did_v1 numbered its edges from 1 (NDI's `add_dependency_value_n` appends
  `name_(n+1)`). Migrators READ that numbering and never re-emit it. The three v1
  tombstones that declare a family (`ensemble` `neuron_id_#`, `daqsystem`
  `daqmetadatareader_id_#`, `syncgraph` `syncrule_id_#`) describe v1 documents as written,
  and a `_#` template matches a member whatever its number, so they need no change. Where a v1 number carried
  meaning (an ensemble's `neuron_id_3` is its third column), the migrator restates it as
  data — the `order` field of its `member_of` relation (`sequence` until T20) — rather than trusting a name.

**The failure this names is not hypothetical.** The named types shipped for most of the
project as enum strings whose real layout lived in the meta-schema's prose and in
`struct('celsius', …)` literals inside migrators. The result: the validator could only
check `isstruct` inside a cell, and **26 of 35 `value` composites emitted no query
path at all** — no measured value in the corpus was indexable, silently, for as long as
the convention went unwritten. Two composites (`image`, `contrast_sensitivity`) had also
drifted off the one-payload-slot rule for exactly the same reason: nothing checked it.

**Litmus:** could a consumer that has never read our migrator code — a validator, an
indexer, a third-party reader — get the value out and know what it means, from the schema
alone? If it needs prose, an example, or our source, the structure is not declared.

**Missing is not a value** (2026-10-20, the Haley tenet audit's T-5; Jess Haley
agreed; signed by her 2026-10-21). A value that was not measured is **absent**, never a number:
- **not attempted** (not filmed, not seeded, nothing taken): **no statement**;
- **attempted, not obtained**: in an array, NaN (or the body's `fill_value`) at that
  position, integer slots included: an integer slot holds a whole number or a literal NaN
  (Jess Haley, 2026-10-22 [missing integers]); a categorical value takes the term **Cannot Be Determined** (NCIT:C179711);
  either way the reason is in `notes`;
- **a measured or designed zero is zero**;
- **no transform turns a missing value into a number**: a floor, a default or a `max()`
  applies to measured values only. (The Haley import keeps a NaN density estimate NaN where
  the lab's `max(x, 0.01)` makes it 0.01, decision #99; the same rule as "no times, no time
  reference" in the time plan.)
- **a missing required field passes only in a migration run** (*amended 2026-12-27*, Jess
  Haley, `did_v2_go_forward_class_audit.md` [pyramid mean levels may round]): the gap route ([gap
  accepted when the report lists it]: a migrated document may lack a required field only
  when its run's migration report lists that document and field with a reason) is for
  migration runs only. A writer refuses a missing value.

**A correction is named and travels with the value** (2026-10-20, T-6; Jess Haley
agreed; signed by her 2026-10-21). An import that corrects its source states each correction once,
outside the code (the Haley import's spec `corrections`): what, where, the value written
(`was`), the value used and why. It is **applied only while the source still reads `was`**
(a source fixed upstream is not corrected twice) and **reported** by the run, and the
document carries it in `notes` in one form: "Corrected from <was>: <reason> (correction
<key>)". **`source_numeric` is not the place**: it is the source's own representation of the
value USED (its unit, its spelling), so putting the rejected value there would make one slot
mean both "the same quantity, as written" and "a different value, refused". **When the
evidence allows two readings, store the one that claims less** (fewer entities, wider
bounds, no link) and note the other.

**A time with no anchor of its own counts from its time reference** (2026-10-20,
the Haley document audit's D-2; Jess Haley agreed; signed by her 2026-10-21). A time value or time covariate
with no anchor of its own counts from the start of its statement's time reference.

### T15 — An edge is a noun ending `_id`; a repeated edge repeats that one name.
*(Decided in the #73 review, 2026-09-25. Supersedes T14's numbered-edge-family bullet and the
`_#` template. BUILT schema-side the same day (in `tools/build_v_eta.py`, deleted 2026-10-21;
the JSON is the source now and `tools/validate_v_eta.py` R6 checks edge names): every
V_eta edge carries its T15 name. Repeated names cannot be STORED until DID-matlab's work in
"What it costs" lands.)*

- **Every edge name is a noun ending `_id`.** No verbs, no prepositions, no bare role words:
  `owner` → `owner_id`, `relative_to` → `referent_id`, `derived_from_#` → `input_id`.
- **Name it for its target class when the edge just means "which X"** (`subject_id`,
  `software_id`, `epoch_id`). **Name it for its role when the target is generic or the role is
  not the target's name** (`instrument_id` → an entity, `value_id` → a data type,
  `parent_id`/`child_id`).
- **A name's meaning is fixed by its class, and stays within one sense across classes.**
  `input_id` is "what goes in" on a calculation (its sources) and on a clock alignment (the
  timeline fed to the polynomial); `parent_id` is the upper end of a typed relation on
  `directed_relation` and the protocol a variant came from on `method` (`method_parameters`
  until 2026-10-21). A reader who
  needs the exact meaning reads the class — the name never has to carry it alone.
- **A repeated edge repeats its name; it is never numbered.** A calculation with three inputs
  carries three `input_id` entries, with one input it carries one, and it is never
  `input_id_0`. Repetition is declared on the edge (`multiple`, `min_count`, `max_count`), not
  signalled by the name, so the spelling never depends on how many there are, and "what was
  derived from X" is one exact name, never a pattern over `name_*`.
- **Order is declared, not assumed.** Every repeated edge states **`ordered`**. `ordered: true`
  means position is data (0-based, T14): `item.item_id` (the playlist indexes it),
  `key_id` (a covariate's `key` names an entry by position; `document` until 2026-11-01;
  `key_labels_id` /
  `labels_from` until 2026-10-05), and
  `clock_alignment_policy.clock_alignment_configuration_id` (NDI keeps the cheapest rule and
  breaks ties by rule order — `syncgraph.m`, `if c<lowcost`; the class is retiring, [clock
  alignment setup is statements about the rigs], 2026-12-10). `ordered: false` means the
  entries are a set and their order must not be read.
- **An ordered repeated edge lists a document's OWN inputs** (Jess Haley, 2026-10-22
  [ordered inputs]): a formulation's or a dose's ingredients, a calculation's inputs, a
  policy's rules. They are ordered when a position pairs an edge with a value entry
  (`ingredient_id` with `value.ingredients`) or is an algorithm's order. A set referred to
  as a unit by several documents is a group entity instead (T20).
- **Why not `_k`.** A counter in a name hides a value in an identifier — a relational
  "repeating group" (`item1`, `item2`, …), which first normal form exists to remove — and it is
  structure carried by convention, which T14 forbids. Every established model repeats one
  name instead: a PROV activity has several `used` statements, FHIR elements repeat, a
  relational link table carries one row per edge plus a position column where order matters.
  did_v1's `_1`, `_2`, … came from a storage limit (a document's edge names had to be unique),
  not from a modelling choice.
- **v1 is untouched.** did_v1 tombstones keep their v1 spelling (`neuron_id_#`,
  `daqmetadatareader_id_#`, `syncrule_id_#`) because they describe documents as written;
  migrators read v1 numbering and never emit it.

**What it costs.** DID-matlab's `depends_on` table is keyed `(doc_id, name)`
(`+did2/+database/sqlitedb.m`), so a name cannot repeat today. It becomes
`(doc_id, name, position)`; `add_dependency_value_n` stops appending `_<n>` and
`dependency_value_n` returns every entry of a name in order; every reader that builds
`name_1`, `name_2`, … by hand asks for the list instead. These are the same call sites the
0-based renumbering already touches.

**Litmus:** could you write this edge's name without knowing how many there are, and could
you tell what it points at from the name plus its class alone?

**A clock alignment is a relation with four named edges** (Jess Haley, 2026-10-22 [rules and
clock_alignment tenet]). `clock_alignment` is a relation leaf (T3: `relation` + `polynomial`)
whose ends are not `child_id` / `parent_id` or `entity_id`: `input_id` (the timeline it maps
from) and `output_id` (the timeline it maps to), both `time_reference`s since [clock alignment maps two times] (Jess Haley 2026-12-02), named apart
because the mapping is directed; `clock_alignment_configuration_id` (the rule that produced
it); and `clock_alignment_policy_id` (the policy it belongs to). Its `relation` is bound to
the `clock_alignment` rows of the binding registry and passes nothing (T17).
*(Retiring, Jess Haley 2026-12-10 [clock alignment setup is statements about the rigs],
`did_v2_go_forward_class_audit.md`: which rigs' clocks are aligned, and by what technique
and settings, become statements about the rig `device` entities, and `clock_alignment_configuration` and
`clock_alignment_policy` retire with their class-string software entities, so
`clock_alignment` keeps `input_id` and `output_id` and loses the two edges that named the
rule and the policy. `clock_alignment` stays the fact of an alignment. The exact mapping is
brought to the team before it is built; until then the classes and both edges are still in
the schema. The four-edge text above is kept as the 2026-10-22 record. Built since: neither class is in
the schema, and `clock_alignment` has three edges, `input_id`, `output_id` and
`device_alignment_id` (the "temporally aligned with" relation between the two devices, which
replaces the rule and policy edges: [clock alignment edge names], Jess Haley 2026-12-11);
noted by [stale text batch of 2026-12-27].)*

**The vocabulary** (every V_eta edge on a persist or V_eta-designed class; v1 tombstones
excluded). 14 names were unchanged by T15: `subject_id`, `software_id`, `epoch_id`,
`strain_id`, `acquisition_system_id`, `method_parameters_id`, `coordinate_system_id`,
`epoch_file_pattern_id`, `clock_alignment_configuration_id`, `clock_alignment_policy_id`,
`instrument_id`, `value_id`, `reader_id`, `filter_id`. Later changes (corrected by #73 audit 2,
2026-09-29): `session_id` was dropped by #73 item 57; `acquisition_metadata_reader_id` became
`epoch_parameter_reader_id` (item 65); item 53 removed `runtime_environment_id` and added
`interpreter_id` and `operating_system_id` → `software`; item 59 added `ingredient_id`
(repeated, **ordered**), `formulation_id`, `product_id` and `vendor_id`; audit 2 D9 added
`strain.product_id`; 2026-10-21 [dose per ingredient] added `dose.ingredient_id` (repeated,
**ordered**, paired with `value.ingredients` like the formulation's). Later changes (2026-11-10, tenet audit, did-schema #309; Jess Haley [T15 inventory corrected], `did_v2_go_forward_class_audit.md`): `session_id` returned as a required edge on `base` on 2026-10-20 (`did_v2_relation_inheritance_plan.md`, "`session_id` is an edge"; T17), so every document carried it until [session membership is stated, not stored] (2026-11-30) removed it (see T21); `subject_id` and `strain_id` went with the 2026-10-08 entity merge (T1: a statement points at its entity by `entity_id`; strain is an `instance_of` relation); `method_parameters_id` went when `method_parameters` became `method` (2026-10-21); `filter_id` went when `frequency_filter` was deleted (`did_v2_frequency_filter_model_plan.md` [filters are methods]); `vendor_id` became the relation `sold_by` (`did_v2_entity_composition_plan.md`). None of these five is an edge of a persist class today. Later changes (2026-12-11, Jess Haley [tenets T21 and T22], `did_v2_go_forward_class_audit.md`): `session_id` is not an edge of any v2 class: [session membership is stated, not stored] (2026-11-30) removed it, and a document's sessions are stated as T21 says. The DAQ edges of `acquisition_configuration` (`reader_id`, `epoch_file_pattern_id`, `epoch_parameter_reader_id`) and the clock edges `clock_alignment_configuration_id` and `clock_alignment_policy_id` are **retiring**: [DAQ setup is statements about the rig] (2026-12-10) retires `acquisition_configuration`, `acquisition_reader`, `epoch_file_pattern` and `epoch_parameter_reader` and their class-string software entities, and [clock alignment setup is statements about the rigs] (2026-12-10) retires `clock_alignment_configuration` and `clock_alignment_policy`, each stated instead as facts about the rig `device` entity (T22). Both mappings are brought to the team before they are built, so the classes and edges are still in the schema until then. `ingestion_manifest.epoch_file_pattern_id` holds the v1 `filenavigator` id, which [DAQ setup is statements about the rig] gives to the assertion that replaces the file pattern; that edge's new target is part of the same mapping. `time_reference_id` is **optional** on `interaction`: an interaction has a time, shared by that edge or inline, and the time names its frame (rules `interaction_has_time`, `time_shared_or_inline`; [an interaction's time is shared or inline, and names its frame], 2026-12-10, which undid the required edge of [session membership is stated, not stored]).

| class | today | T15 | repeats | ordered |
|---|---|---|:-:|:-:|
| `data_body` | `owner` | `owner_id` | | |
| `directed_relation` | `parent`, `child` | `parent_id`, `child_id` | | |
| `relative_time_reference` | `relative_to` | `referent_id` | | |
| `coordinate_system` | `relative_to` | `referent_id` | | |
| `clock_alignment` | `from_reference`, `to_reference` | `input_id`, `output_id` (its `clock_alignment_configuration_id` and `clock_alignment_policy_id` are retiring, [clock alignment setup is statements about the rigs], 2026-12-10) | | |
| `method` (`method_parameters` until 2026-10-21) | `derived_from_id` | `parent_id` | | |
| ~~`control_designation`~~ | `timed_sequence_id` | *(class deleted, #73 item 67)* | | |
| `calculation` | `derived_from_#` | `input_id` | yes | no |
| ~~`control_designation`~~ | `derived_from_#` | *(class deleted, #73 item 67)* | yes | no |
| `interaction`, `directed_relation` (and `epoch`, now the entity type "recording epoch", EMPTY:0000383) | `time_reference_#` | `time_reference_id` (optional on `interaction`: its time is shared by this edge or inline, and names its frame, [an interaction's time is shared or inline, and names its frame], 2026-12-10) | yes | no |
| `undirected_relation` | `entities_#` | `relatum_id` (`entity_id` until 2026-11-01, `did_v2_go_forward_class_audit.md` [undirected ends are relata]) | yes (exactly 2) | no |
| `item` (`timed_sequence` until 2026-10-04) | `presented_id_#` | `item_id` | yes | **yes** |
| `data` (items 60, 65; was `statement`, `data_body`) | `axis_labels_#` | `key_id` (`key_labels_id` until 2026-10-05) | yes | **yes** |
| ~~`strain`~~ | `background_strain_#` | *(no edge: a strain is an entity since 2026-10-08 and its pedigree a `derived_from` relation)* | | |
| `clock_alignment_configuration` (also `interaction`, item 56; the class is retiring, [clock alignment setup is statements about the rigs], 2026-12-10) | `acquisition_channels_#` | `acquisition_channels_id` (on `clock_alignment_configuration` until 2026-10-29: it now links its rigs by `from_acquisition_system_id` / `to_acquisition_system_id`, `did_v2_go_forward_class_audit.md` [sync configuration links its rigs]; on `interaction` until 2026-11-01, when [probe wiring is a relation] retired `acquisition_channels`: a recording names its rig by `acquisition_system_id`) | yes (0 or 2) | no |
| `acquisition_system` (`acquisition_configuration` today; retiring, [DAQ setup is statements about the rig], 2026-12-10) | `acquisition_metadata_reader_#` | `epoch_parameter_reader_id` (item 65; retiring with its class) | yes | no |
| `clock_alignment_policy` (retiring, [clock alignment setup is statements about the rigs], 2026-12-10) | `clock_alignment_configuration_#` | `clock_alignment_configuration_id` | yes | **yes** |
| `interaction_purpose` | `interaction_id_#` | `interaction_id` | yes | no |

`referent_id` is the time plan's and NDI's own word for this edge (`ndi.time.timereference`
is `(referent, clocktype, epoch, time)`): the document whose timeline — or, for a coordinate
system, whose space — the values are measured in. The zero point on it is a separate thing
(`clock` for time, `reference_point` for space, `origin` until 2026-10-22). `anchor_id` was rejected because "anchor" already
names the time-reference document itself (T6); `origin_id` because `origin` already names the
zero point.


### T16 — `variable` names a property, `value` its state, `method` how it was done: the statement reads as one sentence.
*(Written 2026-10-03 at Jess Haley's request, from the review of the Haley import's stage 8
manipulations, NDI-matlab `src/ndi/+ndi/+setup/+conv/+haley/import_V2_decisions.md` #58. It
sharpens T2's "`variable` (what) / `value` / `method` (the verb)" and T7's "`method` = verb",
which said what each field is but not how to tell them apart when a case is borderline.)*

Every statement must read as one sentence:

> the subject's **`variable`** was *[asserted / observed / set / computed]* as **`value`**, by **`method`**

- **`variable` names a property of the subject, never the act.** A noun phrase that could be
  observed as well as set: `ambient temperature`, `location`, `food availability`, `species`.
  A manipulation and an observation of the same property share one variable, so one query
  finds both (T2). `plate transfer` or `food deprivation` as a variable names the act and
  fails the sentence ("the cohort's plate transfer was set to assay plate").
  *Two clarifications (2026-10-20, the Haley tenet audit's T-11; Jess Haley agreed;
  signed by her 2026-10-21).* **An activity may be the variable when a `logical` value says whether it
  happened to the subject**: "the plate's video recording: false" is a fact about the
  plate's history, and the act, when it is done, is still the `method` of the statement it
  produced. **A variable never names how the value is stored**: a mask's pixels say where a
  region is, so its variable is the region (`Imaging Region of Interest`), not `binary
  mask`, which is the encoding the schema already declares (`label`, `bool`; T14).
- **`value` is the property's state**, typed by the leaf's data type (T3): a temperature, an
  amount, a term. It never names the act either.
- **A yes/no property takes a `logical` value; a property with named states takes a term.**
  When the only answers are true and false, with no third state and no name of its own for
  either, the value is `logical` and nothing is minted for it: the plate's `inclusion in
  analysis` is `false`, not the term "excluded". When the states have names in a vocabulary,
  even if a dataset uses only one or two of them, the value is a term, so other datasets'
  states sit under the same variable: `food availability` is `fasting` (ZECO also has limited,
  unlimited and increased food availability), not `fasting` = `true`.
  *(Added 2026-10-19 at Jess Haley's request, from the Haley import's term pass.)*
- **Only the exception is asserted.** A `logical` statement is written where it says
  something: the 8 excluded plates carry `inclusion in analysis` = `false`, and the included
  plates carry nothing. A query for exclusions looks for `false`.
- **A summary of a general quantity is stated as that quantity, not as a term of its
  own.** "Median speed on patch" is `speed`, with the statistic as its `method` (`median`).
  The stretch it summarises -- a body part, an encounter period, a time window -- is a
  dimension, with a covariate naming each stretch, when sibling values differ only there (T14), and a condition when the statement stands
  alone. A window is two numbers from an anchor: `analysis window start` and `analysis
  window end` as quantity conditions, with the anchor as a `reference time point`
  condition. A rule that is not a named statistic (a peak found by a lab's procedure) is a
  method term of its own. A measure gets its own variable only when it cannot be split
  this way (`time to slow down`), and the source's own name for it goes in `notes`.
  *(Added 2026-10-19 at Jess Haley's request, from the Haley import's term pass: the four
  v1 encounter terms that each combined a quantity, a statistic and a window were
  obsoleted for this.)*
- **`method` is how it was done — the technique — and is recorded only when it adds
  something** the variable and value do not already say, and only when it is known. "Heating"
  or "cooling" on a move into a 4 °C cold room adds nothing; `refrigeration`, `incubation` and
  `ambient exposure` do: the last two can both be 20 °C, and the method is what tells a
  controlled incubator from the open bench. An unknown method is absent, never a generic word
  (`transfer`, `manipulation`) that restates the statement's direction.
- **The device or place that did it is the instrument** (`instrument_id`, T7) once it is a
  subject; until then the method names the technique alone.
- **Fallback, only when no lasting property changed** (a sham surgery, an anaesthesia):
  `variable` is `procedure` and the value names the procedure. A procedure that did change
  something is stated as that change, with the procedure in `method`.
- **An assertion has no `method`** (T2): "the cohort's species is *C. elegans*".

**Worked example** (the Haley import's stage 8; terms are names until the ontology lookup):

| manipulation | direction + value kind | method | variable | value |
|---|---|---|---|---|
| pour a plate | `manipulation` + `dose` | pouring | NGM agar | 25 mL (+ `formulation_id`) |
| seed a patch | `manipulation` + `dose` | seeding | the strain (OP50) | 0.5 µL (+ `formulation_id`) |
| into the cold room | `manipulation` + `temperature` | refrigeration | ambient temperature | 4 °C |
| onto the bench | `manipulation` + `temperature` | ambient exposure | ambient temperature | 20 °C |
| into the incubator | `manipulation` + `temperature` | incubation | ambient temperature | 20 °C |
| move worms to a plate | `manipulation` + `term` | worm picking / agar plug transfer / eyelash picking | location | assay plate |
| take food away | `manipulation` + `term` | — | food availability | fasting |
| exclude a plate from analysis | assertion + `logical` | — | inclusion in analysis | `false` |
| a plate never filmed | assertion + `logical` | — | video recording | `false` |

The transfer's value is the KIND of plate; the plate itself is the parent of the
`located in` (`contained_in`) relation stated at the same time (T4; [vocabulary nodes] (Jess Haley 2026-10-22, `did_v2_relation_inheritance_plan.md`)). A `term` manipulation therefore needs
its `variable` (the key its value is bound by, T8) and its `value` (`mustBeNonEmpty`); its
`method` only when the rule above admits one.

### T17 — A statement describes only its subject; the graph decides what else it holds of, and what is context.
*(Written 2026-10-08 at Jess Haley's request, from the question of whom a Haley video is about:
the video shows the assay plate, its patches and the worms on it. It states how a statement
reaches subjects other than its own, which the object layer (NDI-matlab `ndi.subject`)
had been doing by rules no tenet named.)*

**The subject is the finest subject that covers everything the value describes**
(`statement.entity_id`). A video of an assay plate shows the plate, its patches and
the worms, so its subject is the plate, not the cohort. **Each fact is stated once**: a second
statement putting the same value on another subject (one per subject, sharing it through
`value_id`) restates what the graph already says and can come to disagree with it. Sharing a
value through `value_id` is for a value that really does describe each subject on its own.

**Amendment (2026-10-21, Jess Haley's request from the stimulus-presentation fold; signed by
TEAM-SIGN-OFF [tenet amendments 2026-10-21], below): one event given to several subjects is ONE statement on their group, marked
`distributive`, never N copies.** A stimulus shown to two animals recorded together, a drug
bath given to a set of slices, a treatment given to a cage: the statement's subject is the
group (`member of` (`member_of`), which passes `distributive`; [vocabulary nodes] (Jess Haley 2026-10-22, `did_v2_relation_inheritance_plan.md`)), and the statement carries
`distributive: true`, so it is true of each member through the graph. N statements, one per
member, state one event N times and can come to disagree. The group is a **standing** group
(the animals recorded together in a session, the worms of a cohort), reused by every
statement about it; it is never minted per statement, which would replace N copies of the
statement with N near-identical groups. A statement about a single subject still names that
subject directly.

A statement then reaches other subjects only along the graph (T4), and never upward (from a
member to its group, a part to its whole, or contents to their container). **What passes
along a relation is declared by the relation, not by this tenet's prose:** every row of
`binding_registry_meta.json` `relation_bindings` carries `passes`, one of four values, and a
row without one stops the build (2026-10-20, `did_v2_relation_inheritance_plan.md`;
until then the paths were named here and hard-coded in the reader, and one of them misfired):

| `passes` | what reaches | how it reads | rows today |
|---|---|---|---|
| `distributive` | a statement marked `distributive` (and a `distributive` relation) on a group | **true of each member**: the cohort's strain is each worm's strain | `member of` (`member_of`) |
| `assertions` | an **assertion** about the parent | **true of the child**: an animal's assertions hold of its slices. Interactions do not pass: a reading of the whole is not a reading of each part | `part of` (`part_of`), `derives from part of` (`sample_of`) (aliquots and passages included since 2026-10-22, [vocabulary nodes] K5), `instance of` (`instance_of`) |
| `context` | an **interaction** (observation, manipulation, calculation) on the container whose time overlaps the stay | **context, never fact**: the plate's 22 °C, its videos, its incubator period are what the worm was *in*, not properties *of* the worm | `located in` (`contained_in`) |
| `nothing` | nothing | the relation is a fact about the two, not a channel | every other row, among them `isPartOf` (`included_in`) |

**`part of` is physical, or a program's component; records use `isPartOf`.** `part of`
relates a portion of a physical thing to the thing (organism, culture, tissue, cell, group,
device, material), or a software component to its program ([software components are named
as their repo calls them], Jess Haley 2026-12-11; corrected by [stale text batch of 2026-12-27]).
A session or a study is filed under a study or a dataset by `isPartOf`
(`schema:isPartOf`), which passes nothing: a study does not take its dataset's short name,
version or licence. (The study plan of 2026-09-30 had widened `part of` to records, so
every study and session read the dataset's assertions as its own.)
**Choosing a relation is choosing what passes along it**: check that every assertion that
would reach the child is true of it, or pick another relation.

**An assertion about a container stays on the container** (2026-10-20, the
Haley tenet audit's T-3; Jess Haley agreed; signed by her 2026-10-21). A plate excluded from analysis
(`inclusion in analysis` = false) does not make its worms excluded: `located in` passes
interactions as context, never assertions, and stating the exclusion again on each worm,
track or encounter would state one fact many times. An analysis that drops whatever was on
an excluded plate asks the containers, and a reader offers that as one call rather than a
hand-written walk.

Containment carries context, so a reader keeps it apart:
- **Only while contained.** A container's interaction reaches its contents only when its time
  overlaps the `located in` relation's time. An assertion has no time and never passes.
- **Undecidable means excluded.** A stay or a statement whose overlap cannot be decided (no
  time, an anchor that does not resolve) does not pass, and is counted.
  *Amended 2026-12-27* (Jess Haley, `did_v2_go_forward_class_audit.md` [an open stay passes context];
  until then "a stay with no end ... does not pass" and "it is never assumed open-ended"):
  a stay with a start and no end yet passes context up to the time it is read, flagged
  open; recording its end makes it an ordinary closed stay.
- **Separate from what is true.** A reader returns context only when asked (NDI-matlab:
  `'context', true`, default false) and marks each statement with how it was reached, so a
  search for subjects with a temperature reading still means subjects that were measured.
  `distributive` and `assertions` inheritance is truth about the subject and is on by
  default (`'inherited'`).

The reverse question, what was stated of anything inside a container, is a walk the reader
asks for explicitly (the container's descendants, then their statements), never inheritance.

**A fourth path, from a type to its instances** (2026-10-08, signed the same day,
`did_v2_entity_composition_plan.md` sec. 5): `instance of` (`instance_of`; a worm of a strain, a unit of a
product). What is **asserted** of the strain or the product is **true of each instance**: N2's
genotype is each N2 worm's genotype. Its row passes `assertions`: interactions do not pass
(a reading of one bottle of a product is not a reading of every bottle), and never upward.

### T18 — `same_as` joins two records of one thing; it never joins two things of one kind.
*(Written 2026-10-14 at Jess Haley's request and signed 2026-10-19,
`did_v2_duplicate_entities_plan.md`: a session made on its own joins a dataset and brings its
own entity for something the dataset already records, its own N2 strain, its own record of a
person, its own record of the microscope.)*

Two entity documents are `sameAs` (`same_as`; an `undirected_relation`, member types `entity`) only when
they describe the very same thing: the same strain, the same person, the same physical
instrument, the same animal. Two different things that are alike are not the same thing, and
are never `sameAs`:

- **a second instance of a kind is its own entity, `instance_of` the kind** (T17's fourth
  path): a second microscope of one model is `instance_of` the same `product`; a second N2
  worm is `instance_of` the same strain. They share the kind through that relation and need
  nothing between them;
- **two records of the KIND itself are the duplicate**: two N2 strain entities are one strain,
  so they are `sameAs`.

**It is written only on evidence that names the thing itself**, and the identifier must sit
on the entity it identifies:

| evidence | names | joins |
|---|---|---|
| the same identifier CURIE (`wormbase:WBStrain00000001`, `orcid:…`, `rrid:…`) on two entities of the same type | that strain, person or resource | the two entities |
| the same serial number (and manufacturer) on two devices | one instrument | the two devices |
| the same catalog / model number on two products | one product | the two products |

Never on a shared kind (two devices of one model are two instruments until something names
each one) and never on a shared name alone (two entities called "N2" with no identifier may be
two stocks: they are listed for a person to confirm, and the confirmation writes the
`sameAs`). A model number recorded on a device would make every device of that model look
like one, which is why it belongs on the `product`. **A device's serial number is an
assertion** about the device, variable IAO:0000131 serial number, with a text value; its
manufacturer is reached through `instance_of` the product and the product's `has_supplier` (`sold_by`)
(Jess Haley, 2026-10-22 [serial number]).

**Stored in the dataset, and no id is deleted or rewritten to join them.** That two sessions'
records are one thing is a fact about the dataset that holds both, so the relation lives in the
dataset's database, beside the `isPartOf` relations that make a session a member; a linked
session's folder is not written to. Both documents stay, with their ids, so every reference to
either still resolves, and the join is undone by deleting the relation.

**A reader treats a `sameAs` group as one entity:** a search finding either record finds the
group's instances; what is asserted of either record holds of the group (and, through
`instance_of`, of each instance). Where the records disagree on a value, the reader reports the
disagreement and does not pick one. A physical merge (keep one record, repoint every edge at
it) is not decided; if ever wanted, it must leave a redirect from each removed id.

### T19 — A term is as general as its meaning allows; the document carries the rest.
*(Written 2026-10-20 at Jess Haley's request, from the Haley import's term review: `head` from
UBERON or WBbt, labels that began "C. elegans behavioral assay:", and STATO's *average value*
for a mean. Signed 2026-10-20 by TEAM-SIGN-OFF [term registry], `did_v2_term_registry_plan.md`,
which names "tenet T19"; this line claimed otherwise until 2026-10-22.)*

T13 sets the altitude of the names we author; T19 sets it for the ontology terms we choose.
**Choose the most general term that means exactly what is stated, and name nothing in it that
the document states elsewhere.**

- **Look in this order, and stop at the first that has the meaning** (Jess Haley,
  2026-10-20):
  1. **a term already used in another NDI dataset** (the term registry): the next dataset's
     mean is the registered `mean`, not another ontology's *average value*, because two terms
     for one meaning split the data as surely as two ontologies do;
  2. **a term in an existing ontology**, chosen by the rules below;
  3. **only when no term exists, a new one minted in our own ontology (EMPTY)**.

  A term reached at step 2 or 3 is registered before it is used, so the next dataset finds
  it at step 1.
- **Relation names, entity types and channel types are terms like any other** (Jess Haley,
  2026-10-22 [vocabulary nodes]): each has an ontology node, chosen in this same order and
  registered, and code matches a relation, an entity type or a channel type by its node.
- **Same meaning: the general ontology.** When a general ontology (UBERON, NCIT, OBI, STATO,
  OM, PATO) has a term with the same meaning as a species- or domain-specific one (WBbt, ZFA,
  FMA), use the general term. The species is the subject's (T17), so the specific term adds
  nothing true and splits the same data across vocabularies: `head` is UBERON:0000033, not
  WBbt:0005739.
- **Different meaning: the specific term.** When only a specific ontology has the meaning, use
  it rather than stretch a general one: `L4 larva` is WBls:0000038, because no general term
  means the fourth larval stage of a nematode.
- **Never narrower than true, never broader.** A term claims neither more nor less than the
  value supports: NCIT *Buffer* is too broad for a potassium phosphate buffer, and WBbt
  *midbody* (a region) is not the point halfway along the body. When nothing fits, mint the
  term in our own ontology (EMPTY) at the right level rather than borrow one at the wrong
  level.
- **A term we mint names nothing the document already carries.** Its label and definition
  leave out the subject, species, place or partner that the statement's entity, covariates,
  relations or edges already state: `arena mask`, not `C. elegans behavioral assay: arena
  mask`; "the subjects", not "the animals" or "C. elegans". A qualifier stays when it says
  something nothing else does (`seeding volume`: what was done).
  *Clarified 2026-10-20 (Jess Haley; signed by her 2026-10-21):* this holds for a term whose
  meaning is general. **A term's name matches the specificity of its definition**: when the
  meaning genuinely depends on a species, a lab's model or a protocol, the name says so,
  because a general name over a narrow definition would invite reuse it cannot bear. Prefer
  the general meaning where one exists, and keep the narrow parts (thresholds, models) as
  method parameters: the Haley encounter types are defined as behavioural categories ("patch
  sampling encounter"), and the posterior thresholds that assign them are the
  classification's parameters, not part of each term.
- **A condition's or parameter's term is complete on its own.** Conditions and method
  parameters are a flat list of independent facts. A qualifier that only makes sense attached
  to another entry belongs inside that entry's term, not beside it: `reference point` =
  `nearest bacterial patch edge`, not `reference point` = `edge` plus `reference region` =
  `bacterial patch`, because nothing in the document says the second qualifies the first
  (T14). What generalises is the frame (`distance`, `reference point`); a landmark is specific
  by nature.

**A planned value is said by its term, and a condition carries no qualifiers**
(2026-10-20, the Haley tenet audit's T-9; Jess Haley agreed; signed by her 2026-10-21). A
condition, a method parameter and a method are each one term that says everything it
means: no `basis` field, no anchor shared between conditions, no qualifier on an entry.
So a value that was **planned** rather than measured is named so by its term ("target
seeding OD600", EMPTY:0000105, under MCO's OD600) **only where the data also holds a
measured form of that quantity** (the measured OD600 of the seeding stock); a quantity only
ever planned (a patch volume of 0.5 µL) keeps its plain term. A statement's OWN value that
was planned keeps the ordinary condition `value basis` = target (a statement has one value,
so the condition is not ambiguous), and its variable stays general (`diameter`).

---

### T20 — A set referred to as a unit is a group entity.
*(Proposed 2026-10-21 at Jess Haley's request; signed by TEAM-SIGN-OFF [tenet T20, group
entities], below. Three decisions that day — the
stimulus cohort, the T17 standing-group amendment and the software pipeline of NDI-matlab
#820 — each had to argue from first principles when a set becomes a group. T1 says
group-ness comes from incoming `member_of` edges and T5 when a child is `member_of`; neither
says when to make the group.)*

- **When.** When the same set of entities is referred to together — as the subject,
  instrument or software of statements, or as an end of a relation — the set is ONE entity
  of `type` group, with its finer kind as a term (cohort, ensemble, software pipeline,
  electrode array, …), and each member is linked to it by `member_of`. Statements point at
  the group once; they never list its members. A pipeline group's members may be `method`
  documents as well as entities: a method with more than one step is a pipeline group whose
  member methods carry their order on `member_of` (Jess Haley, 2026-12-01 [multi-step methods
  are pipelines]; wording, 2026-12-11 [pipeline wording]).
- **Standing, not per statement.** A group exists apart from the statements that use it and
  is reused by all of them; it is never minted per statement (T17).
- **Order lives on the membership.** When members have an order (a pipeline's steps, an
  array's channel order), each `member_of` relation carries the member's position in
  `directed_relation.order`, the field author order already uses (named `sequence` until
  the rename that ships with the pipeline work; Jess Haley, 2026-10-21). Order is never
  encoded in ids, in edge-family numbering, or as a list of ids on the referencing
  statement. An unordered group (a cohort) leaves `order` empty.
- **What a group's statements mean for its members** is decided by the statement
  (`distributive`, T17), never by the group.
- **Boundary.** A sequence that IS the data — the order stimuli were shown, an `item` — is
  a value, not a group. Make a group only when the set is a thing reused as a unit. A
  document's own list of inputs (a formulation's or a dose's ingredients, a calculation's
  inputs, a policy's rules) is not a group either: those are repeated edges under T15,
  ordered when a position pairs an edge with a value entry or is an algorithm's order
  (Jess Haley, 2026-10-22 [ordered inputs]).

### T21 — A session holds what a fact places in it; membership is stated, never stored as a field.
*(Decided by Jess Haley 2026-12-11, [tenets T21 and T22],
`did_v2_go_forward_class_audit.md`. It gathers the session decisions of the flat layout: [session membership is stated, not
stored] (2026-11-30), [a relation's sessions] (2026-12-01), [dataset-level documents have no
session membership] (2026-12-10), [an interaction's time is shared or inline, and names its
frame] (2026-12-10), [every subject states its session] and [every rig states its session]
(2026-12-11).)*

**AMENDED 2026-12-22 -- four experimental units; time places statements, participation
places entities; the dataset is read, the units are filters** (Jess Haley, 2026-12-22,
`did_v2_go_forward_class_audit.md` [the four experimental units], [time places
statements, participation places entities], [NDI reads by dataset, with units as
filters], from the did-schema #610 discussion). The text below was written for the
session alone; this amendment widens it to four units, and the bullets it changes say so.

- **The four units.** The **dataset** is the unit stored, versioned, released and
  queried, and every document is in at most one dataset (*amended 2026-12-27*, Jess
  Haley, `did_v2_go_forward_class_audit.md` [a session may stand alone]; "exactly one" until then): a
  session may exist with no dataset, and its entities are then scoped by the session.
  Sessions that share subjects are written into a dataset from the first write; the
  writer never creates a dataset itself, and warns when a local identifier it writes
  already exists in another dataset-less session. `sameAs` (T18, [same_as]) only repairs
  sessions written apart that turn out to share an entity, and filing never changes an
  id. A **session** is a stretch of
  experimental work, an entity with a time extent that groups what facts place in it,
  not a folder. An **epoch** is one continuous stretch of recording, whose files may be
  written by one or more acquisition systems, each on its own clock (*amended
  2026-12-27*, Jess Haley, `did_v2_go_forward_class_audit.md` [one definition of a recording epoch];
  "one continuous recording interval with its own clock" until then), part of exactly
  one session. A **study** is a designed investigation (aims, groups,
  conditions) that may span sessions; it is dataset-level, links to its sessions and
  subjects by relations, and holds no membership itself.
- **Two facts place everything.** A statement (observation, manipulation, calculation)
  is in the unit its time is framed by: one or more epochs, a session, a study, or the
  dataset. An entity is in a unit when a placed statement names it, or a relation states
  it (`participates in` a session or an epoch, for any entity; a study's `has
  participant`, RO:0000057).
- **Everything else follows.** Assertions follow their entity, data bodies their owner,
  containment passes along where the relation's binding says so (the
  `places_child_in_parent_sessions` column of `relation_bindings`), a group follows its
  members, and a relation its ends (overlapping in time when it has a time).
- **Membership passes upward only**, epoch to session to study to dataset: being in a
  session does not put a document in each of its epochs. A subject may be in a study
  with no session; an entity may participate directly in an epoch; a statement's time may
  be framed by a study. The upward closure is computed, not stored.
- **The dataset is read; the units are filters.** NDI searches the dataset, with study,
  session and epoch as filters served by a membership cache, so no document is invisible
  to a read; an orphan is still reported by the integrity check. The cache is an index
  derived from the placing facts, never a field: the writer updates it in the same commit
  as the documents, any other writer (migration included) does too, and the integrity
  check compares it with a rebuild. `ndi.session.database_search` keeps its signature as
  the session-filtered view.

A session is not a folder a document is filed in. A document is in a session because a
fact places it there, and that fact is a document or a link the database already holds:

- **An epoch is part of its session**, exactly one ([the four experimental units]).
- **An interaction is in a session through its time frame.** Its time, shared
  (`time_reference_id`) or inline, names its frame (`frame_id`): one or more epochs, the
  session, a study (amended 2026-12-22, [time places statements, participation places
  entities]), or the dataset ([an interaction's time is shared or inline, and names its
  frame]); a statement framed by a study is in the study, and by an epoch in the epoch
  and, upward, its session. A bare calendar date has no frame; such a manipulation belongs to its entity's
  sessions ([a bare-date manipulation belongs to its entity's sessions]).
- **A subject or a rig states it.** A subject (an organism or a culture) or a rig (the
  acquisition-system `device` entity) takes part from outside the session's data, so
  nothing in that data implies its session. It has one `participates in` (RO:0000056)
  relation document per session, from it to the session entity ([every subject states its
  session], [every rig states its session]). Migration writes it from the v1
  `base.session_id`; NDI writes it when a subject or a rig is added to a session.
  *Amended 2026-12-22* ([time places statements, participation places entities]): any
  entity may state `participates in`, to a session or to an epoch; a study names its
  subjects by `has participant` (RO:0000057), and a session is part of a study by
  `isPartOf`. A subject may be in a study with no session.
- **Probes, elements, recordings and calculations are placed by the documents that name
  them.**
- **Assertions and data bodies follow what they are about.** An assertion has no time; it
  belongs where its entity belongs, through the relations' `passes` (T17). A data body
  belongs with its owner. A relation with a time belongs to the sessions of its ends whose
  time overlaps it; with no time, to every session of its ends ([a relation's sessions]).
- **Dataset-level things belong to no session** ([dataset-level documents have no session
  membership]). Only a closed list of kinds may be session-less (the dataset entity,
  people, organizations, funding, publications, software, protocols ([relations place by
  link and by containment]), method documents and `migration` records ([migration record
  restored]), both Jess Haley 2026-12-11; the last two added to this list by [stale text batch of 2026-12-27];
  `session_less_kinds` in the binding registry); any other v2 document with no session
  membership is an orphan, reported by the integrity check. A document used by several
  sessions is one document, in every session that uses it, and is never copied or moved.
  *Amended 2026-12-22* ([the four experimental units]): a study is dataset-level too. Its
  `session_less_kinds` row ([a study is on the dataset-level list]) is in the registry
  (did-schema 7995830f, 2026-12-23; corrected by [stale text batch of 2026-12-27]);
  it was planned to land after the membership cache that reads studies and NDI's dataset-first reads
  (VH-Lab/DID-matlab#726, VH-Lab/NDI-matlab#1470), which read a study as a filter over
  the dataset.
- **The session index is a cache, not a field.** The database keeps an index of every
  membership for speed (*amended 2026-12-22*, [NDI reads by dataset, with units as
  filters]: of every study, session and epoch membership, kept by every writer in the
  same commit as its documents and compared with a rebuild by the integrity check). It is rebuilt from the facts above, and is never a stored field on
  a document: a field would bring back the `session_id` that the flat layout removed (T1).

Membership is always stated, never inferred by nearness: overlap in time is an ordinary
search, not membership. A session's delete or export acts only on documents whose stated
memberships are all in it ([session membership is stated, not stored]).

**Litmus:** can you name the document or link that puts this document in the session? If
the only answer is a field on the document itself, the membership is stored, not stated.

### T22 — A document never stores a code class name.
*(Decided by Jess Haley 2026-12-11, [tenets T21 and T22], `did_v2_go_forward_class_audit.md`.)*

The database states facts; software chooses its own classes from them. A file's format is a
format term, the program that reads it is chosen in code from that format (a rig has no
relation to the software that reads its files: [PRED rigs settled] (2), Jess Haley
2026-12-11; this text named a reading software entity until [stale text batch of 2026-12-27]), and what a
thing is is an entity type and a term. Which reader,
sync rule or object class to build from those facts is the software's choice, made in code,
and is never written into a document for the software to `feval` back.

- **Clarified (Jess Haley, 2026-12-11, [software components are named as their repo calls
  them], `did_v2_go_forward_class_audit.md`):** "a document never stores a code name for
  software to act on; the name of a software component that produced it, as provenance,
  may be stored." A calculation's `software_id` names the component that ran, as its
  repository names it at the version that ran, "part of" its program at that version.
- **It generalises two redesigns.** [DAQ setup is statements about the rig] (2026-12-10)
  states a rig's acquisition setup (recording file pattern and format, stimulus-parameter
  file pattern and format, probe-map pattern) as facts about the
  rig's `device` entity, and NDI chooses the reader class from the format (the reading
  software was in this list until [PRED rigs settled] (2)); `acquisition_configuration`, `acquisition_reader`, `epoch_file_pattern`,
  `epoch_parameter_reader` and their class-string software entities retire. [clock alignment
  setup is statements about the rigs] (2026-12-10) does the same for clock alignment:
  `clock_alignment_configuration` and `clock_alignment_policy` retire, and NDI chooses its
  sync classes from the statements about the rigs.
- **Up for change.** Two stored class names remain, and this tenet puts them up for
  change without changing them: the element "software class" assertion, and the field of
  [probe map class name] (`probe_map_class` on `epoch_file_pattern`, which holds a code
  class's name; [DAQ setup is statements about the rig] already supersedes that field on
  `epoch_file_pattern`). What replaces each is Proposed (not decided), and is brought to the
  team before anything is built.

**Litmus:** if the software were rewritten in another language with other class names,
would this document still be true? If not, it stores the software, not the science.

## The meta-principle

**Meaning migrates from the class name into the graph + ontology.** The class set should
*shrink and stay principled*: a new measurement is a new composite (T12) or a new
`variable` (T2); a new grouping is an edge (T4); a new vocabulary is a binding (T8). If a
proposed class encodes a how, a where, a cardinality, a storage format, or a vocabulary
entry, it is not a class — it is a field, an edge, the `external` flag (`data_body` until [data_body flag is external]), or a binding.

**Litmus for any proposed class:** *Which of the four axes is genuinely new — the subject,
the statement direction, the data-type structure, or the relation?* If the answer is
"none, it's a variant of an existing one," it is not a new class.

## Sign-offs

TEAM-SIGN-OFF [tenet amendments 2026-10-20]: jess / 2026-10-21 -- T6: derivable includes every choice the derivation makes; T14: missing is not a value, a correction is named and travels with the value, precision is for calendar dates only, and a time with no anchor counts from the start of its statement's time reference; T16: an activity may be the variable when a logical value says whether it happened, and a variable never names how the value is stored; T19: a planned value is said by its term (only where a measured form exists), a condition carries no qualifiers, and a term's name matches the specificity of its definition; T3/T12-T16 leaf names read as direction + value kind.

TEAM-SIGN-OFF [tenet amendments 2026-10-21]: jess@walthamdatascience.com / 2026-10-21 -- T17: one event given to several subjects is one distributive statement on a standing group, never N copies
TEAM-SIGN-OFF [tenet T20, group entities]: jess@walthamdatascience.com / 2026-10-21 -- T20: a set referred to as a unit is one group entity linked by member_of; groups are standing, never minted per statement; order lives on the membership relation (directed_relation.order, renamed from sequence before the V2 merge); a sequence that is the data stays a value

Decided by Jess Haley, 2026-10-22 [tenet signature text]: the tenet lines that still described signed amendments as unsigned now say they are signed and cite the line that signs them: T2's, T12's and T13's method amendments (TEAM-SIGN-OFF [method], did_v2_method_plan.md), T17's (TEAM-SIGN-OFF [tenet amendments 2026-10-21], above) and T20's (TEAM-SIGN-OFF [tenet T20, group entities], above); tools/check_signoff_header_staleness.py also catches such an in-text claim (its rule 4) (answer "a"). Also corrected with this line, on the positive evidence of TEAM-SIGN-OFF [term registry] (did_v2_term_registry_plan.md, 2026-10-20), which names "tenet T19": T19's own header, which described it as unsigned.

Decided by Jess Haley, 2026-10-22 [T1 and T5 signed]: the T1 amendment (from the Haley tenet audit's T-4) and the T5 amendment (T-2) were signed by Jess Haley on 2026-10-21, so their "signed by her 2026-10-21" stands; the sign-off line above that lists the 2026-10-20 amendments did not name them (answer "N2 yes").

Decided by Jess Haley, 2026-10-22 [T2 time-varying property]: T2 gains "A property that can change during an entity's life is never an assertion; it is stated by an interaction, which carries its time." (answer "add the tenet", from her question "shouldn't a developmental stage always be an observation since it is time dependent?").

Decided by Jess Haley, 2026-10-22 [ordered inputs]: T20's Boundary adds that a document's own list of inputs (formulation or dose ingredients, calculation inputs, a policy's rules) is not a group: those are repeated edges under T15, ordered when position pairs an edge with a value entry or is an algorithm's order. T15 adds that an ordered repeated edge lists a document's own inputs, and a set referred to as a unit by several documents is a group (T20). No schema change (answer "I1a").

Decided by Jess Haley, 2026-10-22 [tenet stale names]: the stale names in the tenets are corrected as part of [audit mechanical fixes] (did_v2_data_body_model_plan.md): `timed_sequence` (T3, T15), `datum_type` (T3, T6, T14), the `<value>_<direction>` leaves (T11), `subject` and `web_resource` (T9), the T15 table's `key_labels_id`, `strain` and `tools/build_v_eta.py`, T2's method "proposed", and T2's clock_alignment `input_id` exception (answer "E yes").
