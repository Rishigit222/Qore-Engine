import type { components } from "@/generated/api";
import { read, type Decision } from "./problems";
import type { Job } from "./jobs";
import type { Account } from "./auth";

type Schemas = components["schemas"];
export type CatalogEntry = Schemas["Available"] | Schemas["Unavailable"];
export type Device = Schemas["Device"];
export type Experiment = Schemas["Experiment"];
type Candidate = Schemas["Candidate"];
type NodeKind = "classical" | "quantum" | "hybrid" | "unknown";

export type RoutingNode = {
  id: string;
  status: "recommended" | "alternative" | "excluded";
  kind: NodeKind;
  backend: string;
  backendLabel: string;
  reason: string;
  candidate: Candidate | null;
  jobSolver: boolean;
};

export function backendKind(
  id: string,
  backendId: string | undefined,
  catalog: readonly CatalogEntry[],
  devices: readonly Device[],
): Pick<RoutingNode, "kind" | "backendLabel" | "backend"> {
  const device = devices.find(
    (d) => d.solver_id === id && (!backendId || d.backend_id === backendId),
  );
  if (device)
    return {
      kind: "quantum",
      backend: device.backend_id,
      backendLabel: {
        mock: "Mock quantum adapter",
        simulator: "Quantum simulator",
        qpu: "Physical QPU",
      }[device.mode],
    };
  // Unavailable entries do not declare hardware. Match the recorded backend
  // when there is one; a changed registry cannot rewrite historical evidence.
  const entry = catalog.find(
    (e) =>
      e.id === id &&
      "backend" in e &&
      (!backendId || e.backend.id === backendId),
  );
  if (entry && "backend" in entry) {
    const type = entry.backend.kind;
    return {
      backend: entry.backend.id,
      kind:
        type === "cpu" || type === "gpu"
          ? "classical"
          : type === "hybrid"
            ? "hybrid"
            : "quantum",
      backendLabel: {
        cpu: "Classical CPU",
        gpu: "Classical GPU",
        hybrid: "Hybrid backend",
        // Registry kind alone cannot distinguish mock from simulation.
        quantum_simulator: "Quantum simulator or mock (mode unspecified)",
        qpu: "Physical QPU",
      }[type],
    };
  }
  return {
    kind: "unknown",
    backend: backendId ?? "Not declared",
    backendLabel: "Backend type unavailable",
  };
}

export function routingNodes(
  decision: Decision,
  catalog: readonly CatalogEntry[],
  devices: readonly Device[],
  jobSolver?: string,
): RoutingNode[] {
  const nodes: RoutingNode[] = [];
  const add = (candidate: Candidate, status: "recommended" | "alternative") => {
    nodes.push({
      id: candidate.solver_id,
      status,
      candidate,
      reason: candidate.rationale,
      jobSolver: jobSolver === candidate.solver_id,
      ...backendKind(
        candidate.solver_id,
        candidate.backend_id,
        catalog,
        devices,
      ),
    });
  };
  if (decision.selected) add(decision.selected, "recommended");
  decision.alternatives.forEach((c) => add(c, "alternative"));
  for (const [id, reason] of Object.entries(decision.excluded))
    nodes.push({
      id,
      status: "excluded",
      candidate: null,
      reason,
      jobSolver: false,
      ...backendKind(id, undefined, catalog, devices),
    });
  return nodes;
}

export function recordedDecision(job: Job, experiment: Experiment): Decision {
  const decision = experiment.decision;
  if (
    !job.decision_id ||
    experiment.kind !== "decision" ||
    experiment.experiment_id !== job.decision_id ||
    experiment.problem_id !== job.problem_id ||
    !decision ||
    decision.decision_id !== job.decision_id ||
    decision.problem_id !== job.problem_id ||
    decision.problem_digest !== experiment.problem_digest ||
    ![decision.selected, ...decision.alternatives].some(
      (c) => c?.solver_id === job.solver_id,
    )
  )
    throw Error("Recorded routing identity mismatch. Graph hidden.");
  return decision;
}

export function routingKey(account: Account) {
  return [
    "routing",
    account.tenant_id,
    account.user_id,
    account.expires_at,
  ] as const;
}

export const routingApi = {
  catalog: (signal?: AbortSignal) => read<CatalogEntry[]>("solvers", signal),
  devices: (signal?: AbortSignal) => read<Device[]>("quantum/devices", signal),
  decision: (id: string, signal?: AbortSignal) =>
    read<Experiment>("experiments/" + id, signal),
};
