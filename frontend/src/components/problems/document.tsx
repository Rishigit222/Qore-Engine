import type { Draft, Stored } from "@/lib/problems";

export function Facts({
  items,
  aligned = false,
}: {
  items: [string, string | number][];
  aligned?: boolean;
}) {
  return (
    <dl className="fact-grid">
      {items.map(([label, value]) => (
        <div key={label}>
          <dt>{label}</dt>
          <dd
            className={
              aligned
                ? typeof value === "number"
                  ? "numeric"
                  : label.endsWith(" ID")
                    ? "fact-id"
                    : undefined
                : undefined
            }
          >
            {value}
          </dd>
        </div>
      ))}
    </dl>
  );
}
export function JsonView({ value }: { value: unknown }) {
  return (
    <pre className="json-view" tabIndex={0}>
      {JSON.stringify(value, null, 2)}
    </pre>
  );
}
export function expression(coefficients: Record<string, number>) {
  return Object.entries(coefficients)
    .map(([name, n]) => `${n} × ${name}`)
    .join(" + ");
}
export function DocumentView({ doc }: { doc: Draft | Stored }) {
  const vars = doc.variables ?? [],
    constraints = doc.constraints ?? [];
  const p = doc.policy;
  return (
    <div className="problem-stack">
      <section className="panel pad" aria-label="Problem summary">
        <div className="between flex-wrap">
          <h2>{doc.metadata.title}</h2>
          <span className="version-label">IR {doc.schema_version}</span>
        </div>
        {doc.metadata.description && (
          <p className="mt-2 break-words">{doc.metadata.description}</p>
        )}
        <Facts
          items={[
            ["Problem type", doc.problem.kind.replaceAll("_", " ")],
            ["Decision variables", vars.length],
            ["Constraints", constraints.length],
            ["Objective", doc.objective?.direction ?? "None"],
          ]}
        />
        {doc.objective && (
          <p className="formula">{expression(doc.objective.coefficients)}</p>
        )}
      </section>
      <section className="panel" aria-label="Decision variables">
        <div className="list-head">
          <h2>Decision variables</h2>
        </div>
        {vars.length === 0 ? (
          <p className="px-6 pb-4">No decision variables declared.</p>
        ) : (
          <table className="problem-table">
            <thead>
              <tr>
                <th scope="col">Name</th>
                <th scope="col">Type</th>
                <th scope="col">Lower bound</th>
                <th scope="col">Upper bound</th>
              </tr>
            </thead>
            <tbody>
              {vars.map((v) => (
                <tr key={v.name}>
                  <th scope="row">
                    <code>{v.name}</code>
                  </th>
                  <td data-label="Type">{v.type}</td>
                  <td data-label="Lower bound" className="numeric">
                    {v.lower}
                  </td>
                  <td data-label="Upper bound" className="numeric">
                    {v.upper}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
      <section className="panel" aria-label="Constraints">
        <div className="list-head">
          <h2>Constraints</h2>
        </div>
        {constraints.length === 0 ? (
          <p className="px-6 pb-4">No constraints declared.</p>
        ) : (
          <table className="problem-table">
            <thead>
              <tr>
                <th scope="col">Name</th>
                <th scope="col">Expression</th>
                <th scope="col">Operator</th>
                <th scope="col">Right-hand side</th>
              </tr>
            </thead>
            <tbody>
              {constraints.map((c) => (
                <tr key={c.name}>
                  <th scope="row">
                    <code>{c.name}</code>
                  </th>
                  <td data-label="Expression" className="break-words">
                    <code>{expression(c.coefficients)}</code>
                  </td>
                  <td data-label="Operator">{c.operator}</td>
                  <td data-label="Right-hand side" className="numeric">
                    {c.rhs}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
      <section className="panel pad" aria-label="Compute policy">
        <h2>Compute policy</h2>
        <Facts
          items={[
            ["Time limit", p.time_limit_seconds + " s"],
            ["Budget ceiling", p.currency + " " + p.budget],
            ["Maximum relative gap", p.max_relative_gap],
            ["Require feasible", p.require_feasible ? "Yes" : "No"],
            ["Quantum permitted", p.allow_quantum ? "Yes" : "No"],
            ["Physical QPU permitted", p.allow_qpu ? "Yes" : "No"],
          ]}
        />
        <p className="mt-4">
          Permissions and budget apply to future execution. Reviewing this
          document starts no run.
        </p>
      </section>
      {"placement" in doc && (
        <section className="panel pad" aria-label="Cloud inventory">
          <h2>Cloud inventory</h2>
          <Facts
            items={[
              ["Workloads", doc.placement.workloads.length],
              ["Resources", doc.placement.resources.length],
              ["Affinity rules", doc.placement.affinities.length],
            ]}
          />
          <p className="mt-4">
            CPU in millicores, memory in MiB. Review all capacities, regions and
            affinity rules below.
          </p>
          <JsonView value={doc.placement} />
        </section>
      )}
      {!["optimization", "constraint_satisfaction"].includes(
        doc.problem.kind,
      ) && (
        <section className="panel pad">
          <h2>Formulation</h2>
          <JsonView value={doc.problem} />
        </section>
      )}
      {doc.data?.length ? (
        <section className="panel pad">
          <h2>Input data references</h2>
          <JsonView value={doc.data} />
        </section>
      ) : null}
      <section className="panel pad">
        <details>
          <summary className="font-semibold cursor-pointer">
            Full normalized QX-IR
          </summary>
          <p className="mt-2">
            Includes every field, including metadata, data references and
            policy.
          </p>
          <JsonView value={doc} />
        </details>
      </section>
    </div>
  );
}
