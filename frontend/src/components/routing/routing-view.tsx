"use client";
import dynamic from "next/dynamic";
import {
  Component,
  useEffect,
  useState,
  useSyncExternalStore,
  type ReactNode,
} from "react";
import { useQuery } from "@tanstack/react-query";
import {
  ArrowRight,
  Box,
  Circle,
  Diamond,
  Hexagon,
  Network,
  RotateCcw,
} from "lucide-react";
import { useAccount } from "../shell";
import { Button } from "../ui/button";
import { Facts } from "../problems/document";
import {
  routingApi,
  routingKey,
  routingNodes,
  type RoutingNode,
} from "@/lib/routing";
import type { Decision } from "@/lib/problems";

const Scene = dynamic(
  () => import("./routing-scene").then((m) => m.RoutingScene),
  {
    ssr: false,
    loading: () => (
      <p role="status" className="routing-canvas">
        Loading interactive 3D view…
      </p>
    ),
  },
);

const media = "(max-width: 740px), (prefers-reduced-motion: reduce)";
function subscribe(cb: () => void) {
  const query = window.matchMedia(media);
  query.addEventListener("change", cb);
  return () => query.removeEventListener("change", cb);
}
function restricted() {
  return window.matchMedia(media).matches;
}

class SceneBoundary extends Component<
  { children: ReactNode; unavailable: () => void },
  { failed: boolean }
> {
  state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  componentDidCatch() {
    this.props.unavailable();
  }
  render() {
    return this.state.failed ? null : this.props.children;
  }
}

function KindIcon({ kind }: { kind: RoutingNode["kind"] }) {
  const Icon = {
    classical: Box,
    quantum: Diamond,
    hybrid: Hexagon,
    unknown: Circle,
  }[kind];
  return (
    <Icon size={20} aria-hidden="true" className={"kind-icon kind-" + kind} />
  );
}

function statusLabel(node: RoutingNode) {
  return {
    recommended: "Recommended",
    alternative: "Alternative",
    excluded: "Excluded",
  }[node.status];
}

function CandidateList({
  nodes,
  inspected,
  inspect,
  diagram,
}: {
  nodes: RoutingNode[];
  inspected: string | undefined;
  inspect: (id: string) => void;
  diagram: boolean;
}) {
  return (
    <div
      className={
        diagram
          ? "routing-diagram" +
            (nodes.some((n) => n.status === "recommended")
              ? " has-recommendation"
              : "")
          : "routing-list"
      }
    >
      {diagram && (
        <div className="routing-inputs" aria-hidden="true">
          <span className="routing-stage">
            <Circle size={20} /> Problem
          </span>
          <ArrowRight size={20} className="routing-arrow" />
          <span className="routing-stage">
            <Network size={20} /> Router
          </span>
        </div>
      )}
      <ul aria-label="Solver candidates" className="routing-candidates">
        {nodes.map((node) => (
          <li key={node.id} className={"routing-branch branch-" + node.status}>
            <button
              type="button"
              className="routing-node"
              aria-pressed={inspected === node.id}
              onClick={() => inspect(node.id)}
            >
              <KindIcon kind={node.kind} />
              <span className="routing-node-text">
                <strong>{node.id}</strong>
                <span>{node.backendLabel}</span>
                <span className={"routing-status status-" + node.status}>
                  {statusLabel(node)}
                  {node.jobSolver ? " · Job solver" : ""}
                </span>
              </span>
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}

export function RoutingView({
  decision,
  jobSolver,
}: {
  decision: Decision;
  jobSolver?: string;
}) {
  const account = useAccount();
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
  const nodes = routingNodes(
    decision,
    catalog.data ?? [],
    devices.data ?? [],
    jobSolver,
  );
  const [view, setView] = useState<"2D" | "3D" | "List">("2D");
  const [inspected, setInspected] = useState(
    decision.selected?.solver_id ?? nodes[0]?.id,
  );
  const [failed, setFailed] = useState(false);
  const [reset, setReset] = useState(0);
  const narrowOrReduced = useSyncExternalStore(
    subscribe,
    restricted,
    () => true,
  );
  const mode = view === "3D" && (narrowOrReduced || failed) ? "2D" : view;
  const selected = nodes.find((n) => n.id === inspected);
  // Probe only on explicit 3D intent. No graphics context is created on the
  // default route, on phones, or while the user prefers reduced motion.
  function open3D() {
    if (narrowOrReduced || failed || view === "3D") return;
    try {
      const context = document.createElement("canvas").getContext("webgl2");
      if (!context) throw Error("WebGL2 unavailable");
      context.getExtension("WEBGL_lose_context")?.loseContext();
      setView("3D");
    } catch {
      setFailed(true);
      setView("2D");
    }
  }
  // Do not automatically resume the 3D view when resizing back to desktop.
  useEffect(() => {
    const query = window.matchMedia(media);
    const onChange = () => {
      if (query.matches) setView((v) => (v === "3D" ? "2D" : v));
    };
    query.addEventListener("change", onChange);
    return () => query.removeEventListener("change", onChange);
  }, []);

  return (
    <section
      className="panel pad problem-stack routing-panel"
      aria-label="Routing graph"
    >
      <div className="between flex-wrap">
        <h2>Routing graph</h2>
        <div role="group" aria-label="Graph view" className="routing-modes">
          {(["2D", "3D", "List"] as const).map((label) => (
            <Button
              key={label}
              variant={mode === label ? "default" : "outline"}
              aria-pressed={mode === label}
              disabled={
                label === "3D" && (narrowOrReduced || failed || !nodes.length)
              }
              onClick={() => (label === "3D" ? open3D() : setView(label))}
            >
              {label}
            </Button>
          ))}
        </div>
      </div>
      <p>
        Problem → router ({decision.strategy.replaceAll("_", " ")}) → solver
        candidates.
        {decision.selected
          ? " Recommended path is highlighted."
          : " No compatible solver was recommended."}
        {jobSolver &&
          ` This job requested ${jobSolver}; this is not proof of execution.`}
      </p>
      <p>{decision.explanation}</p>
      <p className="break-all">
        Decision <code>{decision.decision_id}</code>
      </p>
      {catalog.isPending || devices.isPending ? (
        <p role="status">Loading backend classifications…</p>
      ) : null}
      {(catalog.isError || devices.isError) && (
        <div className="problem-stack">
          <p role="alert">
            Backend classification unavailable for some solvers. Recorded
            decision reasons are still shown.
          </p>
          <Button
            variant="outline"
            onClick={() => {
              void catalog.refetch();
              void devices.refetch();
            }}
          >
            Retry backend classifications
          </Button>
        </div>
      )}
      {narrowOrReduced && (
        <p>
          2D and text views are available on small screens or with reduced
          motion.
        </p>
      )}
      {failed && (
        <p role="status">
          3D unavailable on this browser. The 2D and text views show the same
          evidence.
        </p>
      )}
      {mode === "3D" && (
        <>
          <div className="between flex-wrap">
            <p>
              Drag to rotate, scroll to zoom. Select a solver in the scene or
              list.
            </p>
            <Button variant="outline" onClick={() => setReset((n) => n + 1)}>
              <RotateCcw size={16} /> Reset view
            </Button>
          </div>
          <SceneBoundary unavailable={() => setFailed(true)}>
            <Scene
              reset={reset}
              nodes={nodes}
              inspected={inspected}
              inspect={setInspected}
              unavailable={() => setFailed(true)}
            />
          </SceneBoundary>
          <h3>Solver list — same decision</h3>
        </>
      )}
      {nodes.length ? (
        <CandidateList
          nodes={nodes}
          inspected={inspected}
          inspect={setInspected}
          diagram={mode === "2D"}
        />
      ) : (
        <p role="status">No solver candidates in this decision.</p>
      )}
      {selected && (
        <section
          className="routing-inspection problem-stack"
          aria-label="Solver inspection"
          aria-live="polite"
        >
          <h3 className="break-all">
            {selected.id} — {statusLabel(selected)}
            {selected.jobSolver ? " · Job solver" : ""}
          </h3>
          <p>{selected.reason}</p>
          <Facts
            aligned
            items={[
              ["Backend type", selected.backendLabel],
              ["Backend ID", selected.backend],
              ...(selected.candidate
                ? ([
                    ["Solver version", selected.candidate.solver_version],
                    [
                      "Estimated provider fee (USD)",
                      selected.candidate.cost_usd,
                    ],
                    ["Time limit (s)", selected.candidate.time_limit_seconds],
                  ] as [string, string | number][])
                : []),
            ]}
          />
          <p>
            Backend classifications reflect the current catalog. Recommendations
            and fees are historical estimates, not execution evidence.
          </p>
        </section>
      )}
    </section>
  );
}
