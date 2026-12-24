"use client";
import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { ArrowLeft, CircleCheck, CircleAlert, Clock } from "lucide-react";
import { useAccount, PageHeading } from "../shell";
import { Button } from "../ui/button";
import { Facts, JsonView } from "../problems/document";
import {
  active,
  executionKind,
  executionKey,
  jobKey,
  jobsApi,
  solverKind,
  type Execution,
  type Job,
  type Evaluation,
} from "@/lib/jobs";
import { ApiError, errorMessage } from "@/lib/problems";
import { JobStatus, time } from "./job-list";
import { JobRouting } from "../routing/job-routing";

function Evidence({ job, execution }: { job: Job; execution: Execution }) {
  const account = useAccount();
  const cache = useQueryClient();
  const key = [...executionKey(account, execution.execution_id), "evaluation"];
  const [evaluation, setEvaluation] = useState<Evaluation | null>(
    () => cache.getQueryData<Evaluation>(key) ?? null,
  );
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const result = execution.result;
  const candidate = evaluation?.candidates.find(
    (c) => c.execution_id === execution.execution_id,
  );
  async function verify() {
    if (busy || account.role === "viewer" || !result.assignment) return;
    setBusy(true);
    setError("");
    try {
      const receipt = await jobsApi.evaluate(account, job);
      if (
        receipt.problem_id !== job.problem_id ||
        receipt.problem_digest !== execution.problem_digest ||
        !receipt.candidates.some(
          (c) => c.execution_id === execution.execution_id,
        )
      )
        throw Error("Evaluation identity does not match this execution.");
      setEvaluation(receipt);
      cache.setQueryData(key, receipt);
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <section
        className="panel pad problem-stack"
        aria-label="Execution outcome"
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2>Execution outcome</h2>
          <span className="version-label">{executionKind(execution)}</span>
        </div>
        <p className="outcome-name">
          {result.status === "OPTIMAL"
            ? "Solver reports optimal"
            : result.status === "FEASIBLE"
              ? "Solver reports feasible"
              : result.status}
        </p>
        <Facts
          aligned
          items={[
            [
              "Objective (solver reported)",
              result.objective ?? "Not available",
            ],
            [
              "Measured runtime (s, rounded)",
              Number(execution.elapsed_seconds.toPrecision(4)),
            ],
            ["Time limit (s)", execution.time_limit_seconds],
            [
              "Compute budget",
              execution.compute_budget + " " + execution.currency,
            ],
            ["Solver version", execution.solver_version],
            ["Backend", execution.backend_id],
            ["Started (UTC)", time(execution.started_at)],
            ["Execution ID", execution.execution_id],
          ]}
        />
        {result.reason && <p>{result.reason}</p>}
        {result.assignment ? (
          <details open>
            <summary className="cursor-pointer font-semibold">
              Candidate assignment ({Object.keys(result.assignment).length})
            </summary>
            <table className="problem-table mt-3">
              <thead>
                <tr>
                  <th scope="col">Decision / workload</th>
                  <th scope="col">Assigned value</th>
                </tr>
              </thead>
              <tbody>
                {Object.entries(result.assignment).map(([k, v]) => (
                  <tr key={k}>
                    <th scope="row">{k}</th>
                    <td data-label="Value">{v}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </details>
        ) : (
          <p>No candidate assignment returned.</p>
        )}
        {"quantum" in execution && (
          <section className="problem-stack">
            <h3>Quantum provenance and classical baseline</h3>
            <p>
              {executionKind(execution)} · {execution.quantum.options.shots}{" "}
              shots · {execution.quantum.qubits} qubits
            </p>
            <Facts
              aligned
              items={[
                [
                  "Classical baseline",
                  execution.quantum.baseline?.method ?? "Not recorded",
                ],
                [
                  "Baseline optimum",
                  execution.quantum.baseline?.optimum ?? "Not recorded",
                ],
                [
                  "Absolute gap",
                  execution.quantum.absolute_gap ?? "Not recorded",
                ],
                [
                  "Estimated provider fee (USD)",
                  execution.quantum.estimated_cost_usd ?? "Not recorded",
                ],
              ]}
            />
            {execution.quantum.task_arn && (
              <p className="break-all">Task {execution.quantum.task_arn}</p>
            )}
            <p>These records do not establish quantum advantage.</p>
          </section>
        )}
        <details>
          <summary className="cursor-pointer text-sm">
            Full execution record
          </summary>
          <JsonView value={execution} />
        </details>
      </section>
      <section
        className="panel pad problem-stack"
        aria-label="Verification evidence"
      >
        <h2>Verification evidence</h2>
        <p
          className={"status " + (execution.verified ? "verified" : "warning")}
        >
          {execution.verified ? (
            <CircleCheck size={16} />
          ) : (
            <CircleAlert size={16} />
          )}{" "}
          {execution.verified
            ? "Recorded candidate validation passed"
            : "No passing candidate validation recorded"}
        </p>
        <p>
          The evaluator recalculates objectives and checks constraints
          independently of the solver. A completed job does not establish
          optimality.
        </p>
        {result.assignment && account.role !== "viewer" && (
          <Button variant="outline" disabled={busy} onClick={verify}>
            {busy
              ? "Checking evidence…"
              : evaluation
                ? "Recheck candidate"
                : "Independently verify"}
          </Button>
        )}
        {!candidate && (
          <p role="status">
            {!result.assignment
              ? "No candidate available for independent evaluation."
              : account.role === "viewer"
                ? "Independent evaluation requires an operator."
                : "No independent evaluation loaded. Check the candidate to see the evidence."}
          </p>
        )}
        {error && (
          <p role="alert" className="auth-error">
            {error}
          </p>
        )}
        {candidate && (
          <>
            <p
              role="status"
              className={
                "status " + (candidate.accepted ? "verified" : "warning")
              }
            >
              {candidate.accepted ? (
                <CircleCheck size={16} />
              ) : (
                <CircleAlert size={16} />
              )}{" "}
              {candidate.accepted
                ? "Independent evaluation accepted"
                : "Independent evaluation rejected"}
            </p>
            <dl className="verdict-list">
              <div>
                <dt>Feasible</dt>
                <dd>{candidate.feasible ? "Yes" : "No"}</dd>
              </div>
              <div>
                <dt>Best found (evaluated batch)</dt>
                <dd>{candidate.best_found ? "Yes" : "No"}</dd>
              </div>
              <div>
                <dt>Proven optimal</dt>
                <dd>{candidate.proven_optimal ? "Yes" : "Not established"}</dd>
              </div>
            </dl>
            <Facts
              aligned
              items={[
                [
                  "Claimed objective",
                  candidate.claimed_objective ?? "Not supplied",
                ],
                [
                  "Recomputed objective",
                  candidate.recomputed_objective ?? "Not available",
                ],
                ["Independent bound", evaluation!.objective_bound],
                ["Bound method", evaluation!.bound_method.replaceAll("_", " ")],
                ["Direction", evaluation!.direction],
                ["Evaluator schema", evaluation!.schema_version],
              ]}
            />
            <h3>Violations</h3>
            {candidate.violations.length ? (
              <ul className="question-list">
                {candidate.violations.map((v) => (
                  <li key={v}>{v.replaceAll("_", " ")}</li>
                ))}
              </ul>
            ) : (
              <p>None reported.</p>
            )}
            <details>
              <summary className="cursor-pointer text-sm">
                Evaluation receipt and problem digest
              </summary>
              <JsonView value={evaluation} />
            </details>
          </>
        )}
      </section>
    </>
  );
}

function Timeline({ job }: { job: Job }) {
  const entries = [
    { label: "Queued", date: job.created_at },
    { label: "Started", date: job.started_at },
    { label: active(job) ? "Finished" : job.status, date: job.finished_at },
  ];
  return (
    <section className="panel pad problem-stack">
      <h2>Status timeline</h2>
      <ol className="job-timeline">
        {entries.map((entry) => (
          <li key={entry.label}>
            <Clock size={17} aria-hidden="true" />
            <div>
              <strong>{entry.label}</strong>
              <p>{time(entry.date)}</p>
            </div>
          </li>
        ))}
      </ol>
      <p className="text-sm">
        Recorded timestamps for the current attempt. Earlier retry timestamps
        may not be retained.
      </p>
      <Facts
        aligned
        items={[
          ["Attempts", job.attempts],
          ["Time limit (s)", job.time_limit_seconds],
          ["Solver", job.solver_id],
          ["Backend class", solverKind(job.solver_id)],
          ["Decision ID", job.decision_id ?? "Not recorded"],
        ]}
      />
      {job.reason && <p>{job.reason}</p>}
    </section>
  );
}
export function JobDetail({ id }: { id: string }) {
  const account = useAccount(),
    cache = useQueryClient();
  const key = [...jobKey(account), "detail", id];
  const query = useQuery({
    queryKey: key,
    queryFn: ({ signal }) => jobsApi.get(id, signal),
    retry: false,
    refetchInterval: (q) =>
      q.state.data && active(q.state.data) ? 2000 : false,
  });
  const job = query.data;
  const execution = useQuery({
    queryKey: executionKey(account, job?.execution_id ?? ""),
    queryFn: ({ signal }) => jobsApi.execution(job!.execution_id!, signal),
    enabled: !!job?.execution_id,
    retry: false,
  });
  const [confirm, setConfirm] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const canCancel =
    job &&
    active(job) &&
    !(job.status === "RUNNING" && job.solver_id === "braket") &&
    account.role !== "viewer";
  async function cancel() {
    if (!job || !canCancel || !confirm || busy || query.isError) return;
    setBusy(true);
    setError("");
    try {
      const next = await jobsApi.cancel(account, id);
      await cache.cancelQueries({ queryKey: key });
      cache.setQueryData(key, next);
      setConfirm(false);
      await cache.invalidateQueries({ queryKey: jobKey(account) });
    } catch (e) {
      setError(errorMessage(e));
      await query.refetch();
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <Link className="problem-back" href="/jobs">
        <ArrowLeft size={16} />
        All jobs
      </Link>
      <PageHeading
        title="Job details"
        description={id}
        action={job && <JobStatus status={job.status} />}
      />
      {query.isPending && <p role="status">Loading job status…</p>}
      {query.isError && (
        <section className="panel pad problem-stack">
          <p role="alert" className="auth-error">
            {query.error &&
              "Unable to load job. " +
                (query.error instanceof ApiError && query.error.status === 404
                  ? "Job not found or unavailable to your account."
                  : errorMessage(query.error))}
            {job && " Last received status shown below."}
          </p>
          <Button variant="outline" onClick={() => query.refetch()}>
            Retry job status
          </Button>
        </section>
      )}
      {job && (
        <>
          <div className="job-grid">
            <div className="problem-stack">
              <Timeline job={job} />
              <section className="panel pad problem-stack">
                <h2>Execution controls</h2>
                <Link
                  className="problem-link"
                  href={"/problems/" + job.problem_id}
                >
                  Open reviewed problem
                </Link>
                <a href="#job-routing-graph" className="problem-link">
                  Explore recorded routing graph
                </a>
                {active(job) ? (
                  <p role="status">
                    {query.isError
                      ? "Live status unavailable."
                      : "Status refreshes every 2 seconds while active."}
                  </p>
                ) : (
                  <p>Execution is terminal. Live polling stopped.</p>
                )}
                {canCancel ? (
                  <>
                    <label className="check-field">
                      <input
                        type="checkbox"
                        checked={confirm}
                        disabled={busy || query.isError}
                        onChange={(e) => setConfirm(e.target.checked)}
                      />
                      Request cancellation of this job.
                    </label>
                    <p>
                      Running local work may continue until its native execution
                      limit. Cancellation does not guarantee immediate
                      interruption.
                    </p>
                    <Button
                      variant="outline"
                      disabled={!confirm || busy || query.isError}
                      onClick={cancel}
                    >
                      {busy ? "Cancelling…" : "Cancel job"}
                    </Button>
                  </>
                ) : active(job) && job.solver_id === "braket" ? (
                  <p>
                    Running physical QPU jobs cannot be cancelled here. Provider
                    charges may continue.
                  </p>
                ) : account.role === "viewer" ? (
                  <p>Viewer access is read-only.</p>
                ) : null}
                {error && (
                  <p role="alert" className="auth-error">
                    {error}
                  </p>
                )}
              </section>
            </div>
            <div className="problem-stack">
              {!job.execution_id ? (
                <section className="panel pad problem-stack">
                  <h2>Result</h2>
                  <p role="status">
                    {active(job)
                      ? "Waiting for the recorded execution."
                      : "No execution record is available for this job."}
                  </p>
                </section>
              ) : execution.isPending ? (
                <section className="panel pad">
                  <p role="status">Loading execution evidence…</p>
                </section>
              ) : execution.isError ? (
                <section className="panel pad problem-stack">
                  <p role="alert" className="auth-error">
                    {errorMessage(execution.error)}
                  </p>
                  <Button variant="outline" onClick={() => execution.refetch()}>
                    Retry execution
                  </Button>
                </section>
              ) : execution.data.execution_id !== job.execution_id ||
                execution.data.problem_id !== job.problem_id ||
                execution.data.solver_id !== job.solver_id ? (
                <p role="alert">
                  Execution identity mismatch. Evidence is hidden.
                </p>
              ) : (
                <Evidence
                  key={execution.data.execution_id}
                  job={job}
                  execution={execution.data}
                />
              )}
            </div>
          </div>
          <JobRouting key={job.job_id} job={job} />
        </>
      )}
    </>
  );
}
