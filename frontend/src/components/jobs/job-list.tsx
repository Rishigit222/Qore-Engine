"use client";
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import {
  Clock,
  CheckCircle2,
  AlertCircle,
  XCircle,
  LoaderCircle,
} from "lucide-react";
import { active, jobKey, jobsApi, solverKind, type Job } from "@/lib/jobs";
import { errorMessage } from "@/lib/problems";
import { useAccount } from "../shell";
import { Button } from "../ui/button";

export function JobStatus({ status }: { status: Job["status"] }) {
  const Icon =
    status === "COMPLETED"
      ? CheckCircle2
      : status === "RUNNING"
        ? LoaderCircle
        : status === "QUEUED"
          ? Clock
          : status === "CANCELLED"
            ? XCircle
            : AlertCircle;
  // Completed describes worker lifecycle, not verification.
  return (
    <span
      className={
        "status " +
        (status === "FAILED" || status === "TIMEOUT" ? "warning" : "")
      }
    >
      <Icon size={16} aria-hidden="true" />
      {status}
    </span>
  );
}
export function time(value: string | null | undefined) {
  return value
    ? new Date(value)
        .toISOString()
        .replace("T", " ")
        .replace(/\.\d+Z$/, " UTC")
        .replace(/Z$/, " UTC")
    : "Not recorded";
}
export function JobsTable({ jobs }: { jobs: Job[] }) {
  return (
    <table className="problem-table job-table">
      <thead>
        <tr>
          <th scope="col">Job / solver</th>
          <th scope="col">Status</th>
          <th scope="col">Created (UTC)</th>
          <th scope="col" className="numeric">
            Limit (s)
          </th>
        </tr>
      </thead>
      <tbody>
        {jobs.map((job) => (
          <tr key={job.job_id}>
            <th scope="row">
              <Link
                prefetch={false}
                className="problem-link"
                href={"/jobs/" + job.job_id}
              >
                <code>{job.job_id.slice(0, 8)}</code>
                <span className="sr-only"> {job.job_id}</span>
              </Link>
              <p className="text-sm break-all">{job.solver_id}</p>
              <p className="caption">{solverKind(job.solver_id)}</p>
            </th>
            <td data-label="Status">
              <JobStatus status={job.status} />
            </td>
            <td data-label="Created">{time(job.created_at)}</td>
            <td data-label="Limit (s)" className="numeric">
              {job.time_limit_seconds}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
export function JobList() {
  const account = useAccount();
  const [offset, setOffset] = useState(0);
  const [filter, setFilter] = useState("all");
  const query = useQuery({
    queryKey: [...jobKey(account), "list", offset],
    queryFn: ({ signal }) => jobsApi.list(offset, signal),
    refetchInterval: 4000,
    retry: false,
  });
  const shown =
    query.data?.filter((job) => filter === "all" || job.status === filter) ??
    [];
  return (
    <section className="panel pad problem-stack" aria-label="Job history">
      <div className="flex flex-wrap justify-between items-center gap-3">
        <h2>Job history</h2>
        <label className="problem-field">
          Filter current page
          <select
            aria-label="Filter current page"
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
          >
            <option value="all">All jobs</option>
            {[
              "QUEUED",
              "RUNNING",
              "COMPLETED",
              "FAILED",
              "CANCELLED",
              "TIMEOUT",
            ].map((s) => (
              <option key={s}>{s}</option>
            ))}
          </select>
        </label>
      </div>
      {query.isPending && <p role="status">Loading jobs…</p>}
      {query.isError && (
        <div className="problem-stack">
          <p role="alert" className="auth-error">
            {errorMessage(query.error)}
            {query.data && " Showing last received jobs."}
          </p>
          <Button variant="outline" onClick={() => query.refetch()}>
            Retry loading jobs
          </Button>
        </div>
      )}
      {query.data &&
        (shown.length ? (
          <JobsTable jobs={shown} />
        ) : (
          <p role="status">
            {query.data.length
              ? "No jobs match this filter."
              : offset
                ? "No more jobs."
                : "No jobs yet. Confirm a problem and queue a solver to begin."}
          </p>
        ))}
      <div className="flex flex-wrap gap-2 items-center justify-between">
        <p className="caption">
          {query.data
            ? `${shown.length} of ${query.data.length} jobs on this page · ${query.data.filter(active).length} active`
            : "Page " + (offset / 20 + 1)}
        </p>
        <div className="flex gap-2">
          <Button
            variant="outline"
            disabled={!offset || query.isPending}
            onClick={() => setOffset((o) => o - 20)}
          >
            Previous
          </Button>
          <Button
            variant="outline"
            disabled={query.data?.length !== 20 || query.isPending}
            onClick={() => setOffset((o) => o + 20)}
          >
            Next
          </Button>
        </div>
      </div>
    </section>
  );
}
