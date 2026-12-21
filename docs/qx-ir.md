# Phase 2 — QX-IR 1.0.0 and 1.1.0

## Deployment and existing data

Stop old application instances before migrating. Back up the database and run
`uv run alembic upgrade head` from backend with the database environment set.
Do not run older unscoped binaries against the migrated database.

Revision 0004_tenants assigns existing problems and feature rows to the reserved
legacy scope `00000000-0000-0000-0000-000000000000`. Historical records do not
identify owners. No assignment to a real customer is inferred. Both tenant
columns are required without a database default. A composite foreign key
ensures every feature belongs to a problem in the same tenant. Downgrade
to 0003_features is blocked for nonlegacy ownership or non-1.0.0 documents.
Do not downgrade further on a populated database.

Set QX_TENANT_ID to a UUID on the backend. Local and test use the legacy
scope when unset. Staging and production return 503 for problem routes
without a configured scope. Compose is local only. Tenant scope comes from
the server. A tenant_id in a request body is rejected and client headers
cannot select the tenant. Other tenants' IDs return 404 and list pagination
applies after filtering. This is application-level scoping without database
row-level security or user authentication. Anyone reaching the instance
shares its scope. Keep access private.

## Cloud placement 1.1.0

POST the [cloud example](../backend/examples/cloud-problem.json) from backend.

```sh
curl -H 'Content-Type: application/json' --data @examples/cloud-problem.json \
  http://localhost:8000/api/v1/problems
```

The 201 response includes the submitted normalized fields and a server-assigned
problem_id. GET by ID and list return the stored version. The schema_version
discriminator selects either the original six families in 1.0.0 or optimization
and constraint satisfaction with required placement in 1.1.0. The latter embeds
workloads, resources and explicit affinity rules with the [placement units and
bounds](features.md). Region or capacity shortfalls are valid inputs. The API
does not infer prices, assignments or relationships between placement names
and linear variables. It does not solve or certify feasibility.

POST /api/v1/compiler/validate accepts either creation format. Existing natural
language parsing still produces 1.0.0. The versioned response schema is in
[examples/qx-ir.schema.json](../backend/examples/qx-ir.schema.json).

## Original 1.0.0 examples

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
