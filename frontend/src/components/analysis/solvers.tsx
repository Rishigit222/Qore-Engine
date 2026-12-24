"use client";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { CheckCircle2, CircleAlert } from "lucide-react";
import { useAccount } from "../shell";
import { Facts, JsonView } from "../problems/document";
import { routingApi, routingKey, backendKind } from "@/lib/routing";
import { LoadError } from "./common";

export function Solvers() {
  const account = useAccount();
  const [filter, setFilter] = useState("all");
  const [search, setSearch] = useState("");
  const catalog = useQuery({
    queryKey: [...routingKey(account), "catalog"],
    queryFn: ({ signal }) => routingApi.catalog(signal),
    retry: false,
    staleTime: 60000,
  });
  const devices = useQuery({
    queryKey: [...routingKey(account), "devices"],
    queryFn: ({ signal }) => routingApi.devices(signal),
    retry: false,
    staleTime: 60000,
  });
  const rows = (catalog.data ?? []).filter(
    (e) =>
      e.id.toLowerCase().includes(search.toLowerCase().trim()) &&
      (filter === "all" || (filter === "available") === "backend" in e),
  );
  return (
    <section className="panel pad problem-stack" aria-label="Solver registry">
      <h2>Registered solvers</h2>
      <p>
        Availability describes the configured registry, not a guarantee of
        compatibility, a hardware run, or a performance result.
      </p>
      <div className="analysis-filters">
        <label className="problem-field">
          Search solver ID
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Solver ID"
          />
        </label>
        <label className="problem-field">
          Availability
          <select
            aria-label="Availability"
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
          >
            <option value="all">All solvers</option>
            <option value="available">Available</option>
            <option value="unavailable">Unavailable</option>
          </select>
        </label>
      </div>
      {catalog.isPending ? (
        <p role="status">Loading solver registry…</p>
      ) : catalog.isError ? (
        <LoadError error={catalog.error} retry={() => void catalog.refetch()} />
      ) : !rows.length ? (
        <p role="status">No solvers match this filter.</p>
      ) : (
        <table className="problem-table analysis-table">
          <thead>
            <tr>
              <th scope="col">Solver ID / capabilities</th>
              <th scope="col">Backend</th>
              <th scope="col">Availability</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((entry) => {
              const available = "backend" in entry;
              const backend = backendKind(
                entry.id,
                available ? entry.backend.id : undefined,
                catalog.data,
                devices.data ?? [],
              );
              return (
                <tr key={entry.id}>
                  <th scope="row">
                    <strong className="break-all">{entry.id}</strong>
                    {available && (
                      <details className="analysis-details">
                        <summary>
                          Version {entry.version} · capabilities
                        </summary>
                        <Facts
                          aligned
                          items={[
                            ["Problem types", entry.problem_types.join(", ")],
                            [
                              "Variable types",
                              entry.variable_types.join(", ") || "Not declared",
                            ],
                            ["Hardware", entry.backend.hardware.join(", ")],
                            ["Paid backend", entry.backend.paid ? "Yes" : "No"],
                            [
                              "Maximum variables",
                              entry.limits.max_variables ?? "Not declared",
                            ],
                            [
                              "Maximum constraints",
                              entry.limits.max_constraints ?? "Not declared",
                            ],
                            [
                              "Maximum time (s)",
                              entry.limits.max_time_seconds ?? "Not declared",
                            ],
                            [
                              "Maximum qubits",
                              entry.limits.max_qubits ?? "Not declared",
                            ],
                            [
                              "Cost estimation",
                              entry.supports_cost_estimation
                                ? "Supported"
                                : "Not declared",
                            ],
                            [
                              "Quality estimation",
                              entry.supports_quality_estimation
                                ? "Supported"
                                : "Not declared",
                            ],
                            [
                              "Verification",
                              entry.verification_requirements.join("; "),
                            ],
                            [
                              "Restrictions",
                              entry.limits.restrictions?.join("; ") ||
                                "None declared",
                            ],
                          ]}
                        />
                        <details>
                          <summary>Input schema</summary>
                          <JsonView value={entry.input_schema} />
                        </details>
                      </details>
                    )}
                  </th>
                  <td data-label="Backend">
                    <div className="analysis-cell">
                      <span>{backend.backendLabel}</span>
                      <code className="block break-all">{backend.backend}</code>
                    </div>
                  </td>
                  <td data-label="Availability">
                    {available ? (
                      <span className="status">
                        <CheckCircle2 size={16} aria-hidden="true" /> Available
                      </span>
                    ) : (
                      <>
                        <div className="analysis-cell">
                          <span className="status warning">
                            <CircleAlert size={16} aria-hidden="true" />{" "}
                            Unavailable
                          </span>
                          <p>{entry.reason.replaceAll("_", " ")}</p>
                        </div>
                      </>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      )}
      {devices.isPending && <p role="status">Loading quantum device modes…</p>}
      {devices.isError && (
        <LoadError error={devices.error} retry={() => void devices.refetch()} />
      )}
      <p>
        {rows.length} solver entries shown. A simulator or mock is never
        physical hardware.
      </p>
    </section>
  );
}
