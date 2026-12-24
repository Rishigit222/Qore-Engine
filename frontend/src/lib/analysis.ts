import type { components } from "@/generated/api";
import type { Account } from "./auth";
import { read } from "./problems";
import type { Experiment } from "./routing";

type S = components["schemas"];
export type Summary = S["Summary"];
export type Kind = Summary["kind"];
export type BenchmarkMetrics = S["BenchmarkMetrics"];
export type RoutingMetrics = S["RoutingMetrics"];
export const kinds: Kind[] = ["decision", "job", "benchmark", "execution"];
export const pageSize = 25;

export function analysisKey(account: Account) {
  return [
    "analysis",
    account.tenant_id,
    account.user_id,
    account.expires_at,
  ] as const;
}
export const analysisApi = {
  experiments: (
    offset: number,
    kind: Kind | "",
    problem: string,
    signal?: AbortSignal,
  ) => {
    const params = new URLSearchParams({
      limit: String(pageSize),
      offset: String(offset),
    });
    if (kind) params.set("kind", kind);
    if (problem) params.set("problem_id", problem);
    return read<Summary[]>("experiments?" + params, signal);
  },
  experiment: (id: string, signal?: AbortSignal) =>
    read<Experiment>("experiments/" + id, signal),
  benchmarks: (signal?: AbortSignal) =>
    read<BenchmarkMetrics[]>("analytics/benchmarks", signal),
  routing: (signal?: AbortSignal) =>
    read<RoutingMetrics[]>("analytics/routing", signal),
};

export function validateDetail(row: Summary, detail: Experiment): Experiment {
  const { decision, job, execution, benchmark } = detail;
  if (
    detail.experiment_id !== row.experiment_id ||
    detail.kind !== row.kind ||
    detail.solver_id !== row.solver_id ||
    detail.problem_id !== row.problem_id ||
    detail.problem_digest !== row.problem_digest ||
    (decision &&
      (decision.problem_id !== row.problem_id ||
        decision.problem_digest !== row.problem_digest)) ||
    (row.kind === "decision" && decision?.decision_id !== row.experiment_id) ||
    (row.kind === "job" &&
      (!job ||
        job.job_id !== row.experiment_id ||
        job.problem_id !== row.problem_id ||
        job.solver_id !== row.solver_id)) ||
    (job && decision && job.decision_id !== decision.decision_id) ||
    (execution &&
      (execution.problem_id !== row.problem_id ||
        execution.problem_digest !== row.problem_digest ||
        (job
          ? execution.execution_id !== job.execution_id ||
            execution.solver_id !== job.solver_id
          : execution.execution_id !== row.experiment_id))) ||
    (["benchmark", "execution"].includes(row.kind) &&
      (!execution || execution.solver_id !== row.solver_id)) ||
    (row.kind === "benchmark" &&
      (!benchmark ||
        !execution ||
        benchmark.solver_id !== execution.solver_id ||
        benchmark.solver_version !== execution.solver_version ||
        benchmark.backend_id !== execution.backend_id))
  )
    throw Error("Experiment identity mismatch. Evidence hidden.");
  return detail;
}

export type RuntimePair = { predicted: number; actual: number };
export function runtimePair(detail: Experiment): RuntimePair | null {
  const { job, decision, execution } = detail;
  if (
    detail.kind !== "job" ||
    !job ||
    !decision ||
    !execution ||
    job.status !== "COMPLETED" ||
    job.decision_id !== decision.decision_id ||
    job.job_id !== detail.experiment_id ||
    job.execution_id !== execution.execution_id ||
    job.solver_id !== execution.solver_id ||
    job.problem_id !== detail.problem_id ||
    execution.problem_id !== detail.problem_id ||
    decision.problem_id !== detail.problem_id ||
    execution.problem_digest !== detail.problem_digest ||
    decision.problem_digest !== detail.problem_digest
  )
    return null;
  const candidate = [decision.selected, ...decision.alternatives].find(
    (c) =>
      c &&
      c.solver_id === execution.solver_id &&
      c.backend_id === execution.backend_id &&
      c.solver_version === execution.solver_version,
  );
  const estimate = candidate?.prediction?.runtime_seconds;
  const actual = execution.elapsed_seconds;
  if (
    typeof estimate !== "number" ||
    !Number.isFinite(estimate) ||
    estimate < 0 ||
    !Number.isFinite(actual) ||
    actual < 0
  )
    return null;
  return { predicted: estimate, actual };
}
export function seconds(value: number | null | undefined) {
  return value != null && Number.isFinite(value)
    ? new Intl.NumberFormat("en", {
        maximumFractionDigits: 6,
        useGrouping: false,
      }).format(value)
    : "Not recorded";
}
