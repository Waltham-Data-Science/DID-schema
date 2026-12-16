#!/usr/bin/env python3
"""The record the V_eta builder left behind: the data tools still read.

Until 2026-10-21 `tools/build_v_eta.py` rebuilt `schemas/did_v2/` from V_zeta by
replaying ~43 dated sections, and several tools parsed literals out of its
source (RENAME, `_DELETE_PHASE8`, ...). The built JSON is now the source
(OPEN_WORK #128, Jess Haley 2026-10-21) and `tools/validate_v_eta.py` checks
it. The literals the other tools read moved here, unchanged, in the same
`NAME = {` ... `}` layout so the readers that parse them (check_tombstones,
check_prose_counts, the census tests) still can.

Captured by running the last builder (a6d8744) and reading its globals, so
every value is what the build used, including RENAME's loop-added rows.
Nothing here is a decision; each set records one the builder applied.
"""

TIERS = ["stable", "draft", "deprecated"]

# basenames under a tier that are meta files, not document classes
META_FILES = {
    "CURIE_lookups_meta.json",
    "binding_registry_meta.json",
    "class_disposition_meta.json",
    "did_schema_meta.json",
    "ndi_reserved_keys.json",
    "quantity_list_meta.json",
    "term_registry_meta.json",
}

# did_v1 / V_zeta class name -> the V_eta class it became (section 1 of the builder)
RENAME = {
    # [flat document layout is the target] (did_v2_go_forward_class_audit.md): the root class is `document`
    "base": "document",
    # [purpose class] / [purpose renamed now] (did_v2_go_forward_class_audit.md)
    "interaction_purpose": "purpose",
    # [acquisition configuration renamed] (did_v2_standing_wiring_plan.md)
    "acquisition_system": "acquisition_configuration",
    "observation": "subject_observation",
    "manipulation": "subject_manipulation",
    "categorical_observation": "term_observation",
    "award": "funding",
    "scalar_mass": "mass",
    "scalar_mass_observation": "mass_observation",
    "scalar_length": "length",
    "scalar_length_observation": "length_observation",
    "scalar_volume": "volume",
    "scalar_volume_observation": "volume_observation",
    "scalar_duration": "time",
    "scalar_duration_observation": "time_observation",
    "scalar_temperature": "temperature",
    "scalar_temperature_observation": "temperature_observation",
    "scalar_pressure": "pressure",
    "scalar_pressure_observation": "pressure_observation",
    "scalar_frequency": "frequency",
    "scalar_frequency_observation": "frequency_observation",
    "scalar_voltage": "voltage",
    "scalar_voltage_observation": "voltage_observation",
    "scalar_current": "current",
    "scalar_current_observation": "current_observation",
    "scalar_concentration": "concentration",
    "scalar_concentration_observation": "concentration_observation",
    "scalar_count": "count",
    "scalar_count_observation": "count_observation",
    "scalar_score": "score",
    "scalar_score_observation": "score_observation",
}

# did_v1 SOURCE tombstones physically removed because a completed migrator
# consumes every document (phase 8; CLAUDE.md)
_DELETE_PHASE8 = {
    "contrast_sensitivity_calc",
    "contrast_tuning",
    "contrast_tuning_calc",
    "dataseries_observation",
    "imageseries_observation",
    "oridirtuning_calc",
    "orientation_direction_tuning",
    "spatial_frequency_tuning",
    "spatial_frequency_tuning_calc",
    "speed_tuning",
    "speed_tuning_calc",
    "subject_group",
    "temporal_frequency_tuning",
    "temporal_frequency_tuning_calc",
    "timeseries_observation",
    "treatment",
    "treatment_drug",
    "treatment_transfer",
    "tuningcurve_calc",
    "virus_injection",
}

# classes deleted because they had no did_v1 provenance (V_alpha inventions)
_DELETE_NO_V1_PROVENANCE = {
    "dataseries_channel_map",
    "directory",
    "epoch_bounded_reference",
    "epoch_relative_reference",
    "event_bounded_reference",
    "event_relative_reference",
    "image_observation",
    "session_bounded_reference",
    "session_relative_reference",
    "utc_reference",
    "zarr",
}

# direction leaves deleted as unused (#73 review item 50)
_DELETE_UNUSED_LEAVES = {
    "acceleration_assertion",
    "angle_assertion",
    "angle_observation",
    "angular_velocity_assertion",
    "angular_velocity_observation",
    "area_assertion",
    "area_observation",
    "capacitance_assertion",
    "capacitance_observation",
    "charge_assertion",
    "charge_observation",
    "concentration_assertion",
    "concentration_manipulation",
    "conductance_assertion",
    "conductance_observation",
    "count_assertion",
    "current_assertion",
    "current_manipulation",
    "energy_assertion",
    "energy_observation",
    "force_assertion",
    "force_manipulation",
    "force_observation",
    "formulation_manipulation",
    "frequency_assertion",
    "frequency_manipulation",
    "gain_assertion",
    "gain_observation",
    "image_manipulation",
    "intensity_assertion",
    "intensity_manipulation",
    "length_assertion",
    "logical_observation",
    "mass_assertion",
    "ph_assertion",
    "ph_observation",
    "power_assertion",
    "power_observation",
    "pressure_assertion",
    "pressure_manipulation",
    "resistance_assertion",
    "resistance_observation",
    "score_assertion",
    "substance_amount_assertion",
    "substance_amount_observation",
    "temperature_assertion",
    "time_assertion",
    "velocity_assertion",
    "voltage_assertion",
    "voltage_manipulation",
    "volume_assertion",
}

# v1 classes CARRIED WHOLE AS v1 by decision: the carry register's rows, not a
# list kept here. Decided by Jess Haley, 2026-12-15 [the carry register lists v1
# passthroughs] (did_v2_go_forward_class_audit.md; did-schema #534 item 5): the
# `CARRIED_AS_V1` list that stood here (3 classes) is deleted, and the tools
# derive the list from schemas/registry/did_v2_carry_register.json: every row
# whose `when` starts "always", one of whose `fields` is the whole document, and
# whose kind is `awaiting_home`. A class the corpora hold is then not done
# ([generic migration means every class is settled] (2)); one they do not hold
# is deferred ([corpora first]). coverage.py reads it as a carried class (its
# corpus verdict from tools/corpus_class_census.json); ndi_required_stamp.py as
# the cause `carried_as_v1`, not the genuine hole.
CARRY_REGISTER_PATH = ("schemas", "registry", "did_v2_carry_register.json")


def carried_as_v1(register=None):
    """{v1_class: row} for the classes the carry register carries whole as v1.

    REGISTER is the parsed register (a dict with `rows`); None reads it from
    the repository. A row counts when all of these hold, read from the row:
      * its `when` starts "always" (not a conditional carry);
      * one of its `fields` is the whole document;
      * its kind is `awaiting_home` (v2 should hold it and does not yet).
    A class with two such rows keeps the first (register order). The row is
    returned as the register holds it (`id`, `decision`, `issue`, `home`, ...).
    """
    if register is None:
        import json
        import os
        path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                            *CARRY_REGISTER_PATH)
        with open(path) as fh:
            register = json.load(fh)
    out = {}
    for r in (register or {}).get("rows", []):
        if not isinstance(r, dict):
            continue
        if (str(r.get("when", "")).startswith("always")
                and any("whole document" in str(f) for f in r.get("fields", []))
                and r.get("kind") == "awaiting_home"
                and r.get("v1_class") and r.get("v1_class") != "*"):
            out.setdefault(r["v1_class"], r)
    return out


# EVERY class name the builder deleted (os.remove'd) and that is not in the
# tree today. validate_v_eta.py fails if one comes back: re-adding a retired
# name is a decision, made by deleting it from this set in the same change.
RETIRED_CLASSES = {
    # persist class retired 2026-12-16 ([contrast sensitivity is its calculator's
    # shape], Jess Haley, did_v2_go_forward_class_audit.md; did-schema #591): the
    # `contrast_sensitivity` value kind, used only by contrast_sensitivity_calculation,
    # retires into it; the calculation takes `value` directly and declares the
    # `contrast_sensitivity` cell itself, as the other named calculators declare
    # their results ([one real class per calculator]).
    "contrast_sensitivity",
    # retire classes deleted 2026-12-15 ([configuration shape removed], Jess
    # Haley, 2026-12-15, did_v2_go_forward_class_audit.md; [retired classes
    # leave V2] steps (1)-(3)): the configuration shape retired by [DAQ setup
    # is statements about the rig] and [clock alignment setup is statements
    # about the rigs] (2026-12-10). The siblings' writers and tests went first
    # (DID-matlab #666, NDI-matlab #1420); a rig is its device entity and the
    # facts stated about it.
    "acquisition_configuration",
    "acquisition_reader",
    "epoch_file_pattern",
    "epoch_parameter_reader",
    "clock_alignment_configuration",
    "clock_alignment_policy",
    # retire class deleted 2026-12-13 ([purpose retires], Jess Haley, 2026-12-11,
    # did_v2_go_forward_class_audit.md; [retired classes leave V2]): a study's or
    # dataset's purpose is a term assertion on that entity. Its last sibling
    # reader, DID-matlab deriveSessionMembership, stopped reading it (DID-matlab #656).
    "purpose",
    # persist class retired 2026-12-11 ([receptive field value retires], Jess Haley,
    # did_v2_go_forward_class_audit.md): the empty `receptive_field` value kind retires
    # into `receptive_field_calculation`, which holds the Hartley reverse-correlation
    # result (in its sampled_body planes) under [one real class per calculator].
    "receptive_field",
    # persist classes retired 2026-12-02 ([old time classes retire as the new
    # value lands], Jess Haley, did_v2_go_forward_class_audit.md; did-schema
    # #306): one change declares `time_reference.value` and retires both, so
    # the schema never holds two time shapes. It lands after DID-matlab's
    # writers write the new shape ([each time writer writes the new shape],
    # DID-matlab #580) and its rule interaction_has_time (DID-matlab #577);
    # DID-matlab reads both shapes since #575 (timeReferenceView).
    "absolute_time_reference",
    "relative_time_reference",
    # the last eleven retire classes, deleted 2026-11-19 ([retired classes
    # leave V2] step 3, [one folder, final classes only], [retire check now]):
    # at DID-matlab V2 f79dd21a no v1 document passes through the generic
    # migration under one -- app, calculator, epochid, stimulus_response and
    # stimulus_response_scalar_parameters standing alone are carried whole
    # (PARENT_ONLY_CLASSES, carry-100; the NDIcalc-vis-matlab
    # contrast_sensitivity mock's stimulus_response_scalar_parameters among
    # them); daqreader and filenavigator convert or carry (carry-100/130/132);
    # stimulus_presentation is carried for NDI's second pass (carry-045);
    # daqreader_epochdata_ingested and daqreader_image_epochdata_ingested are
    # handed on as v1 (HAND_ON_CLASSES, the epoch_id lift too since #491);
    # acquisition_epoch is written by nothing since element_epoch is handed on
    # as v1 (#481) -- and the builder refuses a retire class in the migration
    # (#491). No DID-matlab or NDI-matlab V2 code builds one or reads its
    # file; NDI-matlab's CI assembly has left all eleven out since #1273.
    "acquisition_epoch",
    "app",
    "calculator",
    "daqreader",
    "daqreader_epochdata_ingested",
    "daqreader_image_epochdata_ingested",
    "epochid",
    "filenavigator",
    "stimulus_presentation",
    "stimulus_response",
    "stimulus_response_scalar_parameters",
    # retire classes deleted 2026-11-03 ([handed-on are v1 as written], Jess
    # Haley, did_v2_go_forward_class_audit.md): since DID-matlab #374
    # (da487311) pass 1 hands these on exactly as v1 wrote them, stamped did_v1,
    # never checked against v2; a DID-matlab probe run with the five files left
    # out (41568516626) changed nothing in JH and 20211116 and quarantined only
    # documents of the still-read daqreader_epochdata_ingested in B and Dab.
    "syncrule",
    "epochfiles_ingested",
    "stimulus_response_scalar",
    "stimulus_response_scalar_parameters_basic",
    "openminds",
    # persist class retired 2026-11-01 ([probe wiring is a relation], Jess
    # Haley, did_v2_go_forward_class_audit.md): a probe's wiring is a
    # `connected to` directed_relation to its acquisition_system, one condition
    # per channel type, and a recording names its system by
    # `acquisition_system_id`. DID-matlab and NDI-matlab write and read the new
    # shape first (DID-matlab #354, NDI-matlab #1135); NDI still reads the old
    # documents of a session migrated before.
    "acquisition_channels",
    # retire classes deleted 2026-11-02 ([ensemble and generic_file checked as
    # v1]): since DID-matlab #351 (dac31a67) pass 1 hands a v1 `ensemble` or
    # `generic_file` on unchanged, checked against NDI's own v1 template and
    # stamped did_v1, never validated against v2; NDI's second pass
    # (ensembleMembership) and DID-matlab's foldGenericFiles convert them from
    # that v1 document. DID-matlab #366 removed the one test that read the
    # generic_file file; no DID-matlab or NDI-matlab code reads either file.
    "ensemble",
    "generic_file",
    # retire class deleted 2026-11-01 ([one folder, final classes only]): in
    # DID-matlab V2 (#355) every openminds_stimulus that passes its guards is
    # carried whole as v1 with a note (carry-165, [v1 passthroughs accepted]),
    # stamped did_v1 and never validated against v2; NDI's second pass reads it
    # from the v1 input (sliceTetanus). No sibling reads its file.
    "openminds_stimulus",
    # retire class deleted 2026-11-01 ([one folder, final classes only]): in
    # DID-matlab V2 161f3d40 a v1 valid_interval has no migrator and is carried
    # whole as v1 by did2.convert.noMigratorCarryRows (carry-164), stamped
    # did_v1 and never validated against v2. DID-matlab #353 removed the one
    # test that read its file; no DID-matlab or NDI-matlab code reads it.
    "valid_interval",
    # retire class deleted 2026-11-01 ([one folder, final classes only]): in
    # DID-matlab V2 a78299d8 (the lock) every path of control_stimulus_ids
    # carries the document whole as v1 with a note (carry-152), stamped did_v1
    # and never validated against v2. No DID-matlab or NDI-matlab code reads
    # its file.
    "control_stimulus_ids",
    # retire classes deleted 2026-10-31 ([retire check now]): no v1 document
    # passes through under them in DID-matlab V2 a78299d8 (hartley_calc converts,
    # carries with a note or quarantines; a standalone ngrid is carried; the
    # other two are v1 superclass blocks with no documents of their own), and
    # no sibling reads their files
    "hartley_calc",
    "hartley_reverse_correlation",
    "ngrid",
    "reverse_correlation",
    # retire classes deleted 2026-10-30, second batch ([one folder, final
    # classes only]): DID-matlab #308 and #309 made its tests independent of
    # the files; daqmetadatareader and ontology_table_row were kept only as
    # edge targets of daqmetadatareader_epochdata_ingested and ontology_image
    "binaryseries_parameters",
    "daqmetadatareader",
    "daqmetadatareader_epochdata_ingested",
    "ontology_image",
    "ontology_label",
    "ontology_table_row",
    # [linked_session withdrawn] (did_v2_linked_session_plan.md): no writer makes
    # one after NDI-matlab 915bbb3 (#1103); NDI reads an older one as a fallback
    "linked_session",
    # retire classes deleted 2026-10-30 ([one folder, final classes only]): an
    # audit of DID-matlab V2 3c6c4d70 and NDI-matlab V2 3e0a2ca8 found every
    # migrator path converts or carries with a note, and nothing reads the file
    "daqsystem",
    "distance_metadata",
    "electrode_offset_voltage",
    "element",
    "filter",   # a block of pyraview only: no NDI writer makes one alone
    "fitcurve",
    "jrclust_clusters",
    "kiasort_clusters",
    "kilosort_clusters",
    "measurement",
    "neuron_extracellular",
    "oneepoch",
    "openminds_element",
    "openminds_subject",
    "position_metadata",
    "probe_geometry",
    "probe_location",
    "pyraview",
    "simple_calc",
    "site2channelmap",
    "sorting_parameters",
    "spike_clusters",
    "spike_extraction_parameters",
    "spike_extraction_parameters_modification",
    "spikewaves",
    "stimulus_parameter",
    "subjectmeasurement",
    "syncgraph",
    "syncrule_mapping",
    "vmneuralresponseresiduals",
    "vmspikefilteringparameters",
    "vmspikefit",
    "vmspikesummary",
    # retire classes deleted 2026-10-29 ([one folder, final classes only]): each is
    # always carried as v1, keeps its v1 camelCase name, or is abstract, and
    # nothing in DID-matlab or NDI-matlab V2 reads the v2 file
    "binnedspikeratevm",
    "tuning_fit",
    "file_reference",
    "cell_type_labels",
    "gene_expression",
    "spatial_gene_expression_pyramid",
    "gene_list",
    "gene_list_mapping",
    "spatial_gene_expression_cells",
    "spatial_gene_expression_tiles",
    "spike_interface_sorting_outputs",
    # the eight did_v1 tombstones deleted 2026-10-28 ([carried v1 validates
    # against NDI templates]); their documents are carried as v1
    "image", "image_collection", "image_stack", "image_stack_parameters",
    "lightsheet_zarr_level", "lightsheet_zarr_pyramid", "projectvar",
    "stimulus_parameter_table",
    "acceleration_assertion",
    "acceleration_calculation",
    "acceleration_observation",
    "angle_assertion",
    "angle_observation",
    "angular_velocity_assertion",
    "angular_velocity_observation",
    "annotation",
    "area_assertion",
    "area_calculation",
    "area_observation",
    "bath",
    "biological_transfer",
    "capacitance_assertion",
    "capacitance_observation",
    "categorical_observation",
    "charge_assertion",
    "charge_observation",
    "concentration_assertion",
    "concentration_manipulation",
    "concentration_observation",
    "conductance_assertion",
    "conductance_observation",
    "contrast_sensitivity_calc",
    "contrast_tuning",
    "contrast_tuning_calc",
    "count_assertion",
    "count_calculation",
    "count_observation",
    "current_assertion",
    "current_manipulation",
    "current_observation",
    "daqreader_mfdaq_epochdata_ingested",
    "daqreader_ndr",
    "data_type",
    "dataseries_channel_map",
    "dataseries_data",
    "dataseries_observation",
    "dataseries_pyramid",
    "dataset",
    "dataset_remote",
    "dataset_session_info",
    "date_assertion",
    "demo_ndi",
    "demo_ndi_mock",
    "derivation",
    "directory",
    "dose_manipulation",
    "element_epoch",
    "energy_assertion",
    "energy_observation",
    "ephys_zarr",
    "epoch",
    "epoch_bounded_reference",
    "epoch_relative_reference",
    "epochclocktimes",
    "event_bounded_reference",
    "event_relative_reference",
    "expression_matrix_data",
    "expression_matrix_data_cellranger_h5",
    "expression_matrix_data_counts_table",
    "expression_matrix_data_dia_report",
    "expression_matrix_data_gef",
    "expression_matrix_data_gem",
    "expression_matrix_data_h5ad",
    "expression_matrix_data_imzml",
    "expression_matrix_data_loom",
    "expression_matrix_data_maxquant",
    "expression_matrix_data_mtx",
    "expression_matrix_data_mzml",
    "expression_matrix_data_mztab",
    "expression_matrix_data_visium",
    "expression_observation",
    "force_assertion",
    "force_manipulation",
    "force_observation",
    "formulation_manipulation",
    "frequency_assertion",
    "frequency_filter",  # [filters are methods], Jess Haley 2026-10-22: a v2 invention, deleted with no tombstone
    "frequency_manipulation",
    "frequency_observation",
    "funding",
    "gain_assertion",
    "gain_observation",
    "generic_manipulation",
    "generic_scalar",
    "generic_scalar_manipulation",
    "generic_scalar_observation",
    "group_assignment",
    "harmonic_component_calculation",
    "humidity_observation",
    "image_manipulation",
    "image_observation",
    "image_zarr",
    "imageseries_data",
    "imageseries_observation",
    "injection",
    "instrument",
    "intensity_assertion",
    "intensity_calculation",
    "intensity_manipulation",
    "intensity_observation",
    "item_calculation",
    "item_manipulation",
    "label_calculation",
    "length_assertion",
    "length_calculation",
    "length_observation",
    "logical_observation",
    "mass_assertion",
    "mass_observation",
    "metadata_editor",
    "method_parameters",
    "mock",
    "model_fit_calculation",
    "organization",
    "oridirtuning_calc",
    "orientation_direction_tuning",
    "person",
    "ph_assertion",
    "ph_observation",
    "pharmacological_manipulation",
    "placement",
    "position_calculation",
    "position_observation",
    "power_assertion",
    "power_observation",
    "pressure_assertion",
    "pressure_manipulation",
    "pressure_observation",
    "product",
    "publication",
    "reference_annotation_data",
    "reference_annotation_data_gff3",
    "reference_annotation_data_gtf",
    "reference_data",
    "reference_sequence_data",
    "reference_sequence_data_fasta_genome",
    "reference_sequence_data_fasta_protein",
    "reference_sequence_data_fasta_transcriptome",
    "resistance_assertion",
    "resistance_observation",
    "scalar_concentration",
    "scalar_concentration_observation",
    "scalar_count",
    "scalar_count_observation",
    "scalar_current",
    "scalar_current_observation",
    "scalar_duration",
    "scalar_duration_observation",
    "scalar_frequency",
    "scalar_frequency_observation",
    "scalar_length",
    "scalar_length_observation",
    "scalar_manipulation",
    "scalar_mass",
    "scalar_mass_observation",
    "scalar_observation",
    "scalar_pressure",
    "scalar_pressure_observation",
    "scalar_score",
    "scalar_score_observation",
    "scalar_temperature",
    "scalar_temperature_observation",
    "scalar_temperature_observation_series",
    "scalar_voltage",
    "scalar_voltage_observation",
    "scalar_volume",
    "scalar_volume_observation",
    "score_assertion",
    "score_calculation",
    "score_observation",
    "sequence_read_data",
    "sequence_read_data_bam",
    "sequence_read_data_cram",
    "sequence_read_data_fastq",
    "session",
    "session_bounded_reference",
    "session_extent",
    "session_in_a_dataset",
    "session_relative_reference",
    "software",
    "spatial_expression_observation",
    "spatial_frequency_tuning",
    "spatial_frequency_tuning_calc",
    "speed_tuning",
    "speed_tuning_calc",
    "stimulus_approach",
    "stimulus_bath",
    "stimulus_manipulation",
    "stimulus_tuningcurve",
    "strain",
    "study",
    "subject",
    "subject_assertion",
    "subject_calculation",
    "subject_group",
    "subject_interaction",
    "subject_manipulation",
    "subject_observation",
    "subject_statement",
    "substance_amount_assertion",
    "substance_amount_observation",
    "temperature_assertion",
    "temperature_manipulation",
    "temperature_observation",
    "temporal_frequency_tuning",
    "temporal_frequency_tuning_calc",
    "term_assertion",
    "term_calculation",
    "term_manipulation",
    "term_observation",
    "time_assertion",
    "time_calculation",
    "time_observation",
    "timed_sequence",
    "timed_sequence_manipulation",
    "timeseries_data",
    "timeseries_data_binary",
    "timeseries_data_csv",
    "timeseries_data_edf",
    "timeseries_observation",
    "treatment",
    "treatment_drug",
    "treatment_transfer",
    "tuningcurve_calc",
    "utc_reference",
    "utc_reference_grid",
    "velocity_assertion",
    "velocity_calculation",
    "velocity_observation",
    "virus_injection",
    "voltage_assertion",
    "voltage_calculation",
    "voltage_manipulation",
    "voltage_observation",
    "volume_assertion",
    "volume_observation",
    "web_resource",
    "zarr",
}

# edge names retired with their class; validate_v_eta.py fails if one is declared
RETIRED_EDGES = {
    "filter_id",  # [filters are methods], Jess Haley 2026-10-22: a body's filter_id became method_id
    "method_parameters_id",
}

# the three v1 tombstone edge families that keep their `_#` name (T15 exempts them)
T15_V1_FAMILIES = {
    "daqmetadatareader_id_#",
    "neuron_id_#",
    "syncrule_id_#",
}

# (class, edge) pairs that may redeclare an inherited edge: v1 tombstones restated
# verbatim from NDI (audit 2 D12)
A2_V1_REDECLARED = {
    ("daqreader_image_epochdata_ingested", "daqreader_id"),
    ("image_stack", "document_id"),
}

# the blank-value ladder's char-only types (DID-matlab cache.m validateTypeShape):
# a field of one of these types has a TEXT blank and default
_CHARLIKE_BLANK_TYPES = ("char", "string", "did_uid", "timestamp", "date")

# the CRediT contributor roles bound on directed_relation.roles (study plan)
CREDIT_ROLES = (
    "conceptualization",
    "data curation",
    "formal analysis",
    "funding acquisition",
    "investigation",
    "methodology",
    "project administration",
    "resources",
    "software",
    "supervision",
    "validation",
    "visualization",
    "writing - original draft",
    "writing - review & editing",
    "corresponding author",
)

# every *.json basename (stem) under the deleted schemas/V_zeta tree, recursively:
# the base V_eta was copied from. tools/coverage.py reads it to tell a v1 class V_zeta
# reviewed (and chose to dissolve) from one the migration never saw. Captured
# 2026-10-21 when V_alpha..V_zeta were deleted (OPEN_WORK #128).
VZETA_CLASSES = {
    "CURIE_lookups_meta",
    "annotation",
    "app",
    "base",
    "bath",
    "binaryseries_parameters",
    "binnedspikeratevm",
    "biological_transfer",
    "calculator",
    "categorical_observation",
    "contrast_sensitivity_calc",
    "contrast_tuning",
    "contrast_tuning_calc",
    "control_stimulus_ids",
    "daqmetadatareader",
    "daqmetadatareader_epochdata_ingested",
    "daqreader",
    "daqreader_epochdata_ingested",
    "daqreader_image_epochdata_ingested",
    "daqreader_mfdaq_epochdata_ingested",
    "daqreader_ndr",
    "daqsystem",
    "dataseries_channel_map",
    "dataseries_data",
    "dataseries_observation",
    "dataseries_pyramid",
    "dataset_remote",
    "dataset_session_info",
    "demo_ndi",
    "demo_ndi_mock",
    "derivation",
    "did_schema_meta",
    "directory",
    "distance_metadata",
    "electrode_offset_voltage",
    "element",
    "element_epoch",
    "ephys_zarr",
    "epoch_bounded_reference",
    "epoch_relative_reference",
    "epochclocktimes",
    "epochfiles_ingested",
    "epochid",
    "event_bounded_reference",
    "event_relative_reference",
    "expression_matrix_data",
    "expression_matrix_data_cellranger_h5",
    "expression_matrix_data_counts_table",
    "expression_matrix_data_dia_report",
    "expression_matrix_data_gef",
    "expression_matrix_data_gem",
    "expression_matrix_data_h5ad",
    "expression_matrix_data_imzml",
    "expression_matrix_data_loom",
    "expression_matrix_data_maxquant",
    "expression_matrix_data_mtx",
    "expression_matrix_data_mzml",
    "expression_matrix_data_mztab",
    "expression_matrix_data_visium",
    "expression_observation",
    "filenavigator",
    "filter",
    "fitcurve",
    "frequency_manipulation",
    "generic_file",
    "generic_manipulation",
    "generic_scalar",
    "generic_scalar_manipulation",
    "generic_scalar_observation",
    "group_assignment",
    "hartley_calc",
    "hartley_reverse_correlation",
    "image",
    "image_collection",
    "image_stack",
    "image_stack_parameters",
    "image_zarr",
    "imageseries_data",
    "imageseries_observation",
    "index",
    "injection",
    "instrument",
    "interaction_purpose",
    "jrclust_clusters",
    "manipulation",
    "measurement",
    "metadata_editor",
    "mock",
    "ndi_reserved_keys",
    "neuron_extracellular",
    "ngrid",
    "observation",
    "oneepoch",
    "ontology_image",
    "ontology_label",
    "ontology_table_row",
    "openminds",
    "openminds_element",
    "openminds_stimulus",
    "openminds_subject",
    "oridirtuning_calc",
    "orientation_direction_tuning",
    "pharmacological_manipulation",
    "placement",
    "position_metadata",
    "pressure_manipulation",
    "probe_geometry",
    "probe_location",
    "projectvar",
    "pyraview",
    "reference_annotation_data",
    "reference_annotation_data_gff3",
    "reference_annotation_data_gtf",
    "reference_data",
    "reference_sequence_data",
    "reference_sequence_data_fasta_genome",
    "reference_sequence_data_fasta_protein",
    "reference_sequence_data_fasta_transcriptome",
    "reverse_correlation",
    "scalar_concentration",
    "scalar_concentration_observation",
    "scalar_count",
    "scalar_count_observation",
    "scalar_current",
    "scalar_current_observation",
    "scalar_duration",
    "scalar_duration_observation",
    "scalar_frequency",
    "scalar_frequency_observation",
    "scalar_length",
    "scalar_length_observation",
    "scalar_manipulation",
    "scalar_mass",
    "scalar_mass_observation",
    "scalar_observation",
    "scalar_pressure",
    "scalar_pressure_observation",
    "scalar_score",
    "scalar_score_observation",
    "scalar_temperature",
    "scalar_temperature_observation",
    "scalar_temperature_observation_series",
    "scalar_voltage",
    "scalar_voltage_observation",
    "scalar_volume",
    "scalar_volume_observation",
    "sequence_read_data",
    "sequence_read_data_bam",
    "sequence_read_data_cram",
    "sequence_read_data_fastq",
    "session",
    "session_extent",
    "session_in_a_dataset",
    "session_relative_reference",
    "simple_calc",
    "site2channelmap",
    "sorting_parameters",
    "spatial_expression_observation",
    "spatial_frequency_tuning",
    "spatial_frequency_tuning_calc",
    "speed_tuning",
    "speed_tuning_calc",
    "spike_clusters",
    "spike_extraction_parameters",
    "spike_extraction_parameters_modification",
    "spike_interface_sorting_outputs",
    "spikewaves",
    "stimulus_approach",
    "stimulus_bath",
    "stimulus_manipulation",
    "stimulus_parameter",
    "stimulus_parameter_table",
    "stimulus_presentation",
    "stimulus_response",
    "stimulus_response_scalar",
    "stimulus_response_scalar_parameters",
    "stimulus_response_scalar_parameters_basic",
    "stimulus_tuningcurve",
    "subject",
    "subject_assertion",
    "subject_group",
    "subject_interaction",
    "syncgraph",
    "syncrule",
    "syncrule_mapping",
    "temperature_manipulation",
    "temporal_frequency_tuning",
    "temporal_frequency_tuning_calc",
    "time_reference",
    "timeseries_data",
    "timeseries_data_binary",
    "timeseries_data_csv",
    "timeseries_data_edf",
    "timeseries_observation",
    "topics",
    "treatment",
    "treatment_drug",
    "treatment_transfer",
    "tuning_fit",
    "tuningcurve_calc",
    "utc_reference",
    "utc_reference_grid",
    "valid_interval",
    "virus_injection",
    "vmneuralresponseresiduals",
    "vmspikefilteringparameters",
    "vmspikefit",
    "vmspikesummary",
    "zarr",
}
