"use client";
import dynamic from "next/dynamic";
import { useSyncExternalStore } from "react";
import { Button } from "../ui/button";
import { errorMessage } from "@/lib/problems";
import type { ChartPoint } from "./chart";

const Chart = dynamic(() => import("./chart").then((m) => m.TimeChart), {
  ssr: false,
  loading: () => <p role="status">Loading chart…</p>,
});
const narrow = "(max-width: 740px)";
function subscribe(listener: () => void) {
  const mq = matchMedia(narrow);
  mq.addEventListener("change", listener);
  return () => mq.removeEventListener("change", listener);
}
export function EvidenceChart({ points }: { points: ChartPoint[] }) {
  const small = useSyncExternalStore(
    subscribe,
    () => matchMedia(narrow).matches,
    () => true,
  );
  return small ? (
    <p>Chart available on wider screens; all values are in the table above.</p>
  ) : (
    <Chart data={points} />
  );
}
export function LoadError({
  error,
  retry,
}: {
  error: unknown;
  retry: () => void;
}) {
  return (
    <div className="problem-stack">
      <p role="alert" className="auth-error">
        {errorMessage(error)}
      </p>
      <Button variant="outline" onClick={retry}>
        Retry
      </Button>
    </div>
  );
}
