"use client";
import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { Plus, FileText, ChevronLeft, ChevronRight } from "lucide-react";
import { useState } from "react";
import { PageHeading, useAccount } from "../shell";
import { Button } from "../ui/button";
import { problemKey, problemsApi, errorMessage } from "@/lib/problems";

export function ProblemList() {
  const account = useAccount();
  const [offset, setOffset] = useState(0);
  const query = useQuery({
    queryKey: [...problemKey(account), "list", offset],
    queryFn: ({ signal }) => problemsApi.list(offset, signal),
  });
  return (
    <>
      <PageHeading
        title="Problems"
        description="Stored computational problems in your workspace."
        action={
          account.role !== "viewer" && (
            <Button asChild>
              <Link href="/problems/new">
                <Plus size={16} />
                New problem
              </Link>
            </Button>
          )
        }
      />
      <section className="panel" aria-label="Stored problems">
        <div className="list-head between">
          <h2>Problem library</h2>
          <span className="version-label">
            <FileText size={14} />
            QX-IR
          </span>
        </div>
        {query.isPending ? (
          <p role="status" className="pad">
            Loading problems…
          </p>
        ) : query.isError ? (
          <div className="pad">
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
          </div>
        ) : query.data.length === 0 ? (
          <div className="pad problem-empty">
            <FileText size={28} />
            <h3>{offset ? "No more problems" : "No problems yet"}</h3>
            <p>
              {offset
                ? "Return to the previous page."
                : "Create a draft from a description, then review its constraints and compute policy."}
            </p>
            {offset === 0 && account.role !== "viewer" && (
              <Button asChild>
                <Link href="/problems/new">Create a problem</Link>
              </Button>
            )}
          </div>
        ) : (
          <table className="problem-table">
            <thead>
              <tr>
                <th scope="col">Problem</th>
                <th scope="col">Type</th>
                <th scope="col">IR</th>
                <th scope="col" className="numeric">
                  Variables
                </th>
                <th scope="col" className="numeric">
                  Constraints
                </th>
              </tr>
            </thead>
            <tbody>
              {query.data.map((doc) => (
                <tr key={doc.problem_id}>
                  <th scope="row">
                    <Link
                      className="problem-link"
                      prefetch={false}
                      href={`/problems/${doc.problem_id}`}
                    >
                      {doc.metadata.title}
                    </Link>
                    <code className="break-all">{doc.problem_id}</code>
                  </th>
                  <td data-label="Type">
                    {doc.problem.kind.replaceAll("_", " ")}
                  </td>
                  <td data-label="IR">{doc.schema_version}</td>
                  <td data-label="Variables" className="numeric">
                    {doc.variables?.length ?? 0}
                  </td>
                  <td data-label="Constraints" className="numeric">
                    {doc.constraints?.length ?? 0}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        <div className="list-footer between flex-wrap">
          <p>
            {query.isSuccess
              ? query.data.length
                ? `Showing ${offset + 1}–${offset + query.data.length} · UUID order`
                : "No results on this page"
              : "Loading problem list"}
          </p>
          <div className="flex gap-2">
            <Button
              variant="outline"
              disabled={offset === 0 || query.isFetching}
              onClick={() => setOffset(offset - 20)}
            >
              <ChevronLeft size={16} />
              Previous
            </Button>
            <Button
              variant="outline"
              disabled={query.data?.length !== 20 || query.isFetching}
              onClick={() => setOffset(offset + 20)}
            >
              Next
              <ChevronRight size={16} />
            </Button>
          </div>
        </div>
      </section>
      <p className="mt-4">
        Confirmation is checked for your account in each problem’s review. The
        list does not infer review or execution status.
      </p>
    </>
  );
}
