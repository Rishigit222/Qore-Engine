"use client";
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { analysisApi, analysisKey, seconds } from "@/lib/analysis";
import { useAccount } from "../shell";
import { EvidenceChart, LoadError } from "./common";

export function Benchmarks() {
  const account = useAccount();
  const [filter, setFilter] = useState("");
  const benchmarks = useQuery({
    queryKey: [...analysisKey(account), "benchmarks"],
    queryFn: ({ signal }) => analysisApi.benchmarks(signal),
    retry: false,
  });
  const routing = useQuery({
    queryKey: [...analysisKey(account), "routing"],
    queryFn: ({ signal }) => analysisApi.routing(signal),
    retry: false,
  });
  const needle = filter.trim().toLowerCase();
  const rows = (benchmarks.data ?? []).filter((row) =>
    row.solver_id.toLowerCase().includes(needle),
  );
  const groups = (routing.data ?? []).filter((row) =>
    (row.selected_solver ?? "none").toLowerCase().includes(needle),
  );
  const pairs = groups.filter(
    (row) => row.runtime_pairs > 0 && row.runtime_mae_seconds != null,
  );
  return (
    <div className="problem-stack">
      <section
        className="panel pad problem-stack"
        aria-label="Benchmark filters"
      >
        <label className="problem-field">
          Filter solver ID
          <input
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
            placeholder="Solver ID"
          />
        </label>
      </section>
      <section
        className="panel pad problem-stack"
        aria-label="Benchmark observations"
      >
        <h2>Offline benchmark observations</h2>
        <p>
          Actual account-owned measurements grouped by solver version and
          backend. Job runs are not automatically benchmarks. Runtime is
          measured in seconds; no quantum advantage is inferred.
        </p>
        {benchmarks.isPending ? (
          <p role="status">Loading benchmark observations…</p>
        ) : benchmarks.isError ? (
          <LoadError
            error={benchmarks.error}
            retry={() => void benchmarks.refetch()}
          />
        ) : !rows.length ? (
          <p role="status">
            No recorded benchmark observations match this filter. Run the
            documented offline benchmark runner to collect measurements.
          </p>
        ) : (
          <>
            <table className="problem-table analysis-table">
              <thead>
                <tr>
                  <th scope="col">Solver / version / backend</th>
                  <th scope="col" className="numeric">
                    Runs
                  </th>
                  <th scope="col" className="numeric">
                    Verified
                  </th>
                  <th scope="col" className="numeric">
                    Errors
                  </th>
                  <th scope="col" className="numeric">
                    Timeouts
                  </th>
                  <th scope="col" className="numeric">
                    Mean runtime (s)
                  </th>
                </tr>
              </thead>
              <tbody>
                {rows.map((row) => (
                  <tr
                    key={[
                      row.solver_id,
                      row.solver_version,
                      row.backend_id,
                    ].join("/")}
                  >
                    <th scope="row">
                      {row.solver_id}
                      <p>{row.solver_version}</p>
                      <code className="break-all">{row.backend_id}</code>
                    </th>
                    <td data-label="Runs" className="numeric">
                      {row.observations}
                    </td>
                    <td data-label="Verified" className="numeric">
                      {row.verified}
                    </td>
                    <td data-label="Errors" className="numeric">
                      {row.errors}
                    </td>
                    <td data-label="Timeouts" className="numeric">
                      {row.timeouts}
                    </td>
                    <td data-label="Mean runtime (s)" className="numeric">
                      {seconds(row.mean_runtime_seconds)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            <h3>Mean measured runtime (s)</h3>
            <p>
              The chart shows up to the first eight matching groups in backend
              order; all groups are in the table.
            </p>
            <EvidenceChart
              points={rows.slice(0, 8).map((row) => ({
                label: row.solver_id + "@" + row.solver_version,
                seconds: row.mean_runtime_seconds,
              }))}
            />
          </>
        )}
      </section>
      <section
        className="panel pad problem-stack"
        aria-label="Routing performance"
      >
        <h2>Routing performance</h2>
        <p>
          Grouped by strategy, rules, model and recommended solver. Runtime
          prediction error is computed only for compatible completed executions
          of the recommended solver.
        </p>
        {routing.isPending ? (
          <p role="status">Loading routing metrics…</p>
        ) : routing.isError ? (
          <LoadError
            error={routing.error}
            retry={() => void routing.refetch()}
          />
        ) : !groups.length ? (
          <p role="status">No recorded routing decisions match this filter.</p>
        ) : (
          <>
            <table className="problem-table analysis-table">
              <thead>
                <tr>
                  <th scope="col">Strategy / recommended solver</th>
                  <th scope="col" className="numeric">
                    Decisions
                  </th>
                  <th scope="col" className="numeric">
                    Linked jobs
                  </th>
                  <th scope="col" className="numeric">
                    Selected jobs
                  </th>
                  <th scope="col">Job outcomes</th>
                  <th scope="col" className="numeric">
                    Runtime pairs
                  </th>
                  <th scope="col" className="numeric">
                    MAE (s)
                  </th>
                </tr>
              </thead>
              <tbody>
                {groups.map((row) => (
                  <tr
                    key={[
                      row.strategy,
                      row.rules_version,
                      row.model_version,
                      row.selected_solver,
                    ].join("/")}
                  >
                    <th scope="row">
                      {row.strategy.replaceAll("_", " ")}
                      <p>{row.selected_solver ?? "None selected"}</p>
                      <p>Rules {row.rules_version}</p>
                      <p className="break-all">
                        Model {row.model_version ?? "None"}
                      </p>
                    </th>
                    <td data-label="Decisions" className="numeric">
                      {row.decisions}
                    </td>
                    <td data-label="Linked jobs" className="numeric">
                      {row.linked_jobs}
                    </td>
                    <td data-label="Selected jobs" className="numeric">
                      {row.selected_jobs}
                    </td>
                    <td data-label="Job outcomes">
                      <p>{row.completed} completed</p>
                      <p>{row.failed} failed</p>
                      <p>{row.cancelled} cancelled</p>
                      <p>{row.timed_out} timed out</p>
                    </td>
                    <td data-label="Runtime pairs" className="numeric">
                      {row.runtime_pairs}
                    </td>
                    <td data-label="MAE (s)" className="numeric">
                      {seconds(row.runtime_mae_seconds)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            {pairs.length ? (
              <>
                <h3>Mean absolute prediction error (s)</h3>
                <p>
                  First eight groups with matched runtime pairs. Lower error
                  alone does not establish routing improvement.
                </p>
                <EvidenceChart
                  points={pairs.slice(0, 8).map((r) => ({
                    label: r.selected_solver ?? "None",
                    seconds: r.runtime_mae_seconds!,
                  }))}
                />
              </>
            ) : (
              <p role="status">
                No matched runtime predictions. Prediction error is not
                available, not zero.
              </p>
            )}
          </>
        )}
      </section>
    </div>
  );
}
