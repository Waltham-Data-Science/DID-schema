import { useEffect, useState } from "react";
import type {
  Binding,
  BindingRegistryMeta,
  BindingShape,
  IndexEntry,
  NodeRef,
  RelationTerm,
} from "./types";
import { loadBindingRegistry } from "./schemaIndex";

interface Props {
  entry: IndexEntry;
}

// Columns shown first (in this order) when a binding carries them; any other keys
// a corpus-derived binding introduces are appended alphabetically so the browser
// keeps rendering new binding shapes without a code change. `kind_defining` and
// `kind_of` are handled specially (a badge on the variable cell), so they are not
// columns here.
const PREFERRED_COLUMNS = [
  "variable",
  "method",
  "class",
  "value_kind",
  "shapes",
  "values",
  "ontology",
  "root_node",
  "notes",
];

// Raw key -> human column header (so the bindings table matches the Title-Case
// headers of the other tables instead of showing raw snake_case keys).
const COLUMN_LABELS: Record<string, string> = {
  variable: "Variable",
  method: "Method",
  class: "Class",
  value_kind: "Value kind",
  shapes: "Shapes (class → value kind)",
  values: "Values",
  ontology: "Ontology",
  root_node: "Root node",
  notes: "Notes",
};

const DASH = "—";

export function BindingRegistry({ entry }: Props) {
  const [reg, setReg] = useState<BindingRegistryMeta | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [showRaw, setShowRaw] = useState(false);

  useEffect(() => {
    let cancelled = false;
    setReg(null);
    setError(null);
    setShowRaw(false);
    loadBindingRegistry(entry)
      .then((r) => !cancelled && setReg(r))
      .catch((e) => !cancelled && setError(String(e)));
    return () => {
      cancelled = true;
    };
  }, [entry.path]);

  if (error) return <div className="detail-error">Error: {error}</div>;
  if (!reg) return <div className="detail-loading">Loading...</div>;

  const bindings = reg.subject_statement_bindings ?? [];
  const relations = reg.relation_bindings ?? [];

  return (
    <div className="detail">
      <header className="detail-header">
        <h2>
          {reg.title ?? "Binding registry"}
          <span className="badge-meta">meta</span>
        </h2>
        {reg.description && (
          <p className="registry-description">
            <RichText text={reg.description} />
          </p>
        )}
        <dl className="detail-meta">
          <dt>Path</dt>
          <dd>
            <code>{entry.path}</code>
          </dd>
        </dl>
      </header>

      <section>
        <h3>
          Subject statement bindings{" "}
          <span className="count-pill">{bindings.length}</span>
        </h3>
        <p className="section-note">
          Each maps a variable (and, on interactions, a method) to the concrete
          statement leaf <code>class</code> that carries the statement
          (e.g. <code>mass_observation</code>, <code>dose_manipulation</code>,{" "}
          <code>term_assertion</code>). The leaf fixes the value type — no{" "}
          <code>value</code> — and a term-valued leaf additionally pins its
          admissible term set (<code>values</code> or an <code>ontology</code>{" "}
          subtree). Rows flagged <span className="flag-tag">subject-defining</span>{" "}
          are the kind ingestion invariant (D9): a subject is expected to carry ≥1
          assertion whose variable matches one. A row whose classes take
          different value kinds lists each pairing in <code>shapes</code>{" "}
          (class → value kind) instead of one <code>class</code> and{" "}
          <code>value_kind</code>.
        </p>
        <BindingTable bindings={bindings} emptyLabel="No bindings declared." />
      </section>


      <section>
        <h3>
          Relation bindings{" "}
          <span className="count-pill">{relations.length}</span>
        </h3>
        <p className="section-note">
          The admissible terms carried on{" "}
          <code>directed_relation.relation</code> /{" "}
          <code>undirected_relation.relation</code> (D6). <code>class</code> pins
          each term to its carrier — <code>directed_relation</code> (asymmetric
          child → parent) or <code>undirected_relation</code> (symmetric members,
          reserved — no undirected term exists yet) — and thus which endpoint types
          and optional fields apply. Abstract endpoint types (<code>entity</code>,{" "}
          <code>subject</code>) mean “any of that genus”; an empty endpoint is
          unconstrained.
        </p>
        {relations.length === 0 ? (
          <p className="muted">No relation terms declared.</p>
        ) : (
          <table className="fields-table">
            <thead>
              <tr>
                <th>Term</th>
                <th>Node</th>
                <th>Class</th>
                <th>Child → Parent types</th>
                <th>Flags</th>
              </tr>
            </thead>
            <tbody>
              {relations.map((r) => (
                <RelationRow key={r.relation.name} term={r} />
              ))}
            </tbody>
          </table>
        )}
      </section>

      {reg.notes && (
        <section>
          <h3>Notes</h3>
          <p className="docline">
            <RichText text={reg.notes} />
          </p>
        </section>
      )}

      <section>
        <button className="btn-secondary" onClick={() => setShowRaw((v) => !v)}>
          {showRaw ? "Hide raw JSON" : "View raw JSON"}
        </button>
        {showRaw && <pre className="raw-json">{JSON.stringify(reg, null, 2)}</pre>}
      </section>
    </div>
  );
}

function BindingTable({
  bindings,
  emptyLabel,
}: {
  bindings: Binding[];
  emptyLabel: string;
}) {
  if (bindings.length === 0) return <p className="muted">{emptyLabel}</p>;
  const columns = bindingKeys(bindings);
  return (
    <table className="fields-table">
      <thead>
        <tr>
          {columns.map((c) => (
            <th key={c}>{COLUMN_LABELS[c] ?? c}</th>
          ))}
        </tr>
      </thead>
      <tbody>
        {bindings.map((b, i) => (
          <tr key={i}>
            {columns.map((c) => (
              <td key={c}>
                <BindingCell value={b[c]} column={c} binding={b} />
              </td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function isNodeRef(v: unknown): v is NodeRef {
  return typeof v === "object" && v !== null && "name" in v;
}

function NodeRefView({ value }: { value: NodeRef }) {
  return (
    <span>
      <code>{value.name}</code>
      {value.node ? <span className="node-curie"> {value.node}</span> : null}
    </span>
  );
}

function BindingCell({
  value,
  column,
  binding,
}: {
  value: unknown;
  column: string;
  binding: Binding;
}) {
  // The variable cell also carries the kind-defining badge.
  if (column === "variable") {
    return (
      <span>
        {isNodeRef(value) ? <NodeRefView value={value} /> : <span className="muted">{DASH}</span>}
        {binding.kind_defining && (
          <span className="flag-tag" title="kind-defining variable (D9): states the kind of this entity type">
            kind of {typeof binding.kind_of === "string" ? binding.kind_of : "?"}
          </span>
        )}
      </span>
    );
  }
  if (value === undefined || value === null || value === "") {
    return <span className="muted">{DASH}</span>;
  }
  if (column === "method" && isNodeRef(value)) {
    return <NodeRefView value={value} />;
  }
  // values are an enumeration of ontology-term NodeRefs (or, defensively, strings).
  if (column === "values" && Array.isArray(value)) {
    return (
      <>
        {value.map((v, i) =>
          isNodeRef(v) ? (
            <span key={i} className="enum-chip" title={v.node || undefined}>
              {v.name}
            </span>
          ) : (
            <span key={i} className="enum-chip">
              {String(v)}
            </span>
          ),
        )}
      </>
    );
  }
  if (column === "class" && (typeof value === "string" || Array.isArray(value))) {
    return <ClassChips value={value as string | string[]} />;
  }
  // a row that pairs different classes with different value kinds lists the
  // pairs in `shapes` ([shared variables are split by measurement])
  if (column === "shapes" && Array.isArray(value)) {
    return (
      <>
        {(value as BindingShape[]).map((s, i) => (
          <div key={i}>
            <ClassChips value={s.class} />
            <span className="rel-arrow"> → </span>
            <code>{s.value_kind}</code>
          </div>
        ))}
      </>
    );
  }
  if (typeof value === "string" || typeof value === "number" || typeof value === "boolean") {
    return <code>{String(value)}</code>;
  }
  return <code>{JSON.stringify(value)}</code>;
}

function ClassChips({ value }: { value: string | string[] }) {
  const classes = Array.isArray(value) ? value : [value];
  return (
    <>
      {classes.map((c) => (
        <span key={c} className="enum-chip">
          {c}
        </span>
      ))}
    </>
  );
}

// One row of the relation bindings: term, backing node, carrier class, typed
// endpoints (from -> to for directed; members for undirected), and flags. The
// endpoint roles show as a tooltip on the type group.
function RelationRow({ term }: { term: RelationTerm }) {
  const directed = term.class === "directed_relation";
  const flags: string[] = [];
  if (term.ordered) flags.push("ordered");
  if (term.timed) flags.push("timed");
  const typeChips = (types: string[] | undefined) =>
    types && types.length > 0 ? (
      types.map((t) => (
        <span key={t} className="enum-chip">
          {t}
        </span>
      ))
    ) : (
      <span className="muted">any</span>
    );
  return (
    <tr>
      <td>
        <code>{term.relation.name}</code>
      </td>
      <td>
        {term.relation.node ? (
          <span className="node-curie">{term.relation.node}</span>
        ) : (
          <span className="muted">{DASH}</span>
        )}
      </td>
      <td>
        <code>{term.class}</code>
      </td>
      <td>
        {directed ? (
          <span title={roleHint(term)}>
            {typeChips(sideTypes(term, "child"))}
            <span className="rel-arrow"> → </span>
            {typeChips(sideTypes(term, "parent"))}
          </span>
        ) : (
          typeChips(sideTypes(term, "relatum"))
        )}
      </td>
      <td>
        {flags.length === 0 ? (
          <span className="muted">{DASH}</span>
        ) : (
          flags.map((f) => (
            <span key={f} className="flag-tag">
              {f}
            </span>
          ))
        )}
      </td>
    </tr>
  );
}

// One side's admissible endpoints: its classes, then its entity types (by
// handle), as DID-matlab's relationEndpointTypes lists them ([one consistency
// batch] D1). Empty when the side is unconstrained.
function sideTypes(
  term: RelationTerm,
  side: "child" | "parent" | "relatum",
): string[] {
  return [
    ...((term[`${side}_classes`] as string[] | undefined) ?? []),
    ...((term[`${side}_entity_types`] as string[] | undefined) ?? []),
  ];
}

function roleHint(term: RelationTerm): string | undefined {
  if (!term.child_role && !term.parent_role) return undefined;
  return `child: ${term.child_role ?? "?"} → parent: ${term.parent_role ?? "?"}`;
}

// Render a string with backtick-delimited `code` spans and turn " -- " into an
// em dash, so meta prose that uses lightweight markup renders instead of showing
// the raw backticks.
function RichText({ text }: { text: string }) {
  const parts = text.split(/(`[^`]+`)/g);
  return (
    <>
      {parts.map((p, i) =>
        p.length > 1 && p.startsWith("`") && p.endsWith("`") ? (
          <code key={i}>{p.slice(1, -1)}</code>
        ) : (
          <span key={i}>{p.replace(/ -- /g, " — ")}</span>
        ),
      )}
    </>
  );
}

// Union of keys across all bindings, PREFERRED_COLUMNS first (in order), the rest
// alphabetized. `kind_defining` and `kind_of` are rendered as a badge on the
// variable cell, so they are never columns. Guarantees stable columns even for heterogeneous rows.
function bindingKeys(bindings: Binding[]): string[] {
  const seen = new Set<string>();
  for (const b of bindings) {
    for (const k of Object.keys(b)) {
      if (k !== "kind_defining" && k !== "kind_of") seen.add(k);
    }
  }
  const preferred = PREFERRED_COLUMNS.filter((c) => seen.has(c));
  const rest = [...seen].filter((k) => !PREFERRED_COLUMNS.includes(k)).sort();
  return [...preferred, ...rest];
}
