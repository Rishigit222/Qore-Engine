import { test, expect } from "@playwright/test";
import { destination } from "../src/lib/auth";
import { parseJson, withoutId } from "../src/lib/problems";
import type { Stored } from "../src/lib/problems";

test("F3 safe problem return paths", () => {
  const id = "a0000000-b000-0000-0000-000000000000";
  for (const path of ["/problems", "/problems/new", "/problems/" + id])
    expect(destination(path)).toBe(path);
  for (const path of [
    "//evil.test",
    "/problems/../settings",
    "/problems/%2f%2fevil.test",
    "/problems/new?next=evil",
    "/problems/" + id + "/features",
    null,
  ])
    expect(destination(path)).toBe("/");
});
test("F3 precise JSON and review snapshot", () => {
  expect(parseJson('{"n":9007199254740991}')).toEqual({ n: 9007199254740991 });
  for (const invalid of ['{"n":9007199254740993}', '{"n":1e400}', "{"])
    expect(() => parseJson(invalid)).toThrow();
  const doc = {
    problem_id: "abc",
    schema_version: "1.0.0",
    metadata: { title: "a" },
    problem: { kind: "optimization" },
    policy: {
      time_limit_seconds: 1,
      budget: 0,
      currency: "USD",
      max_relative_gap: 0,
      allow_quantum: false,
      allow_qpu: false,
      require_feasible: true,
    },
  } satisfies Stored;
  const { problem_id: id, ...expected } = doc;
  expect(id).toBe("abc");
  expect(withoutId(doc)).toEqual(expected);
  expect(doc.problem_id).toBe("abc");
});
