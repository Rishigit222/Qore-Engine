import type { components } from "@/generated/api";
import type { Account } from "./auth";
import { read, write, type Decision } from "./problems";

type Schemas = components["schemas"];
export type Job = Schemas["Job"];
export type Execution = Schemas["Execution"] | Schemas["QuantumExecution"];
export type Evaluation = Schemas["Evaluation"];
export type Candidate = Schemas["Candidate"];
export const localSolvers = [
  "ortools-cp-sat",
  "exact-enumeration",
  "pennylane-qaoa",
] as const;
export function active(job: Job) {
  return job.status === "QUEUED" || job.status === "RUNNING";
}
export function executionKind(execution: Execution) {
  if (!("quantum" in execution)) return "Classical CPU";
  return {
    simulator: "Quantum simulator",
    mock: "Mock quantum adapter",
    qpu: "Physical QPU",
  }[execution.quantum.mode];
}
export function solverKind(id: string) {
  switch (id) {
    case "ortools-cp-sat":
    case "exact-enumeration":
      return "Classical CPU";
    case "pennylane-qaoa":
      return "Quantum simulator";
    case "braket":
      return "Physical QPU";
    case "braket-mock":
      return "Mock quantum adapter";
    default:
      return "Backend unspecified";
  }
}
export function jobKey(a: Account) {
  return ["jobs", a.tenant_id, a.user_id, a.expires_at] as const;
}
export function executionKey(a: Account, id: string) {
  return ["execution", a.tenant_id, a.user_id, a.expires_at, id] as const;
}
export function submission(decision: Decision, solver: string) {
  const candidate = [decision.selected, ...decision.alternatives].find(
    (c) => c?.solver_id === solver,
  );
  if (!candidate || candidate.cost_usd !== 0)
    throw Error("This solver is not eligible for local submission.");
  const common = {
    problem_id: decision.problem_id,
    decision_id: decision.decision_id,
  };
  let body: Schemas["ClassicalJob"] | Schemas["QuantumJob"];
  if (solver === "ortools-cp-sat" || solver === "exact-enumeration")
    body = { ...common, solver_id: solver };
  else if (solver === "pennylane-qaoa") body = { ...common, solver_id: solver };
  else
    throw Error(
      "Paid or unsupported backends cannot be submitted from this workspace.",
    );
  return { body, key: "qx-" + decision.decision_id + "-" + solver };
}
export const jobsApi = {
  list: (offset: number, signal?: AbortSignal) =>
    read<Job[]>(`jobs?limit=20&offset=${offset}`, signal),
  get: (id: string, signal?: AbortSignal) => read<Job>("jobs/" + id, signal),
  execution: (id: string, signal?: AbortSignal) =>
    read<Execution>("executions/" + id, signal),
  submit: (a: Account, decision: Decision, solver: string) => {
    const { body, key } = submission(decision, solver);
    return write<Job>(a, "jobs", body, key);
  },
  cancel: (a: Account, id: string) =>
    write<Job>(a, "jobs/" + id + "/cancel", null),
  evaluate: (a: Account, job: Job) => {
    if (!job.execution_id) throw Error("No execution to evaluate.");
    return write<Evaluation>(a, "evaluations", {
      problem_id: job.problem_id,
      candidates: [{ execution_id: job.execution_id }],
    } satisfies Schemas["EvaluationRequest"]);
  },
};
