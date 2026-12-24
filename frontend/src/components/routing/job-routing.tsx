"use client";
import { useQuery } from "@tanstack/react-query";
import { routingApi, routingKey, recordedDecision } from "@/lib/routing";
import { ApiError, errorMessage } from "@/lib/problems";
import type { Job } from "@/lib/jobs";
import { useAccount } from "../shell";
import { Button } from "../ui/button";
import { RoutingView } from "./routing-view";

export function JobRouting({ job }: { job: Job }) {
  const account = useAccount();
  const query = useQuery({
    queryKey: [...routingKey(account), "decision", job.decision_id],
    queryFn: ({ signal }) => routingApi.decision(job.decision_id!, signal),
    enabled: !!job.decision_id,
    retry: false,
    staleTime: Infinity,
  });
  let decision;
  let error: unknown;
  if (query.data && !query.isError) {
    try {
      decision = recordedDecision(job, query.data);
    } catch (e) {
      error = e;
    }
  }
  return (
    <div className="mt-6" id="job-routing-graph">
      {decision ? (
        <RoutingView
          key={decision.decision_id}
          decision={decision}
          jobSolver={job.solver_id}
        />
      ) : (
        <section className="panel pad problem-stack" aria-label="Routing graph">
          <h2>Routing graph</h2>
          {!job.decision_id ? (
            <p role="status">
              No recorded routing decision is linked to this job.
            </p>
          ) : query.isPending ? (
            <p role="status">Loading the recorded routing decision…</p>
          ) : (
            <>
              <p role="alert" className="auth-error">
                {query.error instanceof ApiError && query.error.status === 404
                  ? "Recorded routing decision not found or unavailable to your account."
                  : errorMessage(error ?? query.error)}
              </p>
              <Button variant="outline" onClick={() => query.refetch()}>
                Retry routing evidence
              </Button>
            </>
          )}
        </section>
      )}
    </div>
  );
}
