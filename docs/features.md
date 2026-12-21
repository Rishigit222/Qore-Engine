# Phase 4 feature extraction

Run `uv run alembic upgrade head` from backend with the application database
configured. Migration 0003_features adds qx_features. Downgrading drops only
that table when returning to 0002_problems.

[Sign in](auth.md) first. Create a problem through POST /api/v1/problems. Set PROBLEM_ID to the returned
UUID. From backend, request structural features alone or include a placement
snapshot as the JSON body.

```sh
url="$BASE_URL/api/v1/problems/$PROBLEM_ID/features"
curl -b "$COOKIE_JAR" -H "X-QX-CSRF: $CSRF" -X POST "$url"
curl -b "$COOKIE_JAR" -H "X-QX-CSRF: $CSRF" -H 'Content-Type: application/json' --data @examples/placement.json "$url"
```

HTTP 200 returns a Features 1.0.0 vector. Unknown IDs return 404. Invalid
UUIDs or placement documents return 422. No model, data reference retrieval,
solver or cloud API is involved. The Python entry point is
`app.services.features.extract(problem, placement=None)`.

## Structural fields

- variable_count (n), constraint_count (m) and variable_types count declared
  variables, explicit constraint rows and occurrences by type. Missing types
  have count zero. Domain bounds do not add rows.
- constraint_nonzeros (k) counts stored coefficients. constraint_density is
  k/(n*m) and sparsity is (n*m-k)/(n*m). Both are null for empty matrices.
- objective_structure is linear or absent. objective_terms counts nonzero
  coefficients. objective_direction is minimize, maximize or null.
- interaction_groups maps each multi-variable constraint to sorted variable
  names. Every pair in a group interacts. Linear objective terms alone do
  not imply interaction. Grouping avoids expanding quadratic pair lists.
- graph_nodes and graph_edges count explicit graph records, including repeated
  edges. Both are null for other kinds.
- estimated_formulation_units adds n + m + k + objective_terms + graph nodes
  and edges where present. This size proxy excludes implicit task, search,
  scientific and placement structure. It does not predict runtime or hardness.

## Placement

QX-IR 1.1.0 uses embedded placement when no body is provided. An explicit body
selects a separate snapshot without changing the problem. QX-IR 1.0 has no inventory field. Supply a snapshot explicitly. Without it
cloud is null. Each workload has a name, requested CPU in integer millicores,
memory in MiB and a nonempty allowed_regions list. Each resource supplies
available capacity in the same units and one region. Quantities must be
positive. Submit affinities explicitly, using [] when there are none.
Each unordered pair of distinct known workloads can appear once. The kind
is affinity or anti_affinity. Limits are 1000 workloads, 1000 resources,
100 regions per workload and 5000 rules.

Cloud fields report both counts, total demand and available capacity,
and separate demand/capacity ratios. Ratios above 1 indicate aggregate
overcommitment. Region matching is exact and case sensitive. Duplicate region
names count once per workload. region_compatible_counts counts matching
resources per workload. region_compatibility divides matching pairs by all
possible workload-resource pairs. The example gives CPU 4000/3000, memory
4096/8192, region compatibility 3/4 and one anti-affinity rule. Rules are
counted by kind. These metrics do not establish placement feasibility or
verify that the caller supplied inventory for the right problem.

## Persistence

The key combines problem ID, feature schema version and input_digest
(SHA-256 of the validated placement model's compact JSON or the text null).
List order matters. Repeated requests recompute deterministically and use
conflict-safe insertion. Different snapshots coexist. The database stores
the supplied inventory alongside the vector, so omit secrets. Deleting the
parent problem cascades to its features. No change to QX-IR is required.
