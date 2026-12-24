"use client";
import { useQuery, useQueries } from "@tanstack/react-query";
import Link from "next/link";
import { CheckCircle2, CircleAlert } from "lucide-react";
import { useAccount } from "../shell";
import { Button } from "../ui/button";
import { active, executionKey, jobKey, jobsApi } from "@/lib/jobs";
import { errorMessage, problemKey, problemsApi } from "@/lib/problems";
import { JobsTable } from "./job-list";

export function Overview() {
  const account = useAccount();
  const jobs = useQuery({
    queryKey: [...jobKey(account), "list", 0],
    queryFn: ({ signal }) => jobsApi.list(0, signal),
    refetchInterval: 4000,
    retry: false,
  });
  const problems = useQuery({
    queryKey: [...problemKey(account), "list", 0],
    queryFn: ({ signal }) => problemsApi.list(0, signal),
    retry: false,
  });
  const latest = jobs.data?.slice(0, 6) ?? [];
  const records = latest.filter((j) => j.execution_id);
  const evidence = useQueries({
    queries: records.map((j) => ({
      queryKey: executionKey(account, j.execution_id!),
      queryFn: ({ signal }: { signal: AbortSignal }) =>
        jobsApi.execution(j.execution_id!, signal),
      retry: false,
      staleTime: 60000,
    })),
  });
  const loaded = evidence.flatMap((q, i) =>
    !q.isError &&
    q.data &&
    q.data.execution_id === records[i].execution_id &&
    q.data.problem_id === records[i].problem_id &&
    q.data.solver_id === records[i].solver_id
      ? [q.data]
      : [],
  );
  const passed = loaded.filter((e) => e.verified).length;
  return (
    <div className="problem-stack">
      <section className="panel pad problem-stack running">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2>Job activity</h2>
          <Link className="problem-link" href="/jobs">
            All jobs
          </Link>
        </div>
        {jobs.isPending && <p role="status">Loading job activity…</p>}
        {jobs.isError && (
          <>
            <p role="alert" className="auth-error">
              {errorMessage(jobs.error)}
              {jobs.data && " Last received data shown."}
            </p>
            <Button variant="outline" onClick={() => jobs.refetch()}>
              Retry jobs
            </Button>
          </>
        )}
        {jobs.data && (
          <>
            <div className="overview-metrics">
              <div>
                <p>Active jobs · latest {jobs.data.length}</p>
                <strong>{jobs.data.filter(active).length}</strong>
              </div>
              <div>
                <p>Completed · latest {jobs.data.length}</p>
                <strong>
                  {jobs.data.filter((j) => j.status === "COMPLETED").length}
                </strong>
              </div>
              <div>
                <p>Passing validation · recent executions</p>
                <strong>
                  {passed} / {loaded.length}
                </strong>
                <p>{records.length - loaded.length} unavailable or loading</p>
              </div>
            </div>
            <h3>Recent jobs</h3>
            {latest.length ? (
              <JobsTable jobs={latest} />
            ) : (
              <p>No jobs yet. Create and confirm a problem to begin.</p>
            )}
          </>
        )}
      </section>
      <section
        className="panel pad problem-stack"
        aria-label="Recent verification"
      >
        <h2>Verification status</h2>
        <p>
          Recorded candidate validation for executions among the latest six
          jobs. Open a result for an independent evaluation.
        </p>
        {!jobs.data ? (
          <p role="status">Waiting for job records.</p>
        ) : records.length === 0 ? (
          <p>No recent execution evidence.</p>
        ) : (
          <ul className="problem-stack">
            {records.map((j, i) => (
              <li className="verification-line" key={j.job_id}>
                <Link className="problem-link" href={"/jobs/" + j.job_id}>
                  {j.job_id.slice(0, 8)} · {j.solver_id}
                </Link>
                {evidence[i].isPending ? (
                  <span role="status">Loading…</span>
                ) : evidence[i].isError ||
                  !loaded.some((e) => e.execution_id === j.execution_id) ? (
                  <span className="status warning">
                    <CircleAlert size={16} />
                    Evidence unavailable
                  </span>
                ) : evidence[i].data?.verified ? (
                  <span className="status verified">
                    <CheckCircle2 size={16} />
                    Validation passed
                  </span>
                ) : (
                  <span className="status warning">
                    <CircleAlert size={16} />
                    No passing validation
                  </span>
                )}
              </li>
            ))}
          </ul>
        )}
        {evidence.some((e) => e.isError) && (
          <Button
            variant="outline"
            onClick={() =>
              evidence.forEach((e) => {
                if (e.isError) void e.refetch();
              })
            }
          >
            Retry evidence
          </Button>
        )}
      </section>
      <section className="panel pad problem-stack recent">
        <div className="flex flex-wrap justify-between items-center gap-3">
          <h2>Saved problems</h2>
          <Link href="/problems" className="problem-link">
            All problems
          </Link>
        </div>
        <p>
          First five problems in API order. The problem list does not expose
          creation dates.
        </p>
        {problems.isPending && <p role="status">Loading problems…</p>}
        {problems.isError && (
          <>
            <p role="alert" className="auth-error">
              {errorMessage(problems.error)}
            </p>
            <Button variant="outline" onClick={() => problems.refetch()}>
              Retry problems
            </Button>
          </>
        )}
        {problems.data &&
          (problems.data.length ? (
            <ul className="problem-stack">
              {problems.data.slice(0, 5).map((p) => (
                <li className="verification-line" key={p.problem_id}>
                  <Link
                    href={"/problems/" + p.problem_id}
                    className="problem-link"
                  >
                    {p.metadata.title}
                  </Link>
                  <span className="caption">
                    {p.problem.kind.replaceAll("_", " ")}
                  </span>
                </li>
              ))}
            </ul>
          ) : (
            <p>No saved problems yet.</p>
          ))}
        {account.role !== "viewer" && (
          <Link className="problem-link" href="/problems/new">
            Create a problem
          </Link>
        )}
      </section>
    </div>
  );
}
