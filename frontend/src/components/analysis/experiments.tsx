"use client";
import { useState, type FormEvent } from "react";
import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { uuidPattern } from "@/lib/auth";
import {
  analysisApi,
  analysisKey,
  kinds,
  pageSize,
  runtimePair,
  seconds,
  validateDetail,
  type Kind,
  type Summary,
} from "@/lib/analysis";
import { executionKind } from "@/lib/jobs";
import { useAccount } from "../shell";
import { Button } from "../ui/button";
import { Facts, JsonView } from "../problems/document";
import { JobStatus, time } from "../jobs/job-list";
import { EvidenceChart, LoadError } from "./common";

function ExperimentDetail({ row }: { row: Summary }) {
  const account = useAccount();
  const query = useQuery({
    queryKey: [...analysisKey(account), "detail", row.experiment_id],
    queryFn: async ({ signal }) =>
      validateDetail(
        row,
        await analysisApi.experiment(row.experiment_id, signal),
      ),
    retry: false,
  });
  const record = query.data;
  const pair = record ? runtimePair(record) : null;
  return (
    <section
      className="panel pad problem-stack"
      aria-label="Experiment evidence"
    >
      <div className="between flex-wrap">
        <h2>Experiment evidence</h2>
        <Button
          variant="outline"
          disabled={query.isFetching}
          onClick={() => void query.refetch()}
        >
          Refresh evidence
        </Button>
      </div>
      {query.isPending ? (
        <p role="status">Loading recorded evidence…</p>
      ) : query.isError ? (
        <LoadError error={query.error} retry={() => void query.refetch()} />
      ) : (
        record && (
          <>
            <p className="break-all">
              <code>{record.experiment_id}</code>
            </p>
            <Facts
              aligned
              items={[
                ["Record type", record.kind],
                ["Created (UTC)", time(record.created_at)],
                ["Problem digest", record.problem_digest],
                ["Solver", record.solver_id ?? "No solver selected"],
              ]}
            />
            <Link
              className="problem-link"
              href={"/problems/" + record.problem_id}
            >
              Open problem
            </Link>
            {record.job && (
              <div className="between flex-wrap">
                <JobStatus status={record.job.status} />
                <Link
                  className="problem-link"
                  href={"/jobs/" + record.job.job_id}
                >
                  Open live job
                </Link>
              </div>
            )}
            {record.decision && (
              <div className="problem-stack">
                <h3>Recorded recommendation</h3>
                <p>
                  {record.decision.strategy.replaceAll("_", " ")} · rules{" "}
                  {record.decision.rules_version}
                </p>
                <p>
                  Recommended: {record.decision.selected?.solver_id ?? "None"}
                </p>
                <p>{record.decision.explanation}</p>
                <details>
                  <summary>
                    Router alternatives, exclusions and predictions
                  </summary>
                  <JsonView value={record.decision} />
                </details>
              </div>
            )}
            {record.execution && (
              <div className="problem-stack">
                <h3>Recorded execution</h3>
                <Facts
                  aligned
                  items={[
                    ["Solver", record.execution.solver_id],
                    ["Version", record.execution.solver_version],
                    ["Backend ID", record.execution.backend_id],
                    ["Execution mode", executionKind(record.execution)],
                    ["Solver outcome", record.execution.result.status],
                    [
                      "Actual runtime (s)",
                      seconds(record.execution.elapsed_seconds),
                    ],
                    [
                      "Recorded candidate validation",
                      record.execution.verified ? "Passed" : "Not passed",
                    ],
                  ]}
                />
              </div>
            )}
            {record.benchmark && (
              <div className="problem-stack">
                <h3>Offline benchmark observation</h3>
                <Facts
                  aligned
                  items={[
                    ["Batch ID", record.benchmark.batch],
                    [
                      "Actual runtime (s)",
                      seconds(record.benchmark.runtime_seconds),
                    ],
                    ["Objective", record.benchmark.objective ?? "Not recorded"],
                    ["Recorded outcome", record.benchmark.status],
                    ["Provider fee (USD)", record.benchmark.cost_usd],
                  ]}
                />
              </div>
            )}
            <h3>Predicted versus actual runtime</h3>
            {pair ? (
              <>
                <p>
                  Matched by problem digest, job, solver version and backend.
                </p>
                <table className="comparison-table">
                  <caption className="sr-only">
                    Runtime comparison in seconds
                  </caption>
                  <thead>
                    <tr>
                      <th scope="col">Measurement</th>
                      <th scope="col" className="numeric">
                        Seconds
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr>
                      <th scope="row">Predicted</th>
                      <td className="numeric">{seconds(pair.predicted)}</td>
                    </tr>
                    <tr>
                      <th scope="row">Actual</th>
                      <td className="numeric">{seconds(pair.actual)}</td>
                    </tr>
                  </tbody>
                </table>
                <EvidenceChart
                  points={[
                    { label: "Predicted", seconds: pair.predicted },
                    { label: "Actual", seconds: pair.actual },
                  ]}
                />
              </>
            ) : (
              <p role="status">
                No matching recorded prediction and completed execution. A
                rule-based recommendation is not a runtime prediction.
              </p>
            )}
            <details>
              <summary>Full experiment record</summary>
              <JsonView value={record} />
            </details>
          </>
        )
      )}
    </section>
  );
}

export function Experiments() {
  const account = useAccount();
  const [kind, setKind] = useState<Kind | "">("");
  const [problemInput, setProblemInput] = useState("");
  const [problem, setProblem] = useState("");
  const [invalid, setInvalid] = useState(false);
  const [offset, setOffset] = useState(0);
  const [selected, setSelected] = useState<Summary | null>(null);
  const query = useQuery({
    queryKey: [...analysisKey(account), "experiments", offset, kind, problem],
    queryFn: ({ signal }) =>
      analysisApi.experiments(offset, kind, problem, signal),
    retry: false,
  });
  function filterProblem(event: FormEvent) {
    event.preventDefault();
    const next = problemInput.trim();
    if (next && !uuidPattern.test(next)) {
      setInvalid(true);
      return;
    }
    setInvalid(false);
    setProblem(next);
    setOffset(0);
    setSelected(null);
  }
  return (
    <div className="problem-stack">
      <section
        className="panel pad problem-stack"
        aria-label="Experiment history"
      >
        <h2>Experiment history</h2>
        <p>
          Account-owned records, newest first. One job represents its linked
          execution; offline runs retain their own record IDs.
        </p>
        <div className="analysis-filters">
          <label className="problem-field">
            Record type
            <select
              aria-label="Record type"
              value={kind}
              onChange={(e) => {
                setKind(e.target.value as Kind | "");
                setOffset(0);
                setSelected(null);
              }}
            >
              <option value="">All records</option>
              {kinds.map((k) => (
                <option key={k} value={k}>
                  {k}
                </option>
              ))}
            </select>
          </label>
          <form className="analysis-filter-form" onSubmit={filterProblem}>
            <label className="problem-field">
              Problem ID (optional)
              <input
                value={problemInput}
                onChange={(e) => {
                  setProblemInput(e.target.value);
                  setInvalid(false);
                }}
                aria-invalid={invalid}
                aria-describedby={invalid ? "problem-filter-error" : undefined}
                placeholder="Full problem UUID"
              />
            </label>
            <Button type="submit" variant="outline">
              Apply filter
            </Button>
          </form>
        </div>
        {invalid && (
          <p id="problem-filter-error" role="alert" className="auth-error">
            Enter a valid full problem UUID.
          </p>
        )}
        {query.isPending ? (
          <p role="status">Loading experiments…</p>
        ) : query.isError ? (
          <LoadError error={query.error} retry={() => void query.refetch()} />
        ) : !query.data.length ? (
          <p role="status">
            {offset
              ? "No more records."
              : "No experiment records match these filters."}
          </p>
        ) : (
          <table className="problem-table analysis-table">
            <thead>
              <tr>
                <th scope="col">Record / kind</th>
                <th scope="col">Problem</th>
                <th scope="col">Solver</th>
                <th scope="col">Created (UTC)</th>
              </tr>
            </thead>
            <tbody>
              {query.data.map((row) => (
                <tr key={row.experiment_id}>
                  <th scope="row">
                    <button
                      type="button"
                      className="problem-link text-left"
                      aria-pressed={
                        selected?.experiment_id === row.experiment_id
                      }
                      aria-label={"Inspect experiment " + row.experiment_id}
                      onClick={() => setSelected(row)}
                    >
                      <code>{row.experiment_id.slice(0, 8)}</code>
                    </button>
                    <p>{row.kind}</p>
                  </th>
                  <td data-label="Problem">
                    <Link
                      className="problem-link"
                      href={"/problems/" + row.problem_id}
                    >
                      <code>{row.problem_id.slice(0, 8)}</code>
                      <span className="sr-only"> {row.problem_id}</span>
                    </Link>
                  </td>
                  <td data-label="Solver">{row.solver_id ?? "None"}</td>
                  <td data-label="Created">{time(row.created_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        <div className="between flex-wrap">
          <p>
            Page {offset / pageSize + 1} · {query.data?.length ?? 0} records
          </p>
          <div className="flex gap-2">
            <Button
              variant="outline"
              disabled={!offset || query.isPending}
              onClick={() => {
                setOffset(offset - pageSize);
                setSelected(null);
              }}
            >
              Previous
            </Button>
            <Button
              variant="outline"
              disabled={query.isPending || query.data?.length !== pageSize}
              onClick={() => {
                setOffset(offset + pageSize);
                setSelected(null);
              }}
            >
              Next
            </Button>
          </div>
        </div>
      </section>
      {selected ? (
        <ExperimentDetail key={selected.experiment_id} row={selected} />
      ) : (
        <p className="panel pad" role="status">
          Select a record ID to inspect its evidence.
        </p>
      )}
    </div>
  );
}
