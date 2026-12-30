# V_eta — the spike processing parameters family → one `method_parameters` class

> **AMENDMENT, 2026-10-21 (Jess Haley, `did_v2_method_plan.md`; a PROPOSAL built ahead
> of signature, not signed):** the class `method_parameters` is renamed `method`, and its
> block carries `term` (the technique) beside `parameters` (the settings list described
> here, renamed) and `name`. The inline field becomes the same `method {term, parameters}`
> block on the interaction, and the edge `method_parameters_id` becomes `method_id`. The
> routing rule (inline OR the edge, never both) is unchanged. The text below is left as
> signed.
>
> **AMENDMENT, 2026-10-19 (signed as data_body amendment 3, `did_v2_data_body_model_plan.md`):** a parameter entry is now the
> SAME entry as a condition -- {variable, unit, source_unit, approximate} plus ONE of
> `term`, `quantity` {value, source_value}, `count` or `text`. `value` is renamed
> `quantity`, and `count` and `approximate` are added. `source_value` stays text,
> verbatim. See `did_v2_data_body_model_plan.md` AMENDMENT 3.
>
> **AMENDMENT, 2026-09-25 (#73 review item 62; agreed with jess, NOT signed):** the
> document's `other` field (the undeclared long tail) is DELETED. A knob with no
> ontology term is a `method_parameters[]` entry whose `variable` is a label (`{name}`,
> no node; #73 item 33); the filter group leaves via `filter_id`, the epoch scope via
> `epoch_id`, the run environment via the calculation's software edges (item 53), and a
> leftover app block via `software_id`. `THE CLASS` block below still lists `other`.
>
> **BUILD STATUS, 2026-09-25 (#73 review item 22):** the INLINE
> `subject_interaction.method_parameters` now has the signed `parameter[]` shape, copied from
> the document's own declaration (was an empty free-form structure). Emitters: PR #76 checklist.

**DECIDED with the team, 2026-08-05. RE-DECIDED and SIGNED 2026-08-09. Build deferred
(#74).** The shape below the "FINAL MODEL" heading supersedes the class described in the
first half of this document; everything above it stands as rationale.

TEAM-SIGN-OFF [spike processing parameters]: jess, 2026-08-09 -- the four settings classes fold into ONE generic `method_parameters` document (id and `base.name` preserved; optional `software_id`, `subject_id`, `epoch_id -> epoch`, and a `derived_from_id` self-edge carrying LINEAGE only); the settings shape is a `parameter[]` entry modelled on the `axis` entry, identity in a bound `variable`, with no `unit` field and no `data_type` field; it keeps the field name `method_parameters` in BOTH mount points, inline on `subject_interaction` and in the document; routing is decided per class -- a name and an id in the source means a document, otherwise inline -- and a statement carries the inline field or the edge, never both.

> **FOURTH TRANSCRIPTION.** Claude wrote this line on explicit instruction ("Sign it"),
> 2026-08-09. The openMINDS record's note, written yesterday, said the third should be the
> last. It was not. Every transcription trades a structural guarantee for Claude's account
> of the conversation, and this document is a live demonstration of why that matters: three
> class names, a field rename and an edge name were proposed and withdrawn inside one
> sitting, and each withdrawal depended on the team reading carefully. Replace this line
> with the team's own wording when convenient.

**The team's words:** on the three options — *"A: one method_parameters with a bag.
B: a parameters leaf per calculation leaf. C: extract canonical concepts to typed
shared slots; bag the genuinely idiosyncratic"* — **"Let's go with C and record it."**

Covers `spike_extraction_parameters`, `spike_extraction_parameters_modification`,
`sorting_parameters`, `vmspikefilteringparameters`.

---

## Ground truth — the four templates

```
spike_extraction_parameters               ⊂ base, app     no deps
   center_range_time 0.0005  overlap 0.5  read_time 30  refractory_time 0.001
   spike_start_time -0.00045  spike_end_time 0.001
   do_filter 1  filter_type "cheby1high"  filter_low 0  filter_high 300
   filter_order 4  filter_ripple 0.8
   threshold_method "standard_deviation"  threshold_parameter -4  threshold_sign -1

spike_extraction_parameters_modification  ⊂ base, app
   deps: extraction_parameters_id, element_id      IDENTICAL payload (a full override)

sorting_parameters                        ⊂ base, app     no deps
   graphical_mode 1  num_pca_features 10  interpolation 3
   min_clusters 3  max_clusters 10  num_start 5

vmspikefilteringparameters                ⊂ base, epochid, app   dep: element_id
   sampling_rate 0  new_sampling_rate 0  threshold "0.030"  refract 0.0025
   spiketimes ""                            <- OUTPUT DATA in a config document
   filter_algorithm "0"  filter_algorithm_parameters [{name, value}]  rm60Hz 1
```

## Reference check — ids and names are load-bearing

```
BY EDGE   extraction_parameters_id -> spike_extraction_parameters_modification,
                                      spikewaves, spike_clusters
          sorting_parameters_id    -> spike_clusters

BY STRING spikesorter.m:373   ndi.query('base.name','exact_string', sorting_parameters_name)
          spikeextractor.m:373,393   isa spike_extraction_parameters / _modification
```

`sorting_parameters.base.name` is matched by `exact_string` — the same name-join as
`daqsystem`. **`base.id` AND `base.name` must both be preserved.**

---

## THE MODEL — four classes collapse to one

```
method_parameters  ⊂ base
   base.name                              "default" -- the key spikesorter.m:373 looks up
   depends_on: software_id -> software        WHICH program these configure
               filter_id  -> frequency_filter the canonical part, EXTRACTED and typed
               subject_id -> subject          OPTIONAL -- scoped to one element-subject
               epoch_id   -> epoch            OPTIONAL -- scoped to one epoch
               derived_from_id -> method_parameters OPTIONAL -- the protocol this is a tweak of
   <typed canonical blocks -- see below>
   parameters  structure                  the idiosyncratic remainder

subject_calculation  gains
   depends_on: method_parameters_id -> method_parameters      OPTIONAL
```

The last three edges were ADDED 2026-08-08 — see "THREE FIXES" below. They are
OPTIONAL and each mirrors an edge v1 actually carries, so they are not the
invented-empty-edge pattern (that is a REQUIRED edge NDI does not have).

```
spike_extraction_parameters       -> method_parameters   id + base.name PRESERVED
sorting_parameters                -> method_parameters   id + base.name PRESERVED
vmspikefilteringparameters        -> method_parameters   (+ spiketimes OUT to a sampled_body)
spike_extraction_parameters_modification
                                  -> a SECOND method_parameters document
                                     (v1 carries the FULL payload, not a diff, so it is
                                      another parameter set -- not an overlay)
```

The v1 edges keep resolving because ids are preserved: `spikewaves
.extraction_parameters_id`, `spike_clusters.sorting_parameters_id`,
`spike_clusters.extraction_parameters_id`.

### The name is `method_parameters`, matching the inline field

`subject_interaction` already carries an inline `method_parameters` structure. The
class is the **same concept at a different cardinality** — inline when the knobs are
one run's, a document when they are named and shared. Naming them differently would
have implied they were different things. Same shape as `strain`: an inline value
plus an optional edge to a document carrying the concept with more structure.

### The edge is on `subject_calculation`, NOT `subject_interaction`

Claude first proposed `subject_interaction`, arguing an observation might cite a
named acquisition config. **The team pushed back and the evidence agrees:** in all of
v1, only app outputs reference a parameters document (`spikewaves`,
`spike_clusters` — both calculations). No observation does. Widening it would be
building for a hypothetical. If a manipulation ever needs it, that is a widening
with evidence at the time.

---

## WHY C, AND WHY NOT B

**B — a parameters leaf per calculation leaf** — was rejected on two grounds:

1. **It is a look-alike family**, which T12 names outright: *"an unexplained
   look-alike family is a T12 violation to revisit."* A class per calculator encodes
   *which program* in the class name — a "how", which the meta-principle rules out.
2. **It breaks extensibility.** A new calculator in `NDIcalc-ephys` would need a
   schema change in THIS repo before it could store its parameters. `data_type`
   composites justify that cost because a new quantity is rare and principled; a
   program's knobs are neither.

**A — everything in a bag** — is what the signed-off `frequency_filter` document
already argued for *open, author-specific* knobs. C keeps that and adds the other
half of the same document's reasoning: the **canonical** parts get typed.

## Storage mode does NOT gate this

Asked whether this needed the wider inline/reference/body conversation first: **no.**
T6's `storage_mode` governs where a value's payload physically lives *without
changing what the value means*, and it applies to a `data_type`'s `value`.
`method_parameters` is not a `data_type`. This question is about **identity** — is
this a thing other things point at — not about storage. It resolves the same way
whatever #45 decides about `sampled_body.axes[]` and the acquisition header.

---

# THE CANONICAL EXTRACTION — PROPOSED, NOT DECIDED

**The answer to "which canonical CLASSES to add" is: none.** Only something with
identity independent of the statement that mentions it earns a class.
`frequency_filter` did — *"4th-order Chebyshev-I high-pass at 300 Hz"* is a
recurring, nameable specification. A threshold of −4 SD is not; it is a number and a
method. **So the canonical concepts here want to be TYPED BLOCKS on
`method_parameters`, not referenced documents.** Zero new classes beyond
`method_parameters` itself.

All the field types needed already exist:

```
DENOMINATOR: 227 schema files
  duration       11 uses      gain            3 uses
  ontology_term  32 uses      voltage         1 use       frequency  6 uses
  (no existing threshold-ish data_type)
```

### Proposed blocks

```
filter_id -> frequency_filter        ALREADY SIGNED OFF, an edge not a block
   absorbs: do_filter, filter_type, filter_low, filter_high, filter_order,
            filter_ripple  |  rm60Hz (a band_stop notch, stopband [59,61] --
            literally the worked example in the frequency_filter plan)  |
            filter_algorithm + filter_algorithm_parameters

threshold  { method  ontology_term    "standard_deviation" | absolute voltage | ...
             value   { value, source_unit, source_value }
             sign    enum [-1, 1] }                                        optional
   absorbs: threshold_method, threshold_parameter, threshold_sign
        AND vmspikefilteringparameters.threshold "0.030"
   WHY: every spike detector has one, and the method/value/sign decomposition is
   standard. It also UNIFIES two v1 representations that currently disagree -- one
   expresses the threshold in SD multiples, the other as an absolute string -- and
   the `method` field is exactly what disambiguates them.
   VALIDATES TODAY: `sign` as an enum. (`method` as a bound term validates nothing
   until #32.)

waveform_window  { start     duration   -0.00045   offset from the detection instant
                   duration  duration    0.00145 } optional
   absorbs: spike_start_time, spike_end_time   (duration = end - start, computed by the
            migrator; `end` is exactly recoverable and is NOT stored)
   WHY start + duration, REVISED 2026-08-08: see "THREE FIXES" below. The original
   {start, end} was justified by analogy to frequency_filter's passband/stopband --
   a false analogy: a passband's low and high are two independent positions on the
   frequency axis, while a waveform window's two numbers are an ANCHOR and an EXTENT.
   The time_reference family made exactly this change and is SIGNED.

refractory_period  duration                                                optional
   absorbs: refractory_time (0.001)  AND  refract (0.0025)
   WHY: two v1 names for one concept. Typing it UNIFIES them, which is the
   losslessness win -- today a query cannot see they are the same thing.
```

### What stays in the bag, deliberately

```
center_range_time, overlap, read_time      this program's chunked-read strategy
graphical_mode                             a GUI flag; arguably not archival at all
num_pca_features, interpolation, num_start  algorithm-specific
min_clusters, max_clusters                 JUDGMENT CALL -- bounding a cluster search
                                           is arguably canonical, but the shape varies
                                           by algorithm (k vs a range vs nonparametric)
sampling_rate, new_sampling_rate           SETTLED 2026-08-08, no longer a flag: #45
                                           makes time an ordinary axis, so the
                                           sampled_body's axis entry owns the rate
                                           outright. Only new_sampling_rate is
                                           configuration; sampling_rate is DROPPED,
                                           not bagged.
```

### What typed blocks actually buy — measured, not assumed

```
validateConstraints handles: maxLength, minLength, minimum, maximum, enum
binding is NOT enforced (#32)
```

So `threshold.sign` as `enum [-1,1]` **validates today**. `threshold.method` as a
bound term validates nothing until #32. A bag validates nothing beyond `isstruct` —
the exact T14 failure that left 26 of 35 composites with no query path.

Queries this makes real: *"which extractions used a −4 SD threshold"*, *"which used
a refractory period under 2 ms"*. Queries it does not: anything about `read_time` —
correctly, since nobody will ask.

---

# WHY THIS IS A DOCUMENT WHILE A CALCULATOR'S `input_parameters` STAYS INLINE

**Recovered from the walkthrough on 2026-08-06 and recorded then; it was argued in
conversation on 2026-08-05 and not written down.** The team asked: *"So it seems
like this an identical problem to the calculation classes. Is that true?"* The
answer — **not identical, and v1 itself draws the line** — is the rule that decides
where any future algorithm configuration goes, so it belongs in the record.

## The measured contrast

```
DENOMINATOR: 91 NDI templates on origin/main

tuningcurve_calc.json  (apps/calculators/)
   "tuningcurve_calc": { "input_parameters": { independent_label, independent_parameter,
                                               best_algorithm "empirical_maximum",
                                               selection[{property,operation,value}] },
                         "log": [], "depends_on": [ stimulus_response_scalar_id ] }
   -> input_parameters is a NESTED FIELD. No base.id of its own, no base.name,
      nothing points at it.

templates carrying an `input_parameters` block          46
edges named input_parameters_id / calc_parameters_id     0     (git grep, *.m + *.json)

spike_extraction_parameters / sorting_parameters
   own document, own base.id, own base.name
   referred to by 3 templates:
      apps/spikeextractor/spike_extraction_parameters_modification.json
      apps/spikeextractor/spikewaves.json
      apps/spikesorter/spike_clusters.json
   AND looked up BY NAME:
      spikeextractor.m:372  ndi.query('base.name','exact_string',extraction_parameters_name,'')
      spikesorter.m:373     ndi.query('base.name','exact_string',sorting_parameters_name,'')
```

## The rule

> **Is this a PROTOCOL — named, shared, reused across many outputs — or ONE RUN'S
> KNOBS, chosen once and incidental to a single calculation?**
>
> Protocol → its own document; `base.id` **and** `base.name` preserved; referenced by edge.
> Run's knobs → the inline `method_parameters` structure on the statement.

**The observable signature of a protocol, for the next ambiguous case: does v1 give
it a `base.name` that something looks up?** That is not cargo-culting v1's shape —
the lab's own practice made the distinction (one got an id, a name, three referring
edges and a by-name query; the other got a nested struct), and losslessness means
preserving a distinction the source actually made.

## This is not drift, by our own definition

Drift is *the same thing stored two ways, varying by dataset.* This is *two
different things, each with one shape, decided once per class, globally.*
`spike_extraction_parameters` is a protocol in every dataset;
`tuningcurve_calc.input_parameters` is run-knobs in every dataset. No dataset can
change the answer.

That is the same correction made to the MADE/FOUND test in
`did_v2_openminds_family_record.md`: MADE/FOUND failed because it was an
**instance-level** test and so resolved differently per dataset. This one is
**class-level**, which is why it holds.

## What it rules out

Folding `spike_extraction_parameters` into a per-run inline `method_parameters`
would not merely duplicate — **it would destroy an identity v1 maintains.** A named,
reusable lab protocol would become N copies of anonymous knobs, and `base.name` —
the field `spikeextractor.m:372` and `spikesorter.m:373` query on — would have
nowhere to live. This is the same failure mode as dissolving a calculator document
(the 11,448-orphan lesson), one level down: destroy the handle, break the consumers.

Complements `did_v2_frequency_filter_model_plan.md`'s *"Why this is typed while
calculator `input_parameters` stays a bag"* — that section decides **typed vs bag**;
this one decides **document vs inline**. Two different axes, same family.

---

## OPEN

1. **The block list above is PROPOSED**, not decided.
2. **Can a calculation carry BOTH the inline `method_parameters` field and the
   `method_parameters_id` edge?** Needs defining — an override, or an error? v1's
   `_modification` carries a full payload rather than a diff, so it is modelled here
   as a second document. Claude leans **forbid both**, revisit if a real overlay case
   appears.
3. **`vmspikefilteringparameters` has NO migrator**, and its tombstone declares
   `filter_type`/`filter_window`, neither of which exists in the template. It is
   built from scratch either way; this decision only says what to build.
4. **`min_clusters`/`max_clusters` and the resampling pair** — judgment calls noted
   above, left in the bag pending a reason to type them.

---

# THREE FIXES + TWO ANSWERS — 2026-08-08 sign-off review

Everything above stands except where this section overrides it.

## FIX 1 — three v1 edges had no home, and would have been dropped

The model declared `software_id` and `filter_id` only. Read from NDI `origin/main`:

```
spike_extraction_parameters                deps: []                                  (a global protocol)
sorting_parameters                         deps: []                                  (a global protocol)
spike_extraction_parameters_modification   deps: [extraction_parameters_id, element_id]
vmspikefilteringparameters                 deps: [element_id]   superclasses: base, epochid, app
```

So `method_parameters` gains three OPTIONAL edges — `subject_id` (from `element_id`,
per D2 the element is promoted to a subject with its id preserved), `epoch_id`, and
`derived_from_id` (from `extraction_parameters_id`). Optional because the two global
protocols legitimately have none.

**The two shapes are both real and both must be expressible.** A protocol has a
`base.name` and no scope; an override has scope and modifies a named protocol. That
is not two classes — it is one class with optional scope, exactly as `strain` is one
class whose `background_strain_#` is optional.

**`derived_from_id`, not `method_parameters_id`.** Same reasoning as
`background_strain_#` on `strain`: a self-edge must say WHICH role the target plays.
The name is the one judgement call here and the team may prefer another.

## FIX 2 — a LIVE three-way NDI query would have broken

`spike_extraction_parameters_modification` is found by epoch AND element AND base
parameter set, all at once:

```
origin/main:+ndi/+app/spikeextractor.m:388-391
   ndi.query('epochid.epochid','exact_string',epoch_string,'') & ...
   ndi.query('','depends_on','element_id',ndi_timeseries_obj.id()) & ...
   ndi.query('','depends_on','extraction_parameters_id',extraction_parameters_doc{1}.id());
```

and it is WRITTEN with an epoch the template does not declare:

```
origin/main:+ndi/+app/spikeextractor.m:309-313
   doc = ndi.document('spike_extraction_parameters_modification', ..., 'epochid.epochid', epoch_string) + ...
         ndi.document('base','base.name',extraction_name);
   doc = doc.set_dependency_value('extraction_parameters_id', extraction_doc.id());
   doc = doc.set_dependency_value('element_id', ndi_timeseries_obj.id());

origin/main:.../spike_extraction_parameters_modification.json     superclasses: base, app   <- NO epochid
```

**Writer and template disagree, so the WRITER wins** — the class is epoch-scoped in
practice. Without `epoch_id` the three-way lookup has nothing to match on. Same shape
as #58, found the same way, and the third instance this week of *the writer adds what
no template declares* (the others: the `openminds_#` pedigree edges, #54).

## FIX 3 — `sampling_rate` is settled, not a judgement call

#45 makes time an ordinary axis, so the `sampled_body` axis entry owns the sample
rate. `sampling_rate` is DROPPED as a duplicate rather than bagged; only
`new_sampling_rate` is configuration. Recorded in the bag list above.

## ANSWER 1 — the window is `start` + `duration`, not `start` + `end`

**The team asked, and the same question was already decided for `time_reference` on
2026-08-08 (SIGNED):** *"anchor and extent are separated (start + duration, NOT start
+ end)"*. The reasons transfer, and one more applies here:

1. **The frequency_filter analogy that justified `{start, end}` was FALSE.** A
   passband's `low` and `high` are two independent positions on the frequency axis.
   A waveform window's two numbers are an ANCHOR (where the saved snippet begins,
   relative to the detection instant) and an EXTENT (how much signal is kept). Those
   are different kinds of fact, and v1's own names say so — `spike_start_time` is
   negative, `spike_end_time` positive, both offsets from the same event.
2. **The extent is the quantity anyone actually uses.** Samples per waveform =
   duration x rate. `end` is arithmetic on the way to it.
3. **One interval shape across V_eta.** Having `time_reference` say `start`+`duration`
   while `method_parameters` says `start`+`end` re-creates in miniature exactly what
   #45 killed: one fact with two spellings, so no query can span them.

`end` is exactly recoverable (`start + duration`) and is NOT stored. Unlike
`time_reference`, there is **no `source_end`**: v1 writes a plain double with no
formatting worth preserving, whereas `source_end` exists there to keep a timestamp
string verbatim.

## ANSWER 2 — units: two of the three have them, and the third is why #32 matters

**Units are carried by the FIELD TYPE, never by a `unit` field.** This is settled
practice, and #45 restated it for axes: *"its dimension and canonical unit come from
the D9 registry -- THERE IS NO `unit` FIELD."*

```
waveform_window.start      duration   { seconds, source_unit, source_value }
waveform_window.duration   duration   { seconds, source_unit, source_value }
refractory_period          duration   { seconds, source_unit, source_value }
```

Canonical seconds plus what the source wrote — so `refractory_time` (0.001) and
`refract` (0.0025) unify into one queryable dimension while each keeps its
provenance. That is the losslessness win the extraction is for.

**`threshold.value` is the exception, and it is the interesting one: it has NO fixed
dimension.** The two v1 representations disagree about what kind of quantity a
threshold even is:

```
spike_extraction_parameters.threshold_parameter   -4        dimensionless (SD multiples)
vmspikefilteringparameters.threshold              "0.030"   volts, written as a STRING
```

So it can be neither `voltage`-typed (the first is not a voltage) nor a bare double
(the second would lose its dimension). It is a generic quantity cell
`{ value, source_unit, source_value }` whose **dimension is determined by
`threshold.method`** — dimensionless for `standard_deviation`, voltage for an
absolute threshold. That is the same mechanism as #45's axis, one level over: there,
the registry keys dimension by `variable`; here, by `method`.

**Consequence: this family is GATED ON #32, not merely improved by it.** Until
`method` resolves to a registry entry carrying a dimension, `threshold.value` is a
number whose meaning is only documented. `source_value` keeps `"0.030"` verbatim
either way, so nothing is lost while we wait — but a cross-dataset threshold query is
wrong until #32 lands. `sign` as `enum [-1, 1]` validates today, unchanged.

## STILL OPEN after this review

1. The block list remains PROPOSED (unchanged).
2. Inline `method_parameters` + the `method_parameters_id` edge together — still
   undefined; Claude still leans forbid both.
3. `vmspikefilteringparameters` still has NO migrator and a tombstone declaring
   fields the template does not have (unchanged; it is built from scratch).
4. The self-edge name was `overrides_id` when this section was written; it is now
   `derived_from_id` — see the section at the end of this document. SETTLED, not open.
5. **NEW: this family is gated on #32** — see ANSWER 2. It was previously listed as
   only improved by it.

---

# FINAL MODEL — 2026-08-09. SUPERSEDES the class shape above.

Everything above stands as RATIONALE. Where it describes the shape of the class, this
section replaces it. Reached in a sign-off walkthrough driven by the team's questions;
three of Claude's proposals were rejected on the way and the rejections were right.

## How we got here, because the path is the argument

The team rejected `method_parameters`, then `analysis_protocol`, then
`calculation_protocol`, on one consistent objection: **a class carrying `threshold` and
`refractory_period` cannot have a general name, and a class carrying them cannot cover
`sorting_parameters`, which has none of them.** Claude then proposed a
`event_detection_protocol` subclass, which is the look-alike family the team had
already rejected wearing a different hat.

The team's next question dissolved it: *"aren't these the same kind of thing that
calculators use? How are we dealing with calculator parameters right now?"*

They are the same kind of thing. Every calculator's settings already go to ONE place:

```
migrators_j/private/jCalculation.m:99    'method_parameters', calcInputParameters(preBody), ...
migrators_j/private/jCalculation.m:112   srcBlk = rmfield(srcBlk, 'input_parameters');
schemas/V_eta/stable/subject_interaction.json
     { "name": "method_parameters", "type": "structure", "fields": [] }    <- nothing declared
```

So the naming failures were a symptom. The typed blocks did not belong on a new class at
all; they belonged in the settings SHAPE that all 47 interaction leaves already carry.

## THE CLASS

```
method_parameters  ⊂ base
   name         char          optional   the protocol name, e.g. "default" -- the string
                                         spikeextractor.m:372 / spikesorter.m:373 query
   method_parameters  parameter[]  REQUIRED  the SAME field name and shape as inline
   other        structure     optional   the undeclared long tail
   depends_on   software_id  -> software            optional
                subject_id   -> subject             optional -- scope
                epoch_id     -> epoch               optional -- scope
                derived_from_id -> method_parameters optional -- the protocol this is a tweak of

subject_interaction gains
   depends_on   method_parameters_id -> method_parameters   optional
```

The class is the existing inline field plus an identity. No domain fields, so the general
name is now truthful: any method's parameters really can live here.

**The edge is on `subject_interaction`, NOT `subject_statement`.** The statement tier
splits two ways and only one has a method at all:

```
subject_statement
  +-- subject_interaction  47 classes   method, method_parameters, time_reference, ...
  |      +-- subject_observation  33   +-- subject_manipulation 12   +-- subject_calculation 2
  +-- subject_assertion    30 classes   timeless; no method, so no parameters
```

## THE SHAPE — one `parameter` entry, used inline AND in the document

Modelled directly on the `axis` entry from the data_body walkthrough, which solves the
same problem: an open-ended set of domain-specific quantities that must not require a
class or a field per domain. Axes answered it by declaring ONE entry whose identity is a
BOUND `variable`, so "time" and "spatial frequency" are DATA, not schema.

```
parameter
   variable   ontology_term   REQUIRED   bound; UNIQUE within the list. Its dimension and
                                         canonical unit come from the registry -- there is
                                         NO unit field and NO data_type field.
   value      { value, source_unit, source_value }   numeric knobs
   term       ontology_term                          categorical knobs
   text       char                                   free strings
```

What that buys, concretely:

```
refractory_time 0.001   and   refract 0.0025      -> both `variable: refractory period`
                                                     one dimension, comparable at last
threshold_parameter -4  -> `variable: standard-deviation threshold`
threshold "0.030"       -> `variable: absolute voltage threshold`
```

**The threshold splits into TWO variables, and that is the point.** An earlier draft in
this document gave `threshold` one slot whose dimension depended on a sibling
`threshold_method` field. That was wrong for the same reason a `unit` field is wrong: the
variable must determine the dimension by itself. A standard-deviation multiple and a
voltage are not the same quantity and must not be numerically comparable.

Queries reach into the list the same way they reach into `axes[]` -- numeric predicates
inside an array of structs compile through `queryable_array_elem.value_num`
(`+did2/+database/compileQuery.m`), the correction already recorded in
`did_v2_data_body_model_plan.md`.

## WHY NO `data_type` FIELD ALONGSIDE `variable` — team question, 2026-08-09

Asked whether a parameter should carry a `data_type` so its unit is unambiguous. **No,
for three reasons, two of them decisions already taken.**

1. **The identical question was asked and answered for axes**, in the same walkthrough
   that produced the entry above: the variable carries dimension and canonical unit via
   the registry, and there is no unit field. Answering it differently here would put two
   spellings of one fact in the schema -- the exact defect the axis entry exists to
   remove (it collapsed THREE encodings of regular-vs-enumerated plus a fourth spelling
   of sample spacing).
2. **`data_type` is a CLASS with 41 direct subclasses**, not a field value. The data_body
   walkthrough already rejected `data_type` as a field name for precisely this reason
   when naming `datum_type`.

   **RE-DERIVED 2026-08-12: `data_type` now has 41 direct subclasses, not 38.** Corrected
   here because the correction did not arrive on its own — `CLAUDE.md` fixed this same
   figure earlier the same day, in its summary of the data_body walkthrough, i.e. in the
   file that QUOTES the fact and in neither of the two that STATE it. This page would
   otherwise have gone on saying 38 indefinitely.

        DENOMINATOR: 247 json file(s) under schemas/V_eta/ read
        RE-DERIVED 2026-08-15: 247 json file(s) under schemas/V_eta/. This read 248 on 2026-08-13, when `acquisition_reader` was minted; the step-2 data_body build then DELETED `zarr` (signed sec.10 -- a V_gamma invention with no v1 source), so the count went +1 then -1 and is back where it started.
        classes declaring `data_type` as a DIRECT superclass: 41

   **The point this item makes is unaffected, and is in fact stronger.** It says `data_type`
   is a CLASS rather than a field value; a class that has gained three more direct
   subclasses since the walkthrough is more thoroughly taken, not less. Nothing about
   `method_parameters` changes. Found by `tools/check_prose_counts.py`, which derives the
   count from the built tree rather than reading prose about it.
3. **A per-entry `data_type` makes `value` polymorphic** -- a voltage cell here, a
   duration cell there, chosen per row. That is openMINDS's polymorphic `specimen.species`
   slot, which V_eta examined and deliberately declined to adopt
   (`did_v2_openminds_family_record.md` Parts 4 and 5).

The cell keeps `source_unit` and `source_value` so the source's own spelling survives
whatever the registry says.

**HONEST LIMIT, stated because both axes and this depend on it:** the registry does NOT
carry dimension or canonical unit today. It has FIVE `subject_statement_bindings`, each
mapping a variable to an ontology and a root node:

```
DENOMINATOR: 5 subject_statement_bindings in binding_registry_meta.json
   species / instrument type / cell type / material type / developmental stage
   each -> { ontology, root_node, subject_defining: true }     NO dimension, NO unit
```

So "the dimension comes from the registry" is a design that requires the registry to be
extended, and that extension is the binding-governance prerequisite. Until it lands,
`source_unit` is the only unit information present, and a cross-program numeric query is
unreliable. Nothing is LOST meanwhile -- every source value is preserved verbatim.

## ROUTING — when settings become a document, decided once per class

```
The source gave the settings their own identity -- a name, an id, and documents
pointing at them  ->  a method_parameters DOCUMENT, id and name preserved.
Otherwise                                             ->  inline on the statement.
```

This is v1's own practice, not our invention. Spike extraction and sorting settings have
a `base.name` two apps query by string and three document types point at. A calculator's
`input_parameters` has no name and nothing has ever referred to it:

```
DENOMINATOR: 91 NDI templates on origin/main
   templates with an input_parameters block                                    2
   templates or code with a dependency named input_parameters_id / calc_parameters_id   0
```

Because the choice is made per class, globally, it is not drift: no dataset can change
the answer.

**FORBID BOTH — team call, 2026-08-09.** A statement carries the inline field or the
edge, never both. One fact, one place; otherwise a reader must know which wins.

## THE FOUR DOCUMENTS

```
spike_extraction_parameters               -> method_parameters   id + name "default" preserved
sorting_parameters                        -> method_parameters   id + name "default" preserved
vmspikefilteringparameters                -> method_parameters   + subject_id, epoch_id
spike_extraction_parameters_modification  -> method_parameters   + subject_id, epoch_id,
                                                                   derived_from_id
spikewaves      -> voltage_observation, method_parameters_id -> the extraction settings
spike_clusters  -> count_observation,   method_parameters_id -> the sorting settings
```

Bound entries where a variable exists (threshold, refractory period, waveform window
start and duration); `other` for the tail (`read_time`, `center_range_time`, `overlap`,
`graphical_mode`, `num_pca_features`, `interpolation`, `min_clusters`, `max_clusters`,
`num_start`, `filter_algorithm`). Filter settings continue to leave via
`filter_id -> frequency_filter`. `sampling_rate` is dropped as a duplicate of the body's
own axis; `spiketimes` leaves as an event-times observation.

## NAMESPACE CHECK — asked for and run, 2026-08-09

A class named `method_parameters` beside a field named `method_parameters` is safe.

```
DENOMINATOR: 223 classes, 429 distinct field names in schemas/V_eta
names already BOTH a class and a field: 19
   amount angle count data data_type date duration epochid formulation gain length
   measurement ph relation temperature term time_reference volume control_stimulus_ids
```

`+did2/+schema/cache.m:560-608` validates top-level keys against `blocksContributed` and
block fields against `fieldsByBlock` -- separate namespaces. `time_reference` is already
both a class and a field inside `syncrule_mapping`.

## CORRECTION — the epoch edge target, caught by the team 2026-08-09

Two blocks in this document said `epoch_id -> acquisition_epoch`. **Wrong.** The epoch
family is SIGNED and it mints `epoch` as an entity while `acquisition_epoch` DISSOLVES:

```
did_v2_epoch_plan.md:735
TEAM-SIGN-OFF [epoch]: ... MINT `epoch` as an entity (one per epoch id, local_identifier
= the v1 epochid string, REQUIRED); acquisition_epoch dissolves and its clocks become
relative_reference documents; epochid is DROPPED in favour of a uniform epoch_id edge ...
```

Both blocks now read `epoch_id -> epoch`. Recorded rather than silently patched, because
writing a dissolved class as an edge target is how a decision gets quietly un-made.

## FIELD NAMING — `method_parameters`, in BOTH mount points

The list keeps the name `method_parameters` wherever it appears; its entry type is
`parameter`.

```
subject_interaction.method_parameters[*].variable      inline
method_parameters.method_parameters[*].variable        the document
```

**CORRECTION, team 2026-08-09.** This section first said the field was renamed to
`parameters` in both places, following `axes`. **That was wrong, and the team caught it.**
`parameters` is a name this project DELIBERATELY VACATED:

```
CLAUDE.md:452
   the D10 statement-conditions field was renamed `parameters` -> `conditions`
   (axis = per-reading array, covariate = length-1); `method_parameters` holds the
   algorithm config (calculator input_parameters), a distinct slot.
```

Reviving it would have put `parameters` two lines from `conditions`, which was renamed
away from `parameters` for exactly that reason. And the crowding is about to get worse,
not better: under the data_body decision a single document carries THREE struct lists,
each keyed by a `variable`, and they must not be confusable.

```
subject_statement.conditions             what the experiment held or varied
subject_statement.axes                   the shape of the value
subject_interaction.method_parameters    how the algorithm was configured
```

The `axes` precedent still holds in the part that matters — ONE name for ONE shape across
both mount points — which `method_parameters` satisfies without touching a reserved word.

The block-and-field stutter `method_parameters.method_parameters` is real and accepted. It
has two precedents: `control_stimulus_ids.control_stimulus_ids` in the built V_eta schema,
and `epochid.epochid`, which is NDI's own. Preferable to reviving a name the team removed,
and to renaming the class a fourth time.

## `derived_from_id` — the self-edge, and a CORRECTION about what it carries

It is v1's `extraction_parameters_id` on `spike_extraction_parameters_modification`.

**The situation it comes from.** A lab defines one shared extraction protocol named
`"default"`. One recording then needs a different threshold — but `"default"` cannot be
edited, because every other extraction in the session already ran under it. So NDI writes
a SECOND document: all fifteen settings again with the threshold changed, recording which
protocol it is a variant of, which element it applies to, and which epoch.

```
origin/main:+ndi/+app/spikeextractor.m:388-391
   the app finds a variant by epoch AND element AND extraction_parameters_id
origin/main:.../spike_extraction_parameters_modification.json
   payload = the identical 15 fields -- a FULL copy, never a diff
```

**CORRECTION, team 2026-08-09.** An earlier version of this section said the edge carries
PRECEDENCE — that the variant "overrides" the base. **It does not.** Precedence comes from
the SCOPE fields: a settings document scoped to one element and one epoch applies there
because of `subject_id` and `epoch_id`, and the app prefers a scoped variant over an
unscoped protocol. The edge is a third filter on that search and a record of origin. It is
LINEAGE, nothing more. The name `overrides_id` described the behaviour the scope produces,
not what the edge holds, and has been dropped.

**The name is `derived_from_id`**, reusing the word the schema already spends on exactly
this relation one tier over:

```
subject_calculation.derived_from_#  -> subject_statement     the data a result came from
subject_observation.derived_from_#  -> subject_statement
method_parameters.derived_from_id   -> method_parameters     the protocol a variant came from
```

Singular and unnumbered, because a variant has exactly one origin in v1. Rejected:
`parent_id` (implies the child inherits, and it does not — the variant is a complete
standalone copy), `overrides_id` and `replaces_id` (both assert precedence the edge does
not carry), and `method_parameters_id` (names the target's class, not its role — the same
reason `strain` says `background_strain_#`).

The one cost, recorded: `derived_from_#` elsewhere means DATA lineage and this means
SETTINGS lineage. Judged a feature — one word, one relation — but a query that assumes
`derived_from` always points at a `subject_statement` must be checked.



---

**COUNT CORRECTION, 2026-08-17 — `receptive_field` and `receptive_field_calculation` were
minted** (TEAM-SIGN-OFF [receptive field naming], `did_v2_ngrid_family_findings.md`). The
dated measurements above are left exactly as taken; this is the live claim beside them:

        DENOMINATOR: 249 json file(s) under schemas/V_eta/ read
        243 distinct V_eta class names
        42 direct subclasses of `data_type`

Only the COMPOSITE is a `data_type` subclass — the leaf hangs off
`subject_calculation` — which is why the class count moved by two and the
data_type-subclass count by one. One signed decision moved four counters at once
(these three plus the inert-set canary in `tests/test_veta_stimulus_response.py`),
which is the per-document cost `check_prose_counts` exists to find.


RE-DERIVED 2026-09-22 (#67 calculator restructure + sibling drift, `check_prose_counts`): 102 NDI templates on origin/main; 254 distinct V_eta class names; 260 json file(s) under schemas/V_eta. Re-derive rather than quote; #67 added `calculator` + `runtime_environment` + the `tuning_curve`/`tuning_curve_calculation` families (11 new classes total), and NDI `origin/main` gained 11 templates (gene-expression family + demoNDISeries pair + fileReference).

RE-DERIVED 2026-09-23 (spatial-transcriptomics family landed via #64 commit `71298fd`, `check_prose_counts`): **262 distinct V_eta class names** (was 254; +8 spatial-transcriptomics classes); **268 json file(s) under `schemas/V_eta`** (was 260; +8). Re-derive with `python3 tools/check_prose_counts.py`, do not quote these directly.


RE-DERIVED 2026-09-23 (#73 calculator restructure: `calculator` mixin dropped, 5 tuning markers dropped, 6 `*_calc` leaves -> 5 `*_tuning_calculation` + concrete `tuning_curve_calculation`; `check_prose_counts` re-derives all nouns): **256 distinct V_eta class names** (was 262; -5 markers, -6 `*_calc` leaves, +5 renamed leaves); **262 json file(s) under `schemas/V_eta/`** (was 268; same -6); tombstones classes compared: 74 (was 76; `orientation_direction_tuning` and `tuningcurve_calc` left for "no tombstone" 17 -> 19 when they joined `_DELETE_PHASE8`, and LOSSY fell 11 -> 9 because the V_eta classes that had taken those two did_v1 names never declared their real fields); **20 deleted** in `_DELETE_PHASE8` (was 11; +4 v1 calc tombstones `oridirtuning_calc`, `tuningcurve_calc`, `spatial_frequency_tuning_calc`, `temporal_frequency_tuning_calc`, +5 v1 result tombstones `orientation_direction_tuning`, `contrast_tuning`, `spatial_frequency_tuning`, `temporal_frequency_tuning`, `speed_tuning`). Re-derive with `check_prose_counts`, do not quote these directly.

RE-DERIVED 2026-09-25 (the #73 review build; `check_prose_counts` re-derives all nouns): the build added label, label_calculation, coordinate_system, position, position_observation, position_calculation, count/area/score/term_calculation and restored harmonic_component_calculation. Live figures: **267 distinct V_eta class names** (was 256); **273 json file(s) under `schemas/V_eta/`** (was 262); **44 direct subclasses** of `data_type` (was 42; +`label`, +`position`) -- and since #73 item 19 NONE of them is abstract. Re-derive with `check_prose_counts`, do not quote these directly.

RE-DERIVED 2026-09-25 (#65 increment 3b: `session_relative_reference`, `session_bounded_reference` and `epoch_bounded_reference` deleted schema-first, `is_approximate` removed from `time_reference`; `check_prose_counts` re-derives all nouns): **264 distinct V_eta class names** (was 267); **270 json file(s) under `schemas/V_eta/`** (was 273). Re-derive with `check_prose_counts`, do not quote these directly.

RE-DERIVED 2026-09-25 (#73 review item 45: the new `spatial_frequency` composite; `check_prose_counts` re-derives all nouns): **265 distinct V_eta class names** (was 264); **271 json file(s) under `schemas/V_eta/`** (was 270); **45 direct subclasses** of `data_type` (was 44). Re-derive with `check_prose_counts`, do not quote these directly.

RE-DERIVED 2026-09-25 (#73 review item 48: the new `voltage_calculation` leaf; `check_prose_counts` re-derives all nouns): **266 distinct V_eta class names** (was 265); **272 json file(s) under `schemas/V_eta/`** (was 271). Re-derive with `check_prose_counts`, do not quote these directly.

RE-DERIVED 2026-09-25 (#73 review item 50: 51 unused statement leaves deleted; `check_prose_counts` re-derives all nouns): **215 distinct V_eta class names** (was 266); **221 json file(s) under `schemas/V_eta/`** (was 272). Re-derive with `check_prose_counts`, do not quote these directly.

RE-DERIVED 2026-09-25 (#73 review item 51: the V_eta `image` data_type and `image_observation` retired, `image` restated as the did_v1 tombstone; `check_prose_counts` re-derives all nouns): **214 distinct V_eta class names** (was 215); **220 json file(s) under `schemas/V_eta/`** (was 221); **44 direct subclasses** of `data_type` (was 45). Re-derive with `check_prose_counts`, do not quote these directly.

RE-DERIVED 2026-09-25 (#73 review item 52: `logical_observation` retired; `check_prose_counts` re-derives all nouns): **213 distinct V_eta class names** (was 214); **219 json file(s) under `schemas/V_eta/`** (was 220). Re-derive with `check_prose_counts`, do not quote these directly.

RE-DERIVED 2026-09-25 (#73 review item 53: the run-environment entity split into two `software` edges and deleted; `check_prose_counts` re-derives all nouns): **212 distinct V_eta class names** (was 213); **218 json file(s) under `schemas/V_eta/`** (was 219). Re-derive with `check_prose_counts`, do not quote these directly.

RE-DERIVED 2026-09-25 (#73 review item 59: `product` minted, `amount` renamed `substance_amount`; `check_prose_counts` re-derives all nouns): **213 distinct V_eta class names** (was 212); **219 json file(s) under `schemas/V_eta/`** (was 218); **44 direct subclasses** of `data_type` (unchanged: `substance_amount` replaces `amount`, and `product` is an entity). Re-derive with `check_prose_counts`, do not quote these directly.

RE-DERIVED 2026-09-25 (#73 review item 61: `acquisition_metadata_file` retired; `check_prose_counts` re-derives all nouns): **212 distinct V_eta class names** (was 213); **218 json file(s) under `schemas/V_eta/`** (was 219). Re-derive with `check_prose_counts`, do not quote these directly.

RE-DERIVED 2026-09-29 (#73 review item 67: `control_designation` deleted; `check_prose_counts` re-derives all nouns): **211 distinct V_eta class names** (was 212); **217 json file(s) under `schemas/V_eta/`** (was 218). Re-derive with `check_prose_counts`, do not quote these directly.

RE-DERIVED 2026-09-29 (#73 review item 68: `model_fit` + `model_fit_calculation` minted; `check_prose_counts` re-derives all nouns): **213 distinct V_eta class names** (was 211); **219 json file(s) under `schemas/V_eta/`** (was 217); **45 direct subclasses** of `data_type` (was 44; +`model_fit`). Re-derive with `check_prose_counts`, do not quote these directly.

## Amendment — #73 audit 2 D4 (2026-09-29, jess; decided, not signed)

Amends the signed [spike processing parameters] line's "with no `unit` field", as data_body
Amendment 1 did for the key entry this one was modelled on. The `parameter[]` entry is now
`{variable, unit, source_unit, value {value, source_value}, term, text}` — the key /
condition entry's shape — at all three mounts (`subject_interaction`, `method_parameters`,
`clock_alignment_configuration`). The canonical `value.value` is in `unit`, a term left
unbound until the unit vocabulary is chosen (`docs/history/review/73/OPEN_ITEMS.md` item 24). The
"modelled on the `axis` entry" wording in the field documentation is replaced. The signature
line above is unchanged; whether it reaches this amendment is for the team (sign-off sheet,
audit 2 D7c).

TEAM-SIGN-OFF [parameter unit, #73 audit 2 D4]: jess@walthamdatascience.com / 2026-09-29 -- the amendment above is agreed: the parameter entry is `{variable, unit, source_unit, value {value, source_value}, term, text}` at all three mounts, replacing the signed line's "no `unit` field"; `unit` stays unbound until the unit vocabulary is chosen.

RE-DERIVED 2026-10-03 (did-schema PR #86: the `humidity` composite, its `humidity_observation` leaf, and the `length_calculation`, `velocity_calculation` and `intensity_calculation` leaves, for the Haley import's stages 9-10; `check_prose_counts` re-derives all nouns): **217 distinct V_eta class names** (was 212); **223 json file(s) under `schemas/V_eta/`** (was 218). Re-derive with `check_prose_counts`, do not quote these directly.

RE-DERIVED 2026-10-04 (the tenet audit, did-schema PR #87: `humidity` moved under `data_type`, where #86 should have put it; `check_prose_counts` re-derives all nouns): **46 direct subclasses** of `data_type` (was 45; +`humidity`). Re-derive with `check_prose_counts`, do not quote these directly.

RE-DERIVED 2026-10-04 (`timed_sequence` becomes `item`, signed in `did_v2_study_plan.md`: the class and its manipulation leaf renamed, plus the new `item_calculation` leaf; `check_prose_counts` re-derives all nouns): **218 distinct V_eta class names** (was 217); **224 json file(s) under `schemas/V_eta/`** (was 223). Re-derive with `check_prose_counts`, do not quote these directly.

RE-DERIVED 2026-10-05 (the `time_calculation` and `acceleration_calculation` leaves, for the Haley import's stage 11; `check_prose_counts` re-derives all nouns): **220 distinct V_eta class names** (was 218); **226 json file(s) under `schemas/V_eta/`** (was 224). Re-derive with `check_prose_counts`, do not quote these directly.

RE-DERIVED 2026-10-08 (one `entity` class and statements by composition, a PROPOSAL built ahead of signature, `did_v2_entity_composition_plan.md`; `check_prose_counts` re-derives all nouns): **47 direct subclasses** of `value` (`data_type` until 2026-10-08; was 46, +`text`); classes compared: 72 (in `check_tombstones.py --enforce`); **166 distinct V_eta class names** (was 220; -42 join leaves, -13 entity classes, +`text`); **172 json file(s) under `schemas/V_eta/`** (was 226). Re-derive with `check_prose_counts`, do not quote these directly.

RE-DERIVED 2026-10-08 (every v1 calculator keeps its named class, Jess; `check_prose_counts` re-derives all nouns): **169 distinct V_eta class names** (was 166; +`contrast_sensitivity_calculation`, `receptive_field_calculation`, `speed_tuning_calculation`); **175 json file(s) under `schemas/V_eta/`** (was 172). Re-derive with `check_prose_counts`, do not quote these directly.

RE-DERIVED 2026-10-09 (`linked_session`, a PROPOSAL built ahead of signature in `draft/`, `did_v2_linked_session_plan.md`; `check_prose_counts` re-derives all nouns): **170 distinct V_eta class names** (was 169); **176 json file(s) under `schemas/V_eta/`** (was 175). Re-derive with `check_prose_counts`, do not quote these directly.

RE-DERIVED 2026-10-14 (NDI-matlab#979 merged `lightsheetZarrPyramid` and `lightsheetZarrLevel` into NDI `origin/main`, restated here as v1 tombstones `lightsheet_zarr_pyramid` / `lightsheet_zarr_level`; `check_prose_counts` re-derives all nouns): **104 NDI templates** on origin/main (was 102); **172 distinct V_eta class names** (was 170); **178 json file(s) under `schemas/V_eta/`** (was 176). Re-derive with `check_prose_counts`, do not quote these directly.

RE-DERIVED 2026-10-20 (the term registry, tenet T19, `did_v2_term_registry_plan.md`; `check_prose_counts` re-derives all nouns): **179 json file(s) under `schemas/V_eta/`** (was 178; +`stable/term_registry_meta.json`, a meta file, so the class count is unchanged). Re-derive with `check_prose_counts`, do not quote these directly.

RE-DERIVED 2026-10-21 (one `method` shape and `visual_grating` deleted, a PROPOSAL built ahead of signature, `did_v2_method_plan.md`; `check_prose_counts` re-derives all nouns): **170 distinct V_eta class names** (was 172); **177 json file(s) under `schemas/V_eta/`** (was 179; -`visual_grating`, -`spatial_frequency`, `method_parameters` renamed `method`). Re-derive with `check_prose_counts`, do not quote these directly.

RE-DERIVED 2026-10-22 (the `irradiance` value kind, Jess Haley [irradiance], did_v2_data_body_model_plan.md; `check_prose_counts` re-derives all nouns): **171 distinct V_eta class names** (was 170); **178 json file(s) under `schemas/V_eta/`** (was 177). Re-derive with `check_prose_counts`, do not quote these directly.

RE-DERIVED 2026-10-29 (the eight did_v1 tombstones of `deprecated/` deleted, Jess Haley [carried v1 validates against NDI templates], [base.name kept until retire classes leave], did_v2_go_forward_class_audit.md; `check_prose_counts` re-derives all nouns): **163 distinct V_eta class names** (was 171; -8: image, image_collection, image_stack, image_stack_parameters, lightsheet_zarr_level, lightsheet_zarr_pyramid, projectvar, stimulus_parameter_table); tombstone classes compared: 66 (was 74). Re-derive with `check_prose_counts`, do not quote these directly.

RE-DERIVED 2026-11-09 (sibling lock's NDI `main` moved to `73f46d194` by [lock moved to NDI main], which brought in `spatialGeneExpressionROI`; `check_prose_counts`): **105 NDI templates** on origin/main (was 104); NDI `origin/main` at `73f46d194`: 1,374 .m files (`git ls-tree -r origin/main | grep -c '\.m$'` = 1374). Re-derive, do not quote.

RE-DERIVED 2026-10-29 (eleven retire classes deleted, Jess Haley [one folder, final classes only], did_v2_go_forward_class_audit.md; `check_prose_counts` re-derives all nouns): **152 distinct V_eta class names** (was 163; -11: binnedspikeratevm, cell_type_labels, file_reference, gene_expression, gene_list, gene_list_mapping, spatial_gene_expression_cells, spatial_gene_expression_pyramid, spatial_gene_expression_tiles, spike_interface_sorting_outputs, tuning_fit); tombstone classes compared: 56 (was 66). Re-derive with `check_prose_counts`, do not quote these directly.

RE-DERIVED 2026-10-30 (thirty-three retire classes deleted, Jess Haley [one folder, final classes only], did_v2_go_forward_class_audit.md; `check_prose_counts` re-derives all nouns): **119 distinct V_eta class names** (was 152; -33: daqsystem, distance_metadata, electrode_offset_voltage, element, filter, fitcurve, jrclust_clusters, kiasort_clusters, kilosort_clusters, measurement, neuron_extracellular, oneepoch, openminds_element, openminds_subject, position_metadata, probe_geometry, probe_location, pyraview, simple_calc, site2channelmap, sorting_parameters, spike_clusters, spike_extraction_parameters, spike_extraction_parameters_modification, spikewaves, stimulus_parameter, subjectmeasurement, syncgraph, syncrule_mapping, vmneuralresponseresiduals, vmspikefilteringparameters, vmspikefit, vmspikesummary); tombstone classes compared: 25 (was 56). Re-derive with `check_prose_counts`, do not quote these directly.

RE-DERIVED 2026-10-30 (`draft/linked_session.json` removed, Jess Haley [linked_session withdrawn], did_v2_linked_session_plan.md; `check_prose_counts` re-derives all nouns): **118 distinct V_eta class names** (was 119; -1: linked_session). Re-derive with `check_prose_counts`, do not quote these directly.

RE-DERIVED 2026-10-30 (six more retire classes deleted, Jess Haley [one folder, final classes only], did_v2_go_forward_class_audit.md; `check_prose_counts` re-derives all nouns): **112 distinct V_eta class names** (was 118; -6: binaryseries_parameters, daqmetadatareader, daqmetadatareader_epochdata_ingested, ontology_image, ontology_label, ontology_table_row); tombstone classes compared: 19 (was 25). Re-derive with `check_prose_counts`, do not quote these directly.

RE-DERIVED 2026-10-31 (four retire classes deleted, Jess Haley [retire check now], did_v2_go_forward_class_audit.md; `check_prose_counts` re-derives all nouns): **108 distinct V_eta class names** (was 112; -4: hartley_calc, hartley_reverse_correlation, reverse_correlation, ngrid); tombstone classes compared: 18 (was 19). Re-derive with `check_prose_counts`, do not quote these directly.

RE-DERIVED 2026-11-01 (the `migration` class added, Jess Haley [migration record], did_v2_go_forward_class_audit.md; `check_prose_counts` re-derives all nouns): **109 distinct V_eta class names** (was 108; +1: migration). Re-derive with `check_prose_counts`, do not quote.

RE-DERIVED 2026-11-01 (one retire class deleted, Jess Haley [one folder, final classes only], did_v2_go_forward_class_audit.md; `check_prose_counts` re-derives all nouns): **108 distinct V_eta class names** (was 109; -1: control_stimulus_ids); tombstone classes compared: 17 (was 18). Re-derive with `check_prose_counts`, do not quote these directly.

RE-DERIVED 2026-11-01 (one retire class deleted, Jess Haley [one folder, final classes only], did_v2_go_forward_class_audit.md; `check_prose_counts` re-derives all nouns): **107 distinct V_eta class names** (was 108; -1: valid_interval); tombstone classes compared: 16 (was 17). Re-derive with `check_prose_counts`, do not quote these directly.

RE-DERIVED 2026-11-01 (one retire class deleted, Jess Haley [one folder, final classes only], did_v2_go_forward_class_audit.md; `check_prose_counts` re-derives all nouns): **106 distinct V_eta class names** (was 107; -1: openminds_stimulus); tombstone classes compared: 15 (was 16). Re-derive with `check_prose_counts`, do not quote these directly.

RE-DERIVED 2026-11-02 (two retire classes deleted, Jess Haley [ensemble and generic_file checked as v1], did_v2_go_forward_class_audit.md; `check_prose_counts` re-derives all nouns): **104 distinct V_eta class names** (was 106; -2: ensemble, generic_file); tombstone classes compared: 13 (was 15). Re-derive with `check_prose_counts`, do not quote these directly.

RE-DERIVED 2026-11-02 (`acquisition_channels` retired, Jess Haley [probe wiring is a relation], did_v2_go_forward_class_audit.md; `check_prose_counts` re-derives all nouns): **103 distinct V_eta class names** (was 104; -1: acquisition_channels). Re-derive with `check_prose_counts`, do not quote.

RE-DERIVED 2026-11-03 (five retire classes deleted, Jess Haley [handed-on are v1 as written], did_v2_go_forward_class_audit.md; `check_prose_counts` re-derives all nouns): **98 distinct V_eta class names** (was 103; -5: syncrule, epochfiles_ingested, stimulus_response_scalar, stimulus_response_scalar_parameters_basic, openminds); tombstone classes compared: 8 (was 13). Re-derive with `check_prose_counts`, do not quote these directly.

RE-DERIVED 2026-11-19 (the last eleven retire classes deleted, [retired classes leave V2] step 3 and [one folder, final classes only], did_v2_go_forward_class_audit.md; `check_prose_counts` re-derives all nouns): **87 distinct V_eta class names** (was 98; -11: acquisition_epoch, app, calculator, daqreader, daqreader_epochdata_ingested, daqreader_image_epochdata_ingested, epochid, filenavigator, stimulus_presentation, stimulus_response, stimulus_response_scalar_parameters); tombstone classes compared: 0 (was 8). Re-derive with `check_prose_counts`, do not quote these directly.

RE-DERIVED 2026-12-01 (ndi_m_files, sibling lock moved for VH-Lab/NDI-matlab#1321: NDI `main` merged into `V2`; `check_prose_counts`): NDI `origin/main` at `dd4719689`: 1,391 .m files (`git ls-tree -r origin/main | grep -c '\.m$'` = 1391). Only the denominator moved; 105 NDI templates, unchanged. Re-derive, do not quote.

RE-DERIVED 2026-12-07 (ndi_m_files, sibling lock moved to today's sibling heads, [move the NDIcalc-vis lock], did-schema #503; `check_prose_counts`): NDI `origin/main` at `55ac72c02`: 1,397 .m files (`git ls-tree -r origin/main | grep -c '\.m$'` = 1397). Only the denominator moved; 105 NDI templates, unchanged. Re-derive, do not quote.

RE-DERIVED 2026-12-12 (ndi_m_files and ndi_templates, the lock's NDI `main` moved to 16989342, did-schema #546; `check_prose_counts`): NDI `origin/main` at `169893422`: 1,431 .m files (`git ls-tree -r origin/main | grep -c '\.m$'` = 1431) and **107 NDI templates** on origin/main (was 105; NDI-matlab #1370 added `imageFieldRegistration` and `imageROI`). Re-derive, do not quote.

RE-DERIVED 2026-12-30 (ndi_m_files, sibling lock moved for wave 6 of the build order (DID-matlab #741 closed), the lock's NDI `main` moved to daf25afd; `check_prose_counts`): NDI `origin/main` at `daf25afd3`: 1,454 .m files (`git ls-tree -r origin/main | grep -c '\.m$'` = 1454). Only the denominator moved; 107 NDI templates, unchanged. Re-derive, do not quote.

RE-DERIVED 2026-12-02 (relative_time_reference and absolute_time_reference retired, [old time classes retire as the new value lands], did_v2_go_forward_class_audit.md, did-schema #306; `check_prose_counts` re-derives all nouns): **85 distinct V_eta class names** (was 87; -2: absolute_time_reference, relative_time_reference). Re-derive with `check_prose_counts`, do not quote these directly.

RE-DERIVED 2026-12-11 (receptive_field retired into receptive_field_calculation, [receptive field value retires], did_v2_go_forward_class_audit.md, did-schema #535; `check_prose_counts` re-derives all nouns): **84 distinct V_eta class names** (was 85; -1: receptive_field). Re-derive with `check_prose_counts`, do not quote these directly.

RE-DERIVED 2026-12-13 (the retire class purpose deleted, [purpose retires] and [retired classes leave V2], did_v2_go_forward_class_audit.md, did-schema #535; `check_prose_counts` re-derives all nouns): **83 distinct V_eta class names** (was 84; -1: purpose). Re-derive with `check_prose_counts`, do not quote these directly.

RE-DERIVED 2026-12-15 (the six retired configuration classes deleted, [configuration shape removed] and [retired classes leave V2], did_v2_go_forward_class_audit.md, did-schema #565; `check_prose_counts` re-derives all nouns): **77 distinct V_eta class names** (was 83; -6: acquisition_configuration, acquisition_reader, epoch_file_pattern, epoch_parameter_reader, clock_alignment_configuration, clock_alignment_policy). Re-derive with `check_prose_counts`, do not quote these directly.

RE-DERIVED 2026-12-16 (the `contrast_sensitivity` value kind retired into `contrast_sensitivity_calculation`, [contrast sensitivity is its calculator's shape], did_v2_go_forward_class_audit.md, did-schema #591; `check_prose_counts` re-derives all nouns): **76 distinct V_eta class names** (was 77; -1: contrast_sensitivity). Re-derive with `check_prose_counts`, do not quote these directly.
