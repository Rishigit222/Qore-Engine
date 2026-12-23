"use client";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { ArrowLeft } from "lucide-react";
import { PageHeading, useAccount } from "../shell";
import { Button } from "../ui/button";
import { problemKey, problemsApi, errorMessage } from "@/lib/problems";
import { DocumentView } from "./document";
import { ReviewActions } from "./review-actions";

export function ProblemDetail({ id }: { id: string }) {
  const account = useAccount();
  const query = useQuery({
    queryKey: [...problemKey(account), "detail", id],
    queryFn: ({ signal }) => problemsApi.get(id, signal),
  });
  return (
    <>
      <Link href="/problems" className="problem-back" prefetch={false}>
        <ArrowLeft size={16} />
        All problems
      </Link>
      <PageHeading
        title="Problem details"
        description="Review the saved formulation, extract features and inspect solver recommendations."
      />
      {query.isPending ? (
        <p role="status" className="panel pad">
          Loading problem…
        </p>
      ) : query.isError ? (
        <section className="panel pad">
          <p role="alert" className="auth-error">
            {errorMessage(query.error)}
          </p>
          <Button
            variant="outline"
            className="mt-4"
            onClick={() => query.refetch()}
          >
            Retry
          </Button>
        </section>
      ) : (
        <>
          <p className="mb-4 break-all">
            <code>{query.data.problem_id}</code>
          </p>
          <div className="problem-grid">
            <DocumentView doc={query.data} />
            <ReviewActions key={query.data.problem_id} doc={query.data} />
          </div>
        </>
      )}
    </>
  );
}
