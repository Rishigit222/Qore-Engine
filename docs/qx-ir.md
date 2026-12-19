# Phase 2 — QX-IR 1.0.0

The canonical app stores problems without executing them. Run Alembic upgrade head
before serving. Revision 0002_problems creates a UUID primary key and a JSONB
document containing the schema version. Downgrading drops the table and its data.
Use a disposable test database only. The HTTP API has no authentication or tenant
isolation yet. Keep it private and avoid secrets in metadata or references.

## POST /api/v1/problems

Send application/json. Each submission gets a fresh server-generated UUIDv4.
The request below is also available in backend/examples/problem.json.

```json
{
  "schema_version": "1.0.0",
  "problem": {"kind": "optimization"},
  "metadata": {"title": "Reserve worker capacity"},
  "variables": [{"name": "workers", "type": "integer", "lower": 0, "upper": 10}],
  "objective": {"direction": "minimize", "coefficients": {"workers": 4}},
  "constraints": [{"name": "capacity", "coefficients": {"workers": 2}, "operator": ">=", "rhs": 6}],
  "data": [],
  "policy": {"time_limit_seconds": 30, "budget": 1.5, "currency": "USD", "max_relative_gap": 0.01, "allow_quantum": false, "allow_qpu": false}
}
```

## HTTP 201 and GET /api/v1/problems/640400cb-b0d6-47e3-b4ba-ebea59ef9da3

The GET returns 200 with the same document. This illustrative response uses a fixed
example UUID. Replace it with the problem_id from your POST.

```json
{
  "schema_version": "1.0.0",
  "problem": {
    "kind": "optimization"
  },
  "metadata": {
    "title": "Reserve worker capacity",
    "description": null,
    "seed": null
  },
  "policy": {
    "time_limit_seconds": 30,
    "budget": 1.5,
    "currency": "USD",
    "max_relative_gap": 0.01,
    "require_feasible": true,
    "allow_quantum": false,
    "allow_qpu": false
  },
  "variables": [
    {
      "name": "workers",
      "type": "integer",
      "lower": 0,
      "upper": 10
    }
  ],
  "objective": {
    "coefficients": {
      "workers": 4
    },
    "direction": "minimize"
  },
  "constraints": [
    {
      "coefficients": {
        "workers": 2
      },
      "name": "capacity",
      "operator": ">=",
      "rhs": 6
    }
  ],
  "data": [],
  "problem_id": "640400cb-b0d6-47e3-b4ba-ebea59ef9da3"
}
```

## GET /api/v1/problems?limit=1&offset=0

HTTP 200 returns an array sorted by UUID ascending. The default limit is 20,
maximum 100. Offset starts at zero. Concurrent inserts can shift pages.

```json
[
  {
    "schema_version": "1.0.0",
    "problem": {
      "kind": "optimization"
    },
    "metadata": {
      "title": "Reserve worker capacity",
      "description": null,
      "seed": null
    },
    "policy": {
      "time_limit_seconds": 30,
      "budget": 1.5,
      "currency": "USD",
      "max_relative_gap": 0.01,
      "require_feasible": true,
      "allow_quantum": false,
      "allow_qpu": false
    },
    "variables": [
      {
        "name": "workers",
        "type": "integer",
        "lower": 0,
        "upper": 10
      }
    ],
    "objective": {
      "coefficients": {
        "workers": 4
      },
      "direction": "minimize"
    },
    "constraints": [
      {
        "coefficients": {
          "workers": 2
        },
        "name": "capacity",
        "operator": ">=",
        "rhs": 6
      }
    ],
    "data": [],
    "problem_id": "640400cb-b0d6-47e3-b4ba-ebea59ef9da3"
  }
]
```

An empty page returns []. Unknown UUIDs return 404. Invalid documents,
unsupported versions, invalid IDs and pagination return 422. Database
connection failures return 503. Errors use the gateway request ID envelope.

## Representation

Use problem.kind to select one of the following forms. These are example
problem fields within the common document. Adapt the other fields as described.

- optimization requires an objective. Each coefficients map gives a linear sum
  of named decision variables with finite nonzero weights. Minimize or maximize
  this sum. Constraints compare a sum with rhs using <=, == or >=.
- constraint_satisfaction requires constraints and omits the objective.
- scheduling uses positive integer durations, one resource per task and an
  acyclic list of predecessor names in after.
- graph uses named nodes and directed or undirected edges. Weight defaults to 1.
  Operation is a descriptive identifier. No algorithm is selected.
- search references the transition dataset by its declared input name.
- scientific records method, discipline, units and positive numerical tolerance.

```json
[
  {"kind":"optimization"},
  {"kind":"constraint_satisfaction"},
  {"kind":"scheduling","time_unit":"hour","tasks":[{"name":"build","duration":1,"resource":"cpu"}]},
  {"kind":"graph","operation":"connectivity","directed":false,"nodes":["a","b"],"edges":[{"source":"a","target":"b"}]},
  {"kind":"search","initial_state":"a","goal":"b","transitions_data":"steps"},
  {"kind":"scientific","discipline":"physics","method":"integration","units":{"t":"s"},"tolerance":0.001}
]
```

Example data for the search form

```json
[{"name":"steps","reference":"dataset:transitions-v1","format":"json"}]
```

References are opaque strings. The optional sha256 is a lowercase hex digest.
No content is fetched or verified. Metadata supports a title, description and
nonnegative seed. Domains have inclusive finite bounds. Binary requires 0 and 1,
integer requires integral JSON bounds, and continuous accepts fractional bounds.
Variable, constraint and dataset names are unique within their own groups.

Time is positive integer seconds. Budget is a nonnegative monetary ceiling in
the specified three-letter currency code. Zero permits no spending. The maximum
relative objective gap is a fraction in [0,1]. Feasibility defaults to required.
Quantum and physical QPU permissions default to false. QPU permission requires
quantum permission. These are declarations for later execution phases.

The standalone schema in backend/examples/qx-ir.schema.json describes the
stored response. Cross-reference, cycle, bound and policy checks also require
Pydantic validation. Version 1.0.0 covers linear expressions and numeric domains.
It does not prove feasibility or optimality. JSON object order is immaterial.
