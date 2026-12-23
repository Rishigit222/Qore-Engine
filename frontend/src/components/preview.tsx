"use client";
import { useState } from "react";
import { Dialog } from "radix-ui";
import {
  Activity,
  ArrowRight,
  Check,
  ChevronDown,
  CircleCheck,
  Clock3,
  Diamond,
  Layers3,
  SlidersHorizontal,
  TriangleAlert,
  X,
} from "lucide-react";
import { active, jobs, solvers, type Review, type Sample } from "@/lib/preview";
import { Button } from "./ui/button";

const checks = {
  Verified: { Icon: CircleCheck, tone: "verified" },
  Pending: { Icon: Clock3, tone: "pending" },
  Review: { Icon: TriangleAlert, tone: "warning" },
};
function CheckLabel({ value }: { value: Review }) {
  const { Icon, tone } = checks[value];
  return (
    <span className={"status " + tone}>
      <Icon />
      {value}
    </span>
  );
}
function JobSummary({
  job,
  compact = false,
}: {
  job: Sample;
  compact?: boolean;
}) {
  const solver = solvers[job.solver_id];
  return (
    <Dialog.Root>
      <Dialog.Trigger asChild>
        <Button
          variant={compact ? "link" : "default"}
          className={
            compact ? "row-link block min-h-6 font-medium text-base" : ""
          }
        >
          {compact ? (
            job.title
          ) : (
            <>
              View job <ArrowRight size={16} />
            </>
          )}
        </Button>
      </Dialog.Trigger>
      <Dialog.Portal>
        <Dialog.Overlay className="scrim" />
        <Dialog.Content className="summary panel pad">
          <div className="between mb-4">
            <span className="caption">Mock data · Job {job.job_id}</span>
            <Dialog.Close asChild>
              <Button variant="icon" aria-label="Close summary">
                <X size={20} />
              </Button>
            </Dialog.Close>
          </div>
          <Dialog.Title>{job.title}</Dialog.Title>
          <Dialog.Description className="mt-2">
            Sample job summary. No solver was run.
          </Dialog.Description>
          <dl className="mt-4">
            {[
              ["Solver", solver.name],
              ["Backend", solver.kind],
              ["Time limit", job.time_limit_seconds + " s"],
              [
                "Job status",
                job.status === "RUNNING" ? "Running" : "Completed",
              ],
              ["Verification", job.review],
            ].map(([key, value]) => (
              <div key={key} className="between border-t py-3">
                <dt>{key}</dt>
                <dd>{value}</dd>
              </div>
            ))}
          </dl>
          {job.review === "Review" && (
            <p className="warning">
              The sample assignment exceeds a memory limit.
            </p>
          )}
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
function RunningJob() {
  return (
    <section className="panel running pad">
      <div className="between">
        <h2>Running job</h2>
        <span className="status live">
          <Activity />
          Running
        </span>
      </div>
      <div className="run-name">
        <div className="symbol">
          <Layers3 size={24} />
        </div>
        <div>
          <h3>{active.title}</h3>
          <p>
            <code>{active.job_id}</code> · {solvers[active.solver_id].name} ·
            CPU
          </p>
        </div>
      </div>
      <ol className="timeline" aria-label="Job progress">
        <li>
          <span>
            <Check size={14} strokeWidth={3} />
          </span>
          <strong>Queued</strong>
          <time>10:02:00</time>
        </li>
        <li aria-current="step">
          <span />
          <strong>Running</strong>
          <time>{active.started_at.slice(11, 19)}</time>
        </li>
        <li>
          <span />
          <strong>Completed</strong>
          <p>Waiting</p>
        </li>
      </ol>
      <div className="between run-footer">
        <p className="inline-flex items-center gap-2">
          <Clock3 size={16} />
          Time limit {active.time_limit_seconds} s
        </p>
        <JobSummary job={active} />
      </div>
    </section>
  );
}
function Verification() {
  const completed = jobs.filter((j) => j.status === "COMPLETED");
  const totals = Object.keys(checks).map((key) => ({
    label: key as Review,
    count: completed.filter((j) => j.review === key).length,
  }));
  let offset = 0;
  const segments = totals.map(({ label, count }) => {
    const start = offset;
    offset += count;
    return { label, count, start };
  });
  return (
    <section className="panel pad verification">
      <h2>Verification</h2>
      <p className="mt-1">Last {completed.length} completed jobs</p>
      <div className="distribution">
        <div className="verify-chart" aria-hidden="true">
          <svg viewBox="0 0 120 120">
            {segments.map(({ label, count, start }) => (
              <circle
                key={label}
                className={checks[label].tone}
                cx="60"
                cy="60"
                r="52"
                strokeWidth="12"
                fill="none"
                stroke="currentColor"
                pathLength={completed.length}
                strokeDasharray={
                  Math.max(0, count - 0.08) + " " + completed.length
                }
                strokeDashoffset={-start}
                transform="rotate(-90 60 60)"
              />
            ))}
          </svg>
          <div>
            <strong>{totals[0].count}</strong>
            <p>Verified</p>
          </div>
        </div>
        <dl>
          {totals.map(({ label, count }) => (
            <div className="between" key={label}>
              <dt>
                <CheckLabel value={label} />
              </dt>
              <dd>{count}</dd>
            </div>
          ))}
        </dl>
      </div>
      <div className="attention">
        <TriangleAlert size={20} />
        <p>One result has a constraint violation.</p>
      </div>
    </section>
  );
}
function Recent() {
  const [filter, setFilter] = useState("All jobs");
  const [showAll, setShowAll] = useState(false);
  const filtered = jobs.filter(
    (j) =>
      filter === "All jobs" ||
      (filter === "Running"
        ? j.status === "RUNNING"
        : filter === "Completed"
          ? j.status === "COMPLETED"
          : j.review === filter),
  );
  const rows = showAll ? filtered : filtered.slice(0, 4);
  return (
    <section className="panel recent">
      <div className="between list-head">
        <h2>Recently run problems</h2>
        <label className="filter">
          <SlidersHorizontal size={16} />
          <select
            aria-label="Filter jobs"
            value={filter}
            onChange={(event) => {
              setFilter(event.target.value);
              setShowAll(false);
            }}
          >
            {[
              "All jobs",
              "Running",
              "Completed",
              "Verified",
              "Pending",
              "Review",
            ].map((v) => (
              <option key={v}>{v}</option>
            ))}
          </select>
          <ChevronDown size={16} />
        </label>
      </div>
      <table aria-label="Recently run problems">
        <thead>
          <tr>
            {[
              "Problem",
              "Solver",
              "Job status",
              "Verification",
              "Started (UTC)",
            ].map((v) => (
              <th scope="col" key={v}>
                {v}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((j) => {
            const solver = solvers[j.solver_id];
            return (
              <tr key={j.job_id}>
                <th scope="row">
                  <JobSummary compact job={j} />
                  <code>{j.job_id}</code>
                </th>
                <td data-label="Solver">
                  <div>
                    {solver.name}
                    <p className={solver.kind === "Simulator" ? "quantum" : ""}>
                      {solver.kind === "Simulator" && <Diamond size={12} />}
                      {solver.kind}
                    </p>
                  </div>
                </td>
                <td data-label="Job status">
                  {j.status === "RUNNING" ? (
                    <span className="status live">
                      <Activity />
                      Running
                    </span>
                  ) : (
                    <span className="status">
                      <CircleCheck />
                      Completed
                    </span>
                  )}
                </td>
                <td data-label="Verification">
                  <CheckLabel value={j.review} />
                </td>
                <td data-label="Started (UTC)">
                  <time dateTime={j.started_at}>
                    {j.started_at.slice(11, 16)}
                  </time>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
      <div className="between list-footer">
        <p aria-live="polite">
          {rows.length} of {filtered.length} jobs
        </p>
        {filtered.length > 4 && (
          <Button
            variant="link"
            onClick={() => setShowAll(!showAll)}
            aria-expanded={showAll}
          >
            {showAll ? "Show fewer" : "Show all jobs"}
            <ChevronDown size={16} className={showAll ? "rotate-180" : ""} />
          </Button>
        )}
      </div>
    </section>
  );
}
export function Preview() {
  return (
    <div className="grid grid-cols-12 gap-5">
      <RunningJob />
      <Verification />
      <Recent />
    </div>
  );
}
