import type { components } from "@/generated/api";
type Job = components["schemas"]["Job"];
export type Review = "Verified" | "Pending" | "Review";
type PreviewRow = Pick<
  Job,
  "job_id" | "solver_id" | "started_at" | "time_limit_seconds"
> & {
  title: string;
  review: Review;
  status: Extract<Job["status"], "COMPLETED" | "RUNNING">;
};

export const solvers = {
  "ortools-cp-sat": { name: "OR-Tools CP-SAT", kind: "CPU" },
  "exact-enumeration": { name: "Exact enumeration", kind: "CPU" },
  "pennylane-qaoa": { name: "PennyLane QAOA", kind: "Simulator" },
} as const;
// Fictional UX fixtures only. No execution, benchmark or authentication calls.
function sample(
  job_id: string,
  title: string,
  solver_id: keyof typeof solvers,
  time: string,
  review: Review = "Verified",
  status: PreviewRow["status"] = "COMPLETED",
) {
  return {
    job_id,
    title,
    solver_id,
    started_at: "2026-12-23T" + time + "Z",
    review,
    status,
    time_limit_seconds: 60,
  } satisfies PreviewRow;
}
export const active = sample(
  "82ea1c04",
  "Regional workload placement",
  "ortools-cp-sat",
  "10:02:02",
  "Pending",
  "RUNNING",
);
export const jobs = [
  active,
  sample("6cb13f20", "Batch cost minimization", "ortools-cp-sat", "09:41:14"),
  sample("77a911be", "Network partitioning", "pennylane-qaoa", "09:18:00"),
  sample(
    "104bf724",
    "Storage allocation",
    "exact-enumeration",
    "08:54:00",
    "Review",
  ),
  sample(
    "e5920312",
    "Compute pool balancing",
    "ortools-cp-sat",
    "08:32:00",
    "Pending",
  ),
  sample("5e44931e", "East region allocation", "exact-enumeration", "08:15:00"),
  sample("aa0038bd", "Cluster partitioning", "pennylane-qaoa", "07:52:00"),
  sample("1fe52b97", "Container scheduling", "ortools-cp-sat", "07:30:00"),
  sample("bba915d2", "Batch placement", "ortools-cp-sat", "07:20:00"),
  sample("931fe772", "Resource allocation", "exact-enumeration", "07:11:00"),
  sample("2edbea17", "Service partitioning", "pennylane-qaoa", "06:54:00"),
  sample("4ab65c9c", "Worker placement", "ortools-cp-sat", "06:40:00"),
  sample("3f746bcd", "Overnight placement", "ortools-cp-sat", "06:25:00"),
];
export type Sample = typeof active;
