import { test, expect } from "@playwright/test";
import {
  routingNodes,
  recordedDecision,
  type CatalogEntry,
  type Device,
  type Experiment,
} from "../src/lib/routing";
import type { Decision } from "../src/lib/problems";
import type { Job } from "../src/lib/jobs";

const offer = (solver_id: string, backend_id: string) => ({
  solver_id,
  backend_id,
  solver_version: "1.0.0",
  cost_usd: 0,
  time_limit_seconds: 30,
  rationale: "Recorded reason for " + solver_id,
});
const decision: Decision = {
  decision_id: "decision",
  problem_id: "problem",
  problem_digest: "digest",
  rules_version: "1.0.0",
  strategy: "rule_based",
  model_version: null,
  quantum_suitable: true,
  selected: offer("cpu", "local.cpu"),
  alternatives: [offer("pennylane-qaoa", "pennylane.default-qubit")],
  excluded: {
    braket: "Permission denied",
    "braket-mock": "Mock excluded",
    unknown: "Unavailable",
  },
  explanation: "Rule based",
};
const catalog = [
  {
    id: "cpu",
    available: true,
    backend: { id: "local.cpu", kind: "cpu", paid: false, hardware: ["CPU"] },
  },
] as unknown as CatalogEntry[];
const devices: Device[] = [
  {
    solver_id: "pennylane-qaoa",
    backend_id: "pennylane.default-qubit",
    mode: "simulator",
    available: true,
    max_qubits: 10,
    paid: false,
    reason: null,
  },
  {
    solver_id: "braket",
    backend_id: "aws.braket.qpu",
    mode: "qpu",
    available: false,
    max_qubits: 10,
    paid: true,
    reason: "disabled",
  },
  {
    solver_id: "braket-mock",
    backend_id: "braket.local-mock",
    mode: "mock",
    available: true,
    max_qubits: 10,
    paid: false,
    reason: null,
  },
];

test("F5 projection preserves recommendation, alternative actually requested, exclusions and backend modes", () => {
  const nodes = routingNodes(decision, catalog, devices, "pennylane-qaoa");
  expect(
    nodes.map(({ id, status, backendLabel, jobSolver, reason }) => ({
      id,
      status,
      backendLabel,
      jobSolver,
      reason,
    })),
  ).toEqual([
    {
      id: "cpu",
      status: "recommended",
      backendLabel: "Classical CPU",
      jobSolver: false,
      reason: "Recorded reason for cpu",
    },
    {
      id: "pennylane-qaoa",
      status: "alternative",
      backendLabel: "Quantum simulator",
      jobSolver: true,
      reason: "Recorded reason for pennylane-qaoa",
    },
    {
      id: "braket",
      status: "excluded",
      backendLabel: "Physical QPU",
      jobSolver: false,
      reason: "Permission denied",
    },
    {
      id: "braket-mock",
      status: "excluded",
      backendLabel: "Mock quantum adapter",
      jobSolver: false,
      reason: "Mock excluded",
    },
    {
      id: "unknown",
      status: "excluded",
      backendLabel: "Backend type unavailable",
      jobSolver: false,
      reason: "Unavailable",
    },
  ]);
  expect(nodes[0].kind).toBe("classical");
  expect(nodes[1].kind).toBe("quantum");
  expect(nodes[2].candidate).toBeNull();
});

test("F5 missing or changed backend metadata never guesses execution type or invents a recommendation", () => {
  expect(
    routingNodes(
      { ...decision, selected: null, alternatives: [], excluded: {} },
      [],
      [],
    ),
  ).toEqual([]);
  expect(
    routingNodes(decision, [], []).every((node) => node.kind === "unknown"),
  ).toBe(true);
  const changed = { ...decision, selected: offer("cpu", "unrecognized") };
  expect(routingNodes(changed, catalog, devices)[0]).toMatchObject({
    backend: "unrecognized",
    kind: "unknown",
  });
});

test("F5 historical decision must match the live job and immutable problem identity", () => {
  const job = {
    job_id: "job",
    problem_id: "problem",
    decision_id: "decision",
    solver_id: "pennylane-qaoa",
  } as Job;
  const experiment = {
    kind: "decision",
    experiment_id: "decision",
    problem_id: "problem",
    problem_digest: "digest",
    decision,
  } as Experiment;
  expect(recordedDecision(job, experiment)).toEqual(decision);
  for (const invalid of [
    { ...experiment, decision: null },
    { ...experiment, problem_digest: "wrong" },
    { ...experiment, experiment_id: "wrong" },
    { ...experiment, decision: { ...decision, problem_id: "other" } },
  ])
    expect(() => recordedDecision(job, invalid)).toThrow("identity mismatch");
  expect(() =>
    recordedDecision({ ...job, solver_id: "braket" }, experiment),
  ).toThrow("identity mismatch");
  expect(() =>
    recordedDecision({ ...job, decision_id: null }, experiment),
  ).toThrow("identity mismatch");
});
