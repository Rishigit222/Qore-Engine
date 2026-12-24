import { test, expect } from "@playwright/test";
import { validateDetail, runtimePair, seconds } from "../src/lib/analysis";
import { destination } from "../src/lib/auth";
import type { Experiment } from "../src/lib/routing";

const detail = {
  kind: "job",
  experiment_id: "job",
  problem_id: "problem",
  problem_digest: "digest",
  solver_id: "cpu",
  created_at: "2026-12-24T00:00:00Z",
  schema_version: "1.0.0",
  job: {
    job_id: "job",
    status: "COMPLETED",
    problem_id: "problem",
    solver_id: "cpu",
    decision_id: "decision",
    execution_id: "run",
  },
  decision: {
    decision_id: "decision",
    problem_id: "problem",
    problem_digest: "digest",
    selected: { solver_id: "different" },
    alternatives: [
      {
        solver_id: "cpu",
        solver_version: "1",
        backend_id: "local.cpu",
        prediction: { runtime_seconds: 2 },
      },
    ],
  },
  execution: {
    execution_id: "run",
    problem_id: "problem",
    problem_digest: "digest",
    solver_id: "cpu",
    solver_version: "1",
    backend_id: "local.cpu",
    elapsed_seconds: 3,
  },
} as unknown as Experiment;

test("F6 prediction comparison requires matched problem digest, solver version, backend and completed job", () => {
  expect(runtimePair(detail)).toEqual({ predicted: 2, actual: 3 });
  expect(
    runtimePair({
      ...detail,
      execution: { ...detail.execution!, solver_version: "2" },
    }),
  ).toBeNull();
  expect(
    runtimePair({
      ...detail,
      execution: { ...detail.execution!, backend_id: "other" },
    }),
  ).toBeNull();
  expect(
    runtimePair({ ...detail, job: { ...detail.job!, status: "FAILED" } }),
  ).toBeNull();
  expect(
    runtimePair({
      ...detail,
      decision: { ...detail.decision!, alternatives: [] },
    }),
  ).toBeNull();
  expect(runtimePair({ ...detail, decision: null })).toBeNull();
  expect(seconds(null)).toBe("Not recorded");
  expect(seconds(0)).toBe("0");
});
test("F6 detail mismatch fails closed and return paths are narrow", () => {
  expect(validateDetail(detail, detail)).toEqual(detail);
  expect(() =>
    validateDetail(detail, { ...detail, problem_digest: "wrong" }),
  ).toThrow("identity mismatch");
  expect(() =>
    validateDetail(detail, {
      ...detail,
      execution: { ...detail.execution!, execution_id: "wrong" },
    }),
  ).toThrow("identity mismatch");
  for (const page of ["/solvers", "/experiments", "/benchmarks"])
    expect(destination(page)).toBe(page);
  expect(destination("/experiments/../../login")).toBe("/");
  expect(destination("/benchmarks?tenant=other")).toBe("/");
});
