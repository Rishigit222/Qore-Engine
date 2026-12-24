"use client";
import { Canvas, useFrame, useThree } from "@react-three/fiber";
import { Line, OrbitControls } from "@react-three/drei";
import {
  useEffect,
  useRef,
  useSyncExternalStore,
  type RefObject,
  type ComponentRef,
} from "react";
import { Vector3 } from "three";
import type { RoutingNode } from "@/lib/routing";

type Point = [number, number, number];
const input: Point = [-4, 0, 0];
const router: Point = [-1, 0, 0];
const colorTokens = ["surface", "text", "classical", "quantum"] as const;
type Palette = Record<(typeof colorTokens)[number], string>;

function CanvasGuard({ unavailable }: { unavailable: () => void }) {
  const canvas = useThree((s) => s.gl.domElement);
  useEffect(() => {
    const lost = () => unavailable();
    canvas.addEventListener("webglcontextlost", lost);
    return () => canvas.removeEventListener("webglcontextlost", lost);
  }, [canvas, unavailable]);
  return null;
}

type SceneLabel = { text: string; position: Point };

function ProjectedLabels({
  labels,
  overlay,
}: {
  labels: SceneLabel[];
  overlay: RefObject<HTMLDivElement | null>;
}) {
  const point = useRef(new Vector3());
  useFrame(({ camera, size }) => {
    camera.updateMatrixWorld();
    if (!overlay.current) return;
    labels.forEach(({ position }, i) => {
      const label = overlay.current?.children[i] as HTMLElement | undefined;
      if (!label) return;
      const p = point.current.set(...position).project(camera);
      const visible =
        p.z >= -1 && p.z <= 1 && Math.abs(p.x) <= 1 && Math.abs(p.y) <= 1;
      label.style.visibility = visible ? "visible" : "hidden";
      label.style.left = (p.x / 2 + 0.5) * size.width + "px";
      label.style.top = (-p.y / 2 + 0.5) * size.height + "px";
    });
  });
  return null;
}
function nodePosition(count: number, index: number): Point {
  return [2.8, ((count - 1) / 2 - index) * 1.55, 0];
}
function labelPosition(point: Point): Point {
  return [point[0], point[1] - 0.57, point[2]];
}
function sceneLabels(nodes: RoutingNode[]): SceneLabel[] {
  return [
    { text: "Problem", position: labelPosition(input) },
    { text: "Router", position: labelPosition(router) },
    ...nodes.map((node, i) => ({
      text: node.id + " · " + node.status + (node.jobSolver ? " · job" : ""),
      position: labelPosition(nodePosition(nodes.length, i)),
    })),
  ];
}

function SceneContent({
  nodes,
  palette,
  inspected,
  inspect,
  unavailable,
  reset,
}: {
  nodes: RoutingNode[];
  palette: Palette;
  inspected?: string;
  inspect: (id: string) => void;
  unavailable: () => void;
  reset: number;
}) {
  const controls = useRef<ComponentRef<typeof OrbitControls>>(null);
  useEffect(() => {
    controls.current?.reset();
  }, [reset]);
  const extent = Math.max(4, nodes.length * 1.5);
  return (
    <>
      <CanvasGuard unavailable={unavailable} />
      <OrbitControls
        ref={controls}
        makeDefault
        enableDamping={false}
        autoRotate={false}
        minDistance={4}
        maxDistance={extent * 4}
        enablePan={false}
      />
      <Line
        points={[input, router]}
        color={
          nodes.some((n) => n.status === "recommended")
            ? palette.classical
            : palette.text
        }
        lineWidth={nodes.some((n) => n.status === "recommended") ? 3 : 2}
      />
      <group position={input}>
        <mesh>
          <sphereGeometry args={[0.45, 24, 16]} />
          <meshStandardMaterial color={palette.text} roughness={0.7} />
        </mesh>
      </group>
      <group position={router}>
        <mesh rotation={[0.4, 0.25, 0]}>
          <torusGeometry args={[0.4, 0.15, 12, 32]} />
          <meshStandardMaterial color={palette.text} roughness={0.7} />
        </mesh>
      </group>
      {nodes.map((node, i) => {
        const position = nodePosition(nodes.length, i);
        const recommended = node.status === "recommended";
        const excluded = node.status === "excluded";
        const color =
          node.kind === "classical"
            ? palette.classical
            : node.kind === "quantum"
              ? palette.quantum
              : palette.text;
        return (
          <group key={node.id}>
            <Line
              points={[router, [0.4, position[1], 0], position]}
              color={
                recommended
                  ? palette.classical
                  : node.jobSolver
                    ? color
                    : palette.text
              }
              lineWidth={recommended ? 4 : node.jobSolver ? 3 : 1.5}
              transparent
              opacity={excluded ? 0.38 : 1}
              dashed={excluded}
              dashSize={0.17}
              gapSize={0.12}
            />
            <group position={position}>
              <mesh
                onClick={(event) => {
                  event.stopPropagation();
                  inspect(node.id);
                }}
                rotation={[0.28, 0.44, 0]}
              >
                {node.kind === "classical" ? (
                  <boxGeometry args={[0.72, 0.72, 0.72]} />
                ) : node.kind === "quantum" ? (
                  <octahedronGeometry args={[0.58]} />
                ) : node.kind === "hybrid" ? (
                  <dodecahedronGeometry args={[0.5]} />
                ) : (
                  <sphereGeometry args={[0.4, 16, 12]} />
                )}
                <meshStandardMaterial
                  color={color}
                  roughness={0.55}
                  transparent={excluded}
                  opacity={excluded ? 0.48 : 1}
                />
              </mesh>
              {(inspected === node.id || recommended) && (
                <mesh rotation={[Math.PI / 2, 0, 0]} position={[0, -0.48, 0]}>
                  <torusGeometry args={[0.55, 0.035, 8, 32]} />
                  <meshBasicMaterial
                    color={recommended ? palette.classical : palette.text}
                  />
                </mesh>
              )}
            </group>
          </group>
        );
      })}
    </>
  );
}

function subscribeTheme(cb: () => void) {
  const observer = new MutationObserver(cb);
  observer.observe(document.documentElement, {
    attributes: true,
    attributeFilter: ["class"],
  });
  return () => observer.disconnect();
}

function readTheme() {
  const style = getComputedStyle(document.documentElement);
  return colorTokens
    .map((token) => style.getPropertyValue("--" + token).trim())
    .join("|");
}

export function RoutingScene(props: {
  nodes: RoutingNode[];
  inspected?: string;
  inspect: (id: string) => void;
  unavailable: () => void;
  reset: number;
}) {
  const colors = useSyncExternalStore(subscribeTheme, readTheme, () => "");
  const overlay = useRef<HTMLDivElement>(null);
  if (!colors) return <p role="status">Preparing scene…</p>;
  const palette = Object.fromEntries(
    colorTokens.map((token, i) => [token, colors.split("|")[i]]),
  ) as Palette;
  const distance = Math.max(11.5, props.nodes.length * 2.6);
  const labels = sceneLabels(props.nodes);
  return (
    <div
      className="routing-canvas"
      aria-hidden="true"
      data-testid="routing-canvas"
    >
      <Canvas
        frameloop="demand"
        dpr={[1, 1.5]}
        camera={{
          position: [1.2, 0.65, distance],
          fov: 45,
          near: 0.1,
          far: 1000,
        }}
        flat
        fallback={<span>Use the solver list below.</span>}
      >
        <color attach="background" args={[palette.surface]} />
        <ambientLight intensity={1.8} />
        <directionalLight position={[3, 6, 8]} intensity={2} />
        <SceneContent {...props} palette={palette} />
        <ProjectedLabels labels={labels} overlay={overlay} />
      </Canvas>
      <div className="routing-label-layer" ref={overlay}>
        {labels.map((label) => (
          <span key={label.text} className="routing-3d-label">
            {label.text}
          </span>
        ))}
      </div>
    </div>
  );
}
