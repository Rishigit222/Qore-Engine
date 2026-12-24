"use client";
import { useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useAccount } from "../shell";
import { Button } from "../ui/button";
import {
  jobsApi,
  jobKey,
  localSolvers,
  solverKind,
  type Job,
} from "@/lib/jobs";
import { errorMessage, type Decision } from "@/lib/problems";

export function SubmitJob({
  decision,
  lock,
}: {
  decision: Decision;
  lock: (locked: boolean) => void;
}) {
  const account = useAccount(),
    cache = useQueryClient();
  const choices = [decision.selected, ...decision.alternatives].filter(
    (c) =>
      c && c.cost_usd === 0 && localSolvers.some((id) => id === c.solver_id),
  );
  const [solver, setSolver] = useState(choices[0]?.solver_id ?? "");
  const [checked, setChecked] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [job, setJob] = useState<Job | null>(null);
  const candidate = choices.find((c) => c?.solver_id === solver);
  const [attempted, setAttempted] = useState(false);
  async function submit() {
    if (!candidate || !checked || busy || job || account.role === "viewer")
      return;
    setBusy(true);
    setAttempted(true);
    lock(true);
    setError("");
    try {
      const result = await jobsApi.submit(account, decision, solver);
      setJob(result);
      cache.setQueryData([...jobKey(account), "detail", result.job_id], result);
      await cache.invalidateQueries({ queryKey: jobKey(account) });
      lock(false);
    } catch (e) {
      setError(
        errorMessage(e) +
          " Submission may have reached the server. Retry this same request or check Jobs before creating another run.",
      );
    } finally {
      setBusy(false);
    }
  }
  if (account.role === "viewer") return null;
  return (
    <section className="job-submit problem-stack" aria-label="Queue execution">
      <h3>Queue execution</h3>
      <p>
        Only local CPU and simulation jobs are available here. Paid QPU runs are
        disabled in this workspace.
      </p>
      {candidate ? (
        <>
          <label className="problem-field">
            Solver
            <select
              aria-label="Solver"
              value={solver}
              disabled={attempted || !!job}
              onChange={(e) => {
                setSolver(e.target.value);
                setChecked(false);
              }}
            >
              {choices.map(
                (c) =>
                  c && (
                    <option key={c.solver_id} value={c.solver_id}>
                      {c.solver_id} · {solverKind(c.solver_id)}
                    </option>
                  ),
              )}
            </select>
          </label>
          <p>
            <strong>{solverKind(solver)}</strong> · {candidate.backend_id}
          </p>
          <p>
            Estimated provider fee USD {candidate.cost_usd} · Time limit{" "}
            {candidate.time_limit_seconds} s. Infrastructure costs are not
            included.
          </p>
          <label className="check-field">
            <input
              type="checkbox"
              checked={checked}
              disabled={attempted || !!job}
              onChange={(e) => setChecked(e.target.checked)}
            />
            I approve this solver, backend and execution limit.
          </label>
          {job ? (
            <div role="status" className="problem-stack">
              <p>Job accepted · {job.status}</p>
              <Link className="problem-link" href={"/jobs/" + job.job_id}>
                Open job details
              </Link>
            </div>
          ) : (
            <Button disabled={!checked || busy} onClick={submit}>
              {busy
                ? "Submitting…"
                : attempted
                  ? "Retry same submission"
                  : "Queue job"}
            </Button>
          )}
          {error && (
            <p role="alert" className="auth-error">
              {error}{" "}
              <Link href="/jobs" className="problem-link">
                View jobs
              </Link>
            </p>
          )}
        </>
      ) : (
        <p>No eligible local solver in this decision.</p>
      )}
    </section>
  );
}
