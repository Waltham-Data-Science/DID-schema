# V_eta — the `ensemble` model (DECIDED; build deferred)

*Worked design for how V_eta represents a neuron ensemble, decided in the audit-walkthrough
revisit (the user reopened the whole class + its name). **All decisions below are FINAL; the
BUILD is deferred** — batched with the other walkthrough decisions. This SUPERSEDES the
earlier "grain A — carry the map doc as ⑦ acquisition-infra" decision. Cross-refs:
`did_v2_tenets.md` (T1 group-ness, T6 storage, T10 derived motif, T12 parsimony),
`did_v2_tenet_audit.md` (boundary classes).*

TEAM-SIGN-OFF [ensemble]: jess, 2026-08-06 -- per-neuron spike times are the PRIMARY archival data (each neuron-subject, event times to a sampled_body); the ensemble is a GROUP SUBJECT with its id preserved and NO data body of its own, whose members are EPOCH-SCOPED member_of edges carrying their epoch and column order; the combined (times, ids) array is kept as an explicitly-DERIVED, REBUILDABLE CACHE (derived_from the neurons, T10) for fast windowed population reads, not as source of truth; the per-epoch MAP document dissolves. Build is sequenced: pass 1 keeps a green passthrough, the NDI second pass mints member_of and builds the cache, and a verify-before-delete (0 stranded per-neuron trains) gates dropping the combined bytes.

*(Transcribed by Claude on the team's explicit instruction -- "I agree ensemble is decided and can be signed off". TAGGED with its family, per the shared-document rule.)*

## What an ensemble actually is (plain)

An electrode picks up the electrical "spikes" of several nearby neurons, all mixed together.
Spike-sorting untangles them into individual **neurons**, each with its own list of firing
times. An **ensemble** is just those neurons **bundled into one who-fired-it-labeled stream**
— a *marked point process*: every spike from all the neurons, in time order, each tagged with
which neuron fired it. NDI builds it by *reading the already-sorted neurons and re-packing
their spikes* (`ndi.fun.ensemble.create` → `ndi.fun.ensemble.load`). So the per-neuron trains
are the source; the combined stream is a derived re-packaging.

The v1 `ensemble` name covers TWO things: (1) the ensemble ELEMENT (the combined stream, an
`ndi.element.timeseries`), and (2) a per-epoch MAP document (the column→neuron legend). This
plan resolves both.

## The core decision: store per-neuron; the group is membership; the combined stream is a cache

The per-neuron form and the combined (times, ids) form are **losslessly inter-convertible**
(merge-with-labels one way, group-by-id the other) — neither holds a bit the other lacks. So
you never need both as source-of-truth; storing both would be duplication (T12). Decision:

1. **Per-neuron spike times = the PRIMARY archival data.** Each neuron is its own subject
   (element→subject, id preserved, Path-S); each carries its spike-time record as a
   `sampled_body` of event times (a spike-time `subject_observation` of that neuron). This is
   the source of truth (it is what sorting produces) and the finest grain.

2. **The ensemble is a GROUP SUBJECT** — kept (id PRESERVED, so any doc that references the
   ensemble by id still resolves), but it **carries no primary data body of its own**. Its
   membership is expressed by **EPOCH-SCOPED** `member_of` `directed_relation`s from each
   constituent neuron-subject to the ensemble-subject (T1: "group-ness comes from incoming
   `member_of` edges"; T4: relations are documents). **Each `member_of` edge carries the epoch
   it holds in** — because the recorded neuron set *changes epoch-to-epoch* (`ensemble.m`:
   "the set of recorded neurons may change from epoch to epoch"). The per-epoch roster is
   therefore the set of `member_of` edges for that epoch (durable, graph-native), NOT something
   that lives only in the cache. Joint activity is *projected* from the members on demand.

3. **The combined marked-point-process = an explicitly-DERIVED CACHE** (INCLUDED — user
   request). Materialize the (time, neuron) stream as a `sampled_body` attached to the
   ensemble group-subject, so windowed *population* reads ("what was the whole group doing in
   [t0,t1]?") stay fast — this is exactly why NDI keeps the binary. Properties:
   - **`derived_from` the member neuron-subjects** (T10 derived motif; provenance explicit).
   - **marked as a rebuildable cache, NOT source of truth** — carries the T6 **`is_cache`**
     marker (+ `derived_from`); it can be regenerated from the per-neuron trains at any time;
     deleting it loses nothing. (Satisfies the T6 cache-warrant test: lossless, real
     population-read need, marked+regenerable, reason recorded here.)
   - **self-identifying**: the cache stores neuron-**subject ids** (or carries its own inline
     column→id ordering as part of the cache body), so it needs no external legend document.

4. **The per-epoch MAP / legend document DISSOLVES INTO the epoch-scoped `member_of` edges.**
   Column indices exist only to read the combined binary; once each train is attached to its
   neuron-subject id, the standalone "column 1 = neuron_A" legend is unnecessary **as a
   document** — but its content (which neurons, this epoch, in column order) is **preserved
   durably as the epoch-scoped `member_of` edges** (decision 2), with column order carried on
   the edges (or the cache's inline ordering). So "dissolves" = re-expressed as edges, **not
   discarded** — per-epoch membership survives even if the cache is deleted. `num_neurons` is
   derivable (count the epoch's members) — dropped (T11). `value_type`/`value_description`
   container fields collapse into the spike-time observation's `variable`/description. The
   stray `app` superclass is dropped (R1).

## Naming (revisit outcome)

- **The group concept keeps `ensemble`** — it is an established systems-neuroscience term for
  "the neurons co-recorded together." (`population` was the neutral alternative; not adopted.)
  The ensemble group-subject's kind is a `term_assertion` (`ensemble` / neuron-group term).
  Renaming the NDI element type is cross-repo (NDI-written) and out of scope here.
- **The map/legend document is NOT named `ensemble`** — it is *dissolved* (decision 4), so the
  "two things named ensemble" collision is removed by construction rather than by renaming.

## Why this over the alternatives (recorded per T12)

- **Storing the combined stream as PRIMARY (old NDI-literal model):** rejected as source of
  truth — it duplicates the per-neuron data and forces the column-index legend. Kept only as a
  derived cache (decision 3).
- **`count_observation` fold (old option C):** rejected — loses *which* neurons compose the
  ensemble; membership is the scientifically meaningful part.
- **Carry the map doc as ⑦ acquisition-infra (old grain A):** SUPERSEDED — it left the roster
  opaque in a file and modeled a derived group as plumbing. The membership + cache model is
  tenet-clean (T1/T6/T12) and dissolves the awkward doc.

## Migration constraints (build conditions — respect these)

1. ~~**`member_of` edges need the second pass.** The neuron ids live inside
   `neuron_names.txt`; single-doc migrators carry files but do NOT read their contents
   (confirmed — `pyraview` reads the *file list*, not the bytes), and the ids must resolve to
   migrated neuron-subjects. So minting `member_of` (and building the cache with resolved ids)
   is the **NDI second pass** (like `resolveStimulusPresentations` / Path-S), which has the
   element graph + file access.~~

   **WRONG PREMISE, CORRECTED 2026-08-10 with positive evidence. The neuron ids are NOT only
   inside the file — they are `depends_on` EDGES on the ensemble document itself.**

   ```
   src/ndi/+ndi/+element/ensemble.m:274-276      (the loop directly below element_epoch_id)
       for i = 1:numel(neuron_ids)
           mapdoc = mapdoc.add_dependency_value_n('neuron_id', neuron_ids{i});
       end

   ndi_common/schema_documents/ensemble/ensemble_schema.json:7
       { "name": "neuron_id", "mustbenotempty": 0}
   ```

   So `neuron_id_1..n` carry the neuron document IDS, in the same loop order that writes the
   names — `neuron_names.txt` carries the NAMES of the same roster, not the roster itself.
   A pass-1 single-document migrator reads `depends_on`; that is what every migrator already
   does. **`member_of` does not need file bytes and does not need the second pass.**

   The id-resolution half also holds without a second pass, for the reason the calculator fold
   turned on: `migrators_j.element` promotes an element to a subject with its **id PRESERVED**,
   so a `neuron_id_#` pointing at a neuron element resolves to the same id afterwards, and
   `must_refer_to_document_class` is existence-only.

   **WHY THE PREMISE SURVIVED: `ensemble.json`, the TEMPLATE, does not declare `neuron_id` —
   only the SCHEMA and the WRITER do.** A check against the template alone sees `element_id`
   and `element_epoch_id` and nothing more. This is the ground-truth rule doing exactly what
   it exists for (*where template and WRITER disagree, the WRITER wins*), on a divergence
   inside NDI's own pair rather than between NDI and V_eta.

   **What still needs the second pass** is narrower than this item claimed: the per-epoch
   **column order** of the cache (if it cannot be taken from the `neuron_id_#` index — check
   before assuming it cannot) and the verify-before-delete gate in item 3.
2. **Pass-1 landing:** carry the v1 `ensemble` element → group-subject (id preserved, via the
   element migrator) and its combined binary as-is, green, no orphans. The second pass then
   (a) mints `member_of` from each neuron-subject, (b) re-labels the combined binary as the
   derived cache (`derived_from` the members), and (c) drops the map/legend document.
3. **Verify-before-delete.** Dropping the map document and treating the combined binary as a
   disposable cache assumes every ensemble's per-neuron trains are present in the corpus (each
   neuron is its own 'spikes' element with its own data — they should be). VERIFY on a real
   corpus (0 stranded neuron trains) before deleting any stored bytes; this is a data-loss
   gate, not an assumption.

## Deferred build tasks (the batch)

1. **Per-neuron spike-time observation** shape (event times → `sampled_body`) on each
   neuron-subject — confirm the element migrator already lands this for 'spikes' elements; if
   not, add it.
2. **Ensemble group-subject**: keep the element→subject fold (id preserved); add the `ensemble`
   kind `term_assertion`; remove any primary data body.
3. **Second pass** (`ndi.migrate` / NDI-matlab): read `neuron_names.txt` **per epoch**, resolve
   neuron ids → subjects, mint **epoch-scoped** `member_of` edges (carrying the epoch + column
   order), materialize the derived cache (`sampled_body` + `derived_from` + `is_cache`), and
   dissolve the map/legend document into those edges (per-epoch roster preserved as edges).
4. **Verify-before-delete gate** on the corpus (0 stranded per-neuron trains).
5. **Retire the v1 `ensemble` MAP class** from the persist set once the second pass lands
   (until then it stays a green passthrough — do NOT phase-8-delete early).

---

## Deferred build task 1 WAS CONFIRMED, 2026-08-17, and the answer is NO — with the source class now named

Task 1 above asks to *"confirm the element migrator already lands this for
'spikes' elements; if not, add it."* The confirmation ran. **It does not, and
until today nothing in this document said WHERE the spike trains currently
live.** They live in `element_epoch`, and that is the join neither this plan nor
`did_v2_epoch_plan.md` was carrying.

        DENOMINATOR: 1220 json file(s) read from corpus 20211116
          element_epoch                      252
          distinct element_id targets         21   (12 documents each, exact)
          of those 21, direct=false           21   all type='spikes',
                                                   ndi_element_class='ndi.neuron'
          the .vhsb payload                  252   one per (neuron, epoch)

So this plan's *"each carries its spike-time record as a `sampled_body` of event
times"* has a concrete, counted source: **21 neuron-subjects × 12 epochs = 252
bodies**, sitting today on `acquisition_epoch` (the class `element_epoch`
migrates to 1:1).

**WHY THE MIGRATOR DOES NOT LAND IT, in two facts rather than one.** The first is
the one this plan would have predicted; the second is not.

  1. `jRecordingObservation` is called from `+migrators_j/element.m:118` behind
     `if isDirect`, and the file says why at `:111-113` — *"spike trains ride
     with the ensemble model and its NDI second pass, not here"*. So a derived
     element gets no observation at all.
  2. **`'spikes'` is not in the modality map**, so even reversing that gate would
     emit nothing: `grep -n "spikes"` over
     `+migrators_j/private/jRecordingModality.m` returns ONE hit, a comment at
     `:157`. The key falls to `otherwise` → `disposition = 'unresolved'` →
     Guard A.

**THE ROUTE IS NOW DECIDED AND THE SIGNATURE IS IN THE OTHER DOCUMENT** —
`did_v2_epoch_plan.md`, "AMENDMENT 1 to the #60 scoping walkthrough",
`TEAM-SIGN-OFF [epoch]` 2026-08-17: the 252 attach to the neuron-subject's
spike-time observation per THIS plan's 2026-08-06 signature, not to a
raw-recording observation, and `acquisition_epoch` stays the carrier until the
second pass lands. Recorded here as a cross-reference so a reader who arrives at
task 1 from this side finds it; the signature is deliberately NOT duplicated,
because two copies of one decision agree by coincidence until something checks
them.

**WHAT TASK 1 STILL CANNOT BE BUILT AGAINST, and it is a class that does not
exist.** This plan names the host as *"a spike-time `subject_observation` of that
neuron"*. `subject_observation` is ABSTRACT — `+did2/+schema/cache.m` raises
`did2:validation:abstractInstantiation` for any document naming it — and of the
33 concrete `*_observation` classes (`DENOMINATOR: 249 json file(s) under
schemas/V_eta/ read`) **none carries event times**. `count_observation` is the
neighbour, used by `jrclust_clusters` for its integer label series, but a spike
TIME is not a count. Open work, `did_v2_OPEN_WORK.md` row #117.

**AND ONE CONSTRAINT ON WHATEVER IS BUILT:** `element_epoch`'s `.vhsb` is a
GENERIC `(timepoints, datapoints)` series — `+ndi/+element/timeseries.m:274`
writes both, for any derived element type — so the fold must key on element
`type`, not assume spikes.


TEAM-SIGN-OFF [spike train leaf]: jess@walthamdatascience.com / 2026-08-17 -- a per-neuron spike train is a `time_observation` (the leaf formerly `duration_observation`; see TEAM-SIGN-OFF [time dtype], did_v2_tenet_audit.md, same day) with `subject_statement.variable` = spike. The SPIKE TIMES ARE THE VALUE -- an array of `time` cells, each an offset from the statement's own anchor (`time_reference_1` -> a `relative_reference` -> the minted `epoch`) -- and the body's axis is a bare regular index. NO NEW CLASS is minted anywhere. This closes deferred build task 1 of this plan ("confirm the element migrator already lands this for 'spikes' elements; if not, add it" -- the confirmation ran 2026-08-17 and the answer is no) and it closes did_v2_OPEN_WORK.md row #117.

WHY THE TIMES ARE THE VALUE AND NOT THE AXIS, since the plan's own text says "event times to a sampled_body" and both readings fit that phrase. The alternative was `logical_observation` -- times as an irregular time AXIS, value an array of N `true`. Both encodings carry exactly one uninformative slot, but they do not cost the same: a regular index axis is `origin + spacing + n`, three numbers regardless of N, while N booleans is O(N) on every spike of every neuron. The precedent settles the rest: `relative_reference.value.start` is an anchor OFFSET typed with this same composite, so "an offset whose anchor is named elsewhere on the document" is a shape the model already uses, not a new one.

WHAT WAS REJECTED, and why it is recorded rather than dropped -- Claude proposed minting an `event` data_type or an undimensioned `event_observation`, TWICE, and both violate T12's first escape and the rule stated in TEAM-SIGN-OFF [logical_observation] (2026-08-12): a data_type names the KIND of value, `variable` names what it is about. "Event" is a kind of thing. The tell was available and missed both times: nobody could say what `event.value` would hold.

ACCEPTED COST, stated rather than discovered later: the ensemble's combined marked point process stores `(times, neuronIndex)` with times on the AXIS and the index as the value, because there the mark is real. So the source (times in the value) and the derived cache (times on the axis) use different encodings, and the "losslessly inter-convertible, merge-with-labels / group-by-id" relationship this plan signs is a RE-ENCODING rather than a regroup. That is accepted knowingly: paying O(N) on every archival train to keep a cache conversion symmetric is the worse trade.

NOT COVERED BY THIS SIGNATURE: (a) whether JRCLUST -- which wrote 20211116's 21 neurons and has NO importer in NDI-matlab -- put anything meaningful in the value column of its `.vhsb`; the two in-tree sorters write `ones(size(spike_times))` and NDI's own per-neuron API takes "a vector of spike times", so the model says there is nothing there, but no `.vhsb` was read (0 exist in the authoring container). A JRCLUST train carrying real per-spike amplitudes would be a departure from NDI's model, and would make the value slot genuinely occupied. (b) The BUILD, which is blocked on `axes[]` (#45) exactly as `valid_interval` is.


RE-DERIVED 2026-09-22 (#67 calculator restructure + sibling drift, `check_prose_counts`): 260 json file(s) under schemas/V_eta. Re-derive rather than quote; #67 added `calculator` + `runtime_environment` + the `tuning_curve`/`tuning_curve_calculation` families (11 new classes total), and NDI `origin/main` gained 11 templates (gene-expression family + demoNDISeries pair + fileReference).

RE-DERIVED 2026-09-23 (spatial-transcriptomics family landed via #64 commit `71298fd`, `check_prose_counts`): **268 json file(s) under `schemas/V_eta`** (was 260; +8 spatial-transcriptomics classes). Re-derive with `python3 tools/check_prose_counts.py`, do not quote directly.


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

RE-DERIVED 2026-10-03 (did-schema PR #86: the `humidity` composite, its `humidity_observation` leaf, and the `length_calculation`, `velocity_calculation` and `intensity_calculation` leaves, for the Haley import's stages 9-10; `check_prose_counts` re-derives all nouns): **217 distinct V_eta class names** (was 212); **223 json file(s) under `schemas/V_eta/`** (was 218). Re-derive with `check_prose_counts`, do not quote these directly.

RE-DERIVED 2026-10-04 (the tenet audit, did-schema PR #87: `humidity` moved under `data_type`, where #86 should have put it; `check_prose_counts` re-derives all nouns): **46 direct subclasses** of `data_type` (was 45; +`humidity`). Re-derive with `check_prose_counts`, do not quote these directly.

RE-DERIVED 2026-10-04 (`timed_sequence` becomes `item`, signed in `did_v2_study_plan.md`: the class and its manipulation leaf renamed, plus the new `item_calculation` leaf; `check_prose_counts` re-derives all nouns): **218 distinct V_eta class names** (was 217); **224 json file(s) under `schemas/V_eta/`** (was 223). Re-derive with `check_prose_counts`, do not quote these directly.

RE-DERIVED 2026-10-05 (the `time_calculation` and `acceleration_calculation` leaves, for the Haley import's stage 11; `check_prose_counts` re-derives all nouns): **220 distinct V_eta class names** (was 218); **226 json file(s) under `schemas/V_eta/`** (was 224). Re-derive with `check_prose_counts`, do not quote these directly.

RE-DERIVED 2026-10-08 (one `entity` class and statements by composition, a PROPOSAL built ahead of signature, `did_v2_entity_composition_plan.md`; `check_prose_counts` re-derives all nouns): **47 direct subclasses** of `value` (`data_type` until 2026-10-08; was 46, +`text`); classes compared: 72 (in `check_tombstones.py --enforce`); **166 distinct V_eta class names** (was 220; -42 join leaves, -13 entity classes, +`text`); **172 json file(s) under `schemas/V_eta/`** (was 226). Re-derive with `check_prose_counts`, do not quote these directly.

RE-DERIVED 2026-10-08 (every v1 calculator keeps its named class, Jess; `check_prose_counts` re-derives all nouns): **169 distinct V_eta class names** (was 166; +`contrast_sensitivity_calculation`, `receptive_field_calculation`, `speed_tuning_calculation`); **175 json file(s) under `schemas/V_eta/`** (was 172). Re-derive with `check_prose_counts`, do not quote these directly.

RE-DERIVED 2026-10-09 (`linked_session`, a PROPOSAL built ahead of signature in `draft/`, `did_v2_linked_session_plan.md`; `check_prose_counts` re-derives all nouns): **170 distinct V_eta class names** (was 169); **176 json file(s) under `schemas/V_eta/`** (was 175). Re-derive with `check_prose_counts`, do not quote these directly.

RE-DERIVED 2026-10-14 (NDI-matlab#979 merged `lightsheetZarrPyramid` and `lightsheetZarrLevel` into NDI `origin/main`, restated here as v1 tombstones `lightsheet_zarr_pyramid` / `lightsheet_zarr_level`; `check_prose_counts` re-derives all nouns): **172 distinct V_eta class names** (was 170); **178 json file(s) under `schemas/V_eta/`** (was 176). Re-derive with `check_prose_counts`, do not quote these directly.

RE-DERIVED 2026-10-20 (the term registry, tenet T19, `did_v2_term_registry_plan.md`; `check_prose_counts` re-derives all nouns): **179 json file(s) under `schemas/V_eta/`** (was 178; +`stable/term_registry_meta.json`, a meta file, so the class count is unchanged). Re-derive with `check_prose_counts`, do not quote these directly.

RE-DERIVED 2026-10-21 (one `method` shape and `visual_grating` deleted, a PROPOSAL built ahead of signature, `did_v2_method_plan.md`; `check_prose_counts` re-derives all nouns): **170 distinct V_eta class names** (was 172); **177 json file(s) under `schemas/V_eta/`** (was 179; -`visual_grating`, -`spatial_frequency`, `method_parameters` renamed `method`). Re-derive with `check_prose_counts`, do not quote these directly.

RE-DERIVED 2026-10-22 (the `irradiance` value kind, Jess Haley [irradiance], did_v2_data_body_model_plan.md; `check_prose_counts` re-derives all nouns): **171 distinct V_eta class names** (was 170); **178 json file(s) under `schemas/V_eta/`** (was 177). Re-derive with `check_prose_counts`, do not quote these directly.

## 2026-10-22 -- tenet audit

Decided by Jess Haley, 2026-10-22 [ensemble retired]: the `ensemble` class is retired. A v1 ensemble migrates per did_v2_migration_targets.json `ensemble.how`: a group entity, `member_of` per neuron carrying `order` (column order) and its epoch, and per-neuron spike times in a `sampled_body` (answer "a"). Built: index.json disposition `retire` (the class stays as the v1 source tombstone); the migration itself is NDI's second pass.

Decided by Jess Haley, 2026-10-22 [no ensemble cache]: the combined (times, neuron-id) array is not kept as a cache; NDI rebuilds it on read from the per-neuron trains, so no data body carries an `is_cache` marker. This replaces the cache clause of TEAM-SIGN-OFF [ensemble] (2026-08-06); the per-neuron trains stay the primary data. A v1 ensemble's combined bytes are dropped only after every member neuron's train is verified present for that epoch (answer "b"; no corpus contains an ensemble). Built: NDI-matlab b72da8051 (ensemble rebuilt on read, no cache edge), DID-matlab a94ed79 (combined-bytes acquisition_epoch kept only while unverified).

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
