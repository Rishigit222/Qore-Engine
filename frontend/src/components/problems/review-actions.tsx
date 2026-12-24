"use client";
import { useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, ShieldCheck, AlertCircle } from "lucide-react";
import { useAccount } from "../shell";
import { Button } from "../ui/button";
import {
  problemsApi,
  problemKey,
  errorMessage,
  type Stored,
  type Receipt,
  type Features,
  type Decision,
} from "@/lib/problems";
import { Facts, JsonView } from "./document";
import { SubmitJob } from "../jobs/submit-job";

export function ReviewActions({
  doc,
  onDecision,
}: {
  doc: Stored;
  onDecision: (decision: Decision | null) => void;
}) {
  const account = useAccount(),
    cache = useQueryClient();
  const key = [...problemKey(account), "receipt", doc.problem_id];
  const [receipt, setReceipt] = useState<Receipt | null>(
    () => cache.getQueryData<Receipt>(key) ?? null,
  );
  const [checked, setChecked] = useState(false);
  const [features, setFeatures] = useState<Features | null>(null);
  const [decision, setDecision] = useState<Decision | null>(null);
  const [busy, setBusy] = useState<"confirm" | "features" | "route" | null>(
    null,
  );
  const [submissionLocked, setSubmissionLocked] = useState(false);
  const [error, setError] = useState("");
  const readOnly = account.role === "viewer";
  async function execute(action: "confirm" | "features" | "route") {
    if (
      busy ||
      readOnly ||
      (action === "confirm" && !checked) ||
      (action === "route" && (!receipt || submissionLocked))
    )
      return;
    setBusy(action);
    setError("");
    try {
      if (action === "confirm") {
        const r = await problemsApi.confirm(account, doc);
        setReceipt(r);
        cache.setQueryData(key, r);
      } else if (action === "features")
        setFeatures(await problemsApi.features(account, doc.problem_id));
      else {
        const next = await problemsApi.decide(account, doc.problem_id);
        if (
          next.problem_id !== doc.problem_id ||
          next.problem_digest !== receipt?.digest
        ) {
          setDecision(null);
          onDecision(null);
          throw Error("Routing decision identity mismatch. Graph hidden.");
        }
        setDecision(next);
        onDecision(next);
      }
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(null);
    }
  }
  return (
    <aside className="problem-stack" aria-label="Review and analysis">
      <section className="panel pad problem-stack">
        <div className="flex items-center gap-2">
          <ShieldCheck size={20} className="symbol-small" />
          <h2>Confirm review</h2>
        </div>
        {receipt ? (
          <>
            <p role="status" className="status verified">
              <CheckCircle2 size={16} />
              Review confirmed
            </p>
            <p>
              Confirmed for your account at{" "}
              {new Date(receipt.confirmed_at).toISOString()}.
            </p>
            <details>
              <summary className="cursor-pointer text-sm">
                Receipt digest
              </summary>
              <code className="break-all">{receipt.digest}</code>
            </details>
          </>
        ) : (
          <>
            <p>
              Read the saved document, limits, permissions and any compiler
              assumptions before confirming. Confirmation binds this exact
              snapshot to your account.
            </p>
            {readOnly ? (
              <p>Viewer access is read-only.</p>
            ) : (
              <>
                <label className="check-field">
                  <input
                    type="checkbox"
                    checked={checked}
                    onChange={(e) => setChecked(e.target.checked)}
                    disabled={!!busy}
                  />
                  I reviewed and accept the saved problem.
                </label>
                <Button
                  disabled={!checked || !!busy}
                  onClick={() => execute("confirm")}
                >
                  {busy === "confirm" ? "Confirming…" : "Confirm problem"}
                </Button>
              </>
            )}
            <p>
              Existing receipts can be retrieved by confirming the same document
              again. No solver is started.
            </p>
          </>
        )}
        {error && (
          <p role="alert" className="auth-error flex gap-2">
            <AlertCircle size={16} />
            {error}
          </p>
        )}
      </section>
      <section className="panel pad problem-stack">
        <h2>Problem features</h2>
        <p>Deterministic measurements from the saved document.</p>
        {!readOnly && (
          <Button
            variant="outline"
            disabled={!!busy}
            onClick={() => execute("features")}
          >
            {busy === "features"
              ? "Extracting…"
              : features
                ? "Refresh features"
                : "Extract features"}
          </Button>
        )}
        {features ? (
          <>
            <Facts
              items={[
                ["Feature schema", features.schema_version],
                ["Variables", features.variable_count],
                ["Constraints", features.constraint_count],
                [
                  "Constraint density",
                  features.constraint_density === null
                    ? "N/A"
                    : features.constraint_density.toFixed(4),
                ],
                [
                  "Sparsity",
                  features.sparsity === null
                    ? "N/A"
                    : features.sparsity.toFixed(4),
                ],
                ["Formulation units", features.estimated_formulation_units],
              ]}
            />
            <details>
              <summary className="cursor-pointer text-sm">
                All feature values
              </summary>
              <JsonView value={features} />
            </details>
          </>
        ) : (
          <p role="status">
            {readOnly
              ? "Extraction requires an operator."
              : "No feature result loaded."}
          </p>
        )}
      </section>
      <section className="panel pad problem-stack">
        <h2>Routing decision</h2>
        <p>
          Recommendations use compatibility and budget rules or a trained model
          if available. No execution is requested.
        </p>
        {!readOnly && (
          <Button
            variant="outline"
            disabled={!receipt || !!busy || submissionLocked}
            onClick={() => execute("route")}
          >
            {busy === "route"
              ? "Requesting…"
              : decision
                ? "Refresh recommendation"
                : "Recommend solver"}
          </Button>
        )}
        {!receipt && <p>Confirm this problem first.</p>}
        {decision && (
          <>
            <p className="version-label">
              {decision.strategy.replaceAll("_", " ")} · rules{" "}
              {decision.rules_version}
            </p>
            <p>{decision.explanation}</p>
            <a href="#routing-graph" className="problem-link">
              Explore routing graph
            </a>
            {decision.selected ? (
              <div className="route-selected">
                <p className="caption">Selected solver</p>
                <strong className="break-all">
                  {decision.selected.solver_id}
                </strong>
                <p className="break-all">
                  Backend {decision.selected.backend_id}
                </p>
                <p>
                  Estimated cost USD {decision.selected.cost_usd}; time limit{" "}
                  {decision.selected.time_limit_seconds} s
                </p>
                <p>{decision.selected.rationale}</p>
              </div>
            ) : (
              <p className="warning">No compatible solver selected.</p>
            )}
            {decision.alternatives.length > 0 && (
              <>
                <h3>Alternatives</h3>
                <ul className="problem-stack">
                  {decision.alternatives.map((c) => (
                    <li key={c.solver_id}>
                      <strong className="break-all">{c.solver_id}</strong>
                      <p>{c.rationale}</p>
                    </li>
                  ))}
                </ul>
              </>
            )}
            {Object.keys(decision.excluded).length > 0 && (
              <details>
                <summary className="cursor-pointer text-sm">
                  Excluded solvers and reasons
                </summary>
                <dl className="break-words">
                  {Object.entries(decision.excluded).map(([id, reason]) => (
                    <div className="mt-3" key={id}>
                      <dt className="font-semibold break-all">{id}</dt>
                      <dd className="text-sm font-normal">{reason}</dd>
                    </div>
                  ))}
                </dl>
              </details>
            )}
            <SubmitJob
              key={decision.decision_id}
              decision={decision}
              lock={setSubmissionLocked}
            />
            <details>
              <summary className="cursor-pointer text-sm">
                Full routing evidence and estimates
              </summary>
              <JsonView value={decision} />
            </details>
          </>
        )}
      </section>
    </aside>
  );
}
