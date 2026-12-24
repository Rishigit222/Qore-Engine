"use client";
import { useState } from "react";
import type { Decision, Stored } from "@/lib/problems";
import { DocumentView } from "./document";
import { ReviewActions } from "./review-actions";
import { RoutingView } from "../routing/routing-view";

export function ReviewedProblem({ doc }: { doc: Stored }) {
  const [decision, setDecision] = useState<Decision | null>(null);
  return (
    <div className="problem-stack">
      <div className="problem-grid">
        <DocumentView doc={doc} />
        <ReviewActions doc={doc} onDecision={setDecision} />
      </div>
      {decision && (
        <div id="routing-graph">
          <RoutingView key={decision.decision_id} decision={decision} />
        </div>
      )}
    </div>
  );
}
