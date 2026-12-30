import { Html, Line } from "@react-three/drei";
import { useFrame } from "@react-three/fiber";
import { useEffect, useMemo, useRef } from "react";
import * as THREE from "three";
import {
  stateLabelColor,
  type AgentLiveSnapshot,
  type AgentSpec,
  type CoreShape,
} from "./agents";

export type QualityLevel = "low" | "medium" | "high";

interface AgentSphereProps {
  spec: AgentSpec;
  snapshot: AgentLiveSnapshot;
  selected: boolean;
  quality: QualityLevel;
  reducedMotion: boolean;
  micLevel: number;
  speakLevel: number;
  onSelect: (id: string) => void;
}

function CoreGeometry({ shape, color, r }: { shape: CoreShape; color: string; r: number }) {
  const matProps = {
    color,
    emissive: color,
    emissiveIntensity: 0.9,
    transparent: true,
    opacity: 0.9,
  };
  switch (shape) {
    case "star":
      return (
        <group>
          <mesh>
            <octahedronGeometry args={[r * 0.32, 0]} />
            <meshStandardMaterial {...matProps} emissiveIntensity={1.6} />
          </mesh>
          <mesh rotation={[Math.PI / 4, Math.PI / 4, 0]}>
            <octahedronGeometry args={[r * 0.28, 0]} />
            <meshStandardMaterial {...matProps} color="#fef08a" emissive="#f59e0b" />
          </mesh>
        </group>
      );
    case "linked_nodes":
      return (
        <group>
          {[
            [0, 0.22, 0],
            [0.2, -0.14, 0.12],
            [-0.2, -0.14, -0.12],
          ].map((p, idx) => (
            <mesh key={idx} position={[p[0] * r, p[1] * r, p[2] * r]}>
              <sphereGeometry args={[r * 0.11, 10, 10]} />
              <meshStandardMaterial {...matProps} />
            </mesh>
          ))}
        </group>
      );
    case "pulse_waves":
      return (
        <group>
          {[0.18, 0.3, 0.42].map((s, idx) => (
            <mesh key={idx} rotation={[Math.PI / 2, 0, idx * 0.4]}>
              <torusGeometry args={[r * s, r * 0.025, 6, 24]} />
              <meshStandardMaterial {...matProps} />
            </mesh>
          ))}
        </group>
      );
    case "layered_rings":
      return (
        <group>
          {[0, 0.9, 1.8].map((rot, idx) => (
            <mesh key={idx} rotation={[rot, rot * 0.5, 0]}>
              <torusGeometry args={[r * 0.32, r * 0.025, 8, 28]} />
              <meshStandardMaterial {...matProps} />
            </mesh>
          ))}
        </group>
      );
    case "stacked_sheets":
      return (
        <group>
          {[-0.14, 0, 0.14].map((y, idx) => (
            <mesh key={idx} position={[0, y * r, 0]}>
              <boxGeometry args={[r * 0.46, r * 0.05, r * 0.34]} />
              <meshStandardMaterial {...matProps} />
            </mesh>
          ))}
        </group>
      );
    case "radar_sweep":
      return (
        <group>
          <mesh rotation={[Math.PI / 2, 0, 0]}>
            <ringGeometry args={[r * 0.18, r * 0.38, 24]} />
            <meshStandardMaterial {...matProps} side={THREE.DoubleSide} />
          </mesh>
          <mesh position={[r * 0.18, 0, 0]}>
            <boxGeometry args={[r * 0.36, r * 0.03, r * 0.03]} />
            <meshStandardMaterial {...matProps} />
          </mesh>
        </group>
      );
    case "column_lattice":
      return (
        <group>
          {[-0.18, 0, 0.18].map((x, idx) => (
            <mesh key={idx} position={[x * r, 0, 0]}>
              <cylinderGeometry args={[r * 0.05, r * 0.05, r * 0.52, 8]} />
              <meshStandardMaterial {...matProps} />
            </mesh>
          ))}
        </group>
      );
    case "hexagon_grid":
      return (
        <mesh>
          <cylinderGeometry args={[r * 0.34, r * 0.34, r * 0.18, 6]} />
          <meshStandardMaterial {...matProps} wireframe />
        </mesh>
      );
    case "folding_planes":
      return (
        <group>
          <mesh rotation={[0.4, 0.3, 0]}>
            <planeGeometry args={[r * 0.46, r * 0.34]} />
            <meshStandardMaterial {...matProps} side={THREE.DoubleSide} />
          </mesh>
          <mesh rotation={[-0.5, -0.4, 0]}>
            <planeGeometry args={[r * 0.46, r * 0.34]} />
            <meshStandardMaterial {...matProps} side={THREE.DoubleSide} opacity={0.65} />
          </mesh>
        </group>
      );
  }
}

export function AgentSphere({
  spec,
  snapshot,
  selected,
  quality,
  reducedMotion,
  micLevel,
  speakLevel,
  onSelect,
}: AgentSphereProps) {
  const outerRef = useRef<THREE.Group>(null);
  const coreRef = useRef<THREE.Group>(null);
  const orbit1Ref = useRef<THREE.Group>(null);
  const orbit2Ref = useRef<THREE.Group>(null);
  const barsRef = useRef<THREE.InstancedMesh>(null);
  const dummy = useMemo(() => new THREE.Object3D(), []);

  const barCount = quality === "low" ? 24 : quality === "medium" ? 40 : 56;
  const detail = spec.isCenter
    ? quality === "low"
      ? 1
      : 2
    : quality === "low"
      ? 0
      : 1;

  // Geodesic wireframe & glowing vertex nodes (original holographic neural-sphere look)
  const { edgesGeo, nodePositions, orbitDots } = useMemo(() => {
    const ico = new THREE.IcosahedronGeometry(spec.radius, detail);
    const edges = new THREE.EdgesGeometry(ico);
    const pos = ico.attributes.position;
    const unique = new Map<string, [number, number, number]>();
    for (let i = 0; i < pos.count; i++) {
      const x = pos.getX(i);
      const y = pos.getY(i);
      const z = pos.getZ(i);
      unique.set(`${x.toFixed(2)}_${y.toFixed(2)}_${z.toFixed(2)}`, [x, y, z]);
    }
    const verts = new Float32Array(unique.size * 3);
    let ptr = 0;
    unique.forEach(([x, y, z]) => {
      verts[ptr++] = x;
      verts[ptr++] = y;
      verts[ptr++] = z;
    });
    ico.dispose();

    const dotCount = spec.isCenter ? 18 : 8;
    const dots = Array.from({ length: dotCount }, (_, i) => {
      const a = (i / dotCount) * Math.PI * 2;
      const rad = spec.radius * 1.38;
      return [Math.cos(a) * rad, Math.sin(a) * rad, 0] as [number, number, number];
    });
    return { edgesGeo: edges, nodePositions: verts, orbitDots: dots };
  }, [spec.radius, spec.isCenter, detail]);

  const pointsGeo = useMemo(() => {
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.BufferAttribute(nodePositions, 3));
    return g;
  }, [nodePositions]);

  useEffect(() => {
    return () => {
      edgesGeo.dispose();
      pointsGeo.dispose();
    };
  }, [edgesGeo, pointsGeo]);

  // Center HUD concentric tick marks matching radial equalizer aesthetic
  const hudTicks = useMemo(() => {
    if (!spec.isCenter) return [];
    const total = quality === "low" ? 36 : 72;
    const ticks: [[number, number, number], [number, number, number]][] = [];
    for (let i = 0; i < total; i++) {
      const a = (i / total) * Math.PI * 2;
      const rIn = spec.radius * 1.72;
      const rOut = spec.radius * (i % 6 === 0 ? 1.98 : 1.84);
      ticks.push([
        [Math.cos(a) * rIn, Math.sin(a) * rIn, -0.05],
        [Math.cos(a) * rOut, Math.sin(a) * rOut, -0.05],
      ]);
    }
    return ticks;
  }, [spec.isCenter, spec.radius, quality]);

  useFrame((state, delta) => {
    if (snapshot.state === "disconnected") return;
    const t = state.clock.elapsedTime;
    const motion = reducedMotion ? 0.15 : 1;

    let outerSpeed = 0.09;
    let coreSpeed = 0.25;
    let orbitSpeed = 0.18;
    if (snapshot.state === "thinking") {
      coreSpeed = 1.6;
      outerSpeed = 0.35;
    } else if (snapshot.state === "working") {
      coreSpeed = 1.2;
      orbitSpeed = 1.25;
      outerSpeed = 0.28;
    } else if (snapshot.state === "speaking" || snapshot.state === "listening") {
      coreSpeed = 0.8;
      orbitSpeed = 0.55;
    }

    if (outerRef.current) {
      outerRef.current.rotation.y += delta * outerSpeed * motion;
      outerRef.current.rotation.x += delta * outerSpeed * 0.3 * motion;
    }
    if (coreRef.current) {
      coreRef.current.rotation.y -= delta * coreSpeed * motion;
      const amp =
        snapshot.state === "speaking"
          ? 1 + speakLevel * 0.38
          : snapshot.state === "listening"
            ? 1 + micLevel * 0.34
            : snapshot.state === "approval"
              ? 1 + Math.sin(t * 4.5) * 0.12
              : snapshot.state === "done"
                ? 1 + Math.abs(Math.sin(t * 5)) * 0.15
                : 1 + Math.sin(t * 1.4) * 0.03;
      coreRef.current.scale.setScalar(amp);
    }
    if (orbit1Ref.current) orbit1Ref.current.rotation.z += delta * orbitSpeed * motion;
    if (orbit2Ref.current) orbit2Ref.current.rotation.z -= delta * orbitSpeed * 0.78 * motion;

    // Instanced radial voice-wave ring around the sphere
    if (barsRef.current) {
      const baseR = spec.radius * (spec.isCenter ? 1.56 : 1.48);
      for (let i = 0; i < barCount; i++) {
        const angle = (i / barCount) * Math.PI * 2 + (reducedMotion ? 0 : t * 0.12);
        let h = 0.06;
        if (snapshot.state === "listening") {
          h = 0.08 + micLevel * (0.28 + Math.abs(Math.sin(t * 9 + i * 0.5)) * 0.35);
        } else if (snapshot.state === "speaking") {
          h = 0.08 + speakLevel * (0.26 + Math.abs(Math.sin(t * 11 + i * 0.6)) * 0.42);
        } else if (snapshot.state === "working") {
          h = 0.08 + Math.abs(Math.sin(t * 4 + i * 0.35)) * 0.18;
        }
        dummy.position.set(Math.cos(angle) * baseR, Math.sin(angle) * baseR, 0);
        dummy.rotation.set(0, 0, angle - Math.PI / 2);
        dummy.scale.set(1, h * (spec.isCenter ? 1.5 : 0.9), 1);
        dummy.updateMatrix();
        barsRef.current.setMatrixAt(i, dummy.matrix);
      }
      barsRef.current.instanceMatrix.needsUpdate = true;
    }
  });

  const ringColor =
    snapshot.state === "failed"
      ? "#ef4444"
      : snapshot.state === "approval"
        ? "#f59e0b"
        : snapshot.state === "done"
          ? "#22c55e"
          : snapshot.state === "disconnected"
            ? "#475569"
            : spec.orbitAccent;

  const wireOpacity =
    snapshot.state === "disconnected" ? 0.18 : selected ? 0.92 : spec.isCenter ? 0.72 : 0.58;
  const labelColor = stateLabelColor(snapshot.state);

  return (
    <group position={spec.position}>
      {/* Invisible click target sized cleanly for effortless sphere selection */}
      <mesh
        onClick={(ev) => {
          ev.stopPropagation();
          onSelect(spec.id);
        }}
        onPointerOver={() => {
          document.body.style.cursor = "pointer";
        }}
        onPointerOut={() => {
          document.body.style.cursor = "default";
        }}
      >
        <sphereGeometry args={[spec.radius * 1.35, 12, 12]} />
        <meshBasicMaterial transparent opacity={0} depthWrite={false} />
      </mesh>

      {/* Outer geodesic neural mesh + vertex points */}
      <group ref={outerRef}>
        <lineSegments geometry={edgesGeo}>
          <lineBasicMaterial
            color={snapshot.state === "disconnected" ? "#475569" : spec.accent}
            transparent
            opacity={wireOpacity}
          />
        </lineSegments>
        <points geometry={pointsGeo}>
          <pointsMaterial
            color={snapshot.state === "disconnected" ? "#64748b" : spec.accent}
            size={spec.isCenter ? 0.085 : 0.065}
            transparent
            opacity={snapshot.state === "disconnected" ? 0.35 : 0.95}
            sizeAttenuation
          />
        </points>
      </group>

      {/* Unique inner holographic core + radiant glow */}
      <group ref={coreRef}>
        <CoreGeometry shape={spec.coreShape} color={spec.accent} r={spec.radius} />
        <mesh>
          <sphereGeometry args={[spec.radius * 0.24, 16, 16]} />
          <meshBasicMaterial
            color={snapshot.state === "disconnected" ? "#334155" : "#e0f2fe"}
            transparent
            opacity={snapshot.state === "disconnected" ? 0.35 : 0.85}
          />
        </mesh>
      </group>

      {/* Two tilted luminous amber/accent orbit rings with sweeping particle beads */}
      <group rotation={[Math.PI / 2.8, 0.32, 0.2]}>
        <group ref={orbit1Ref}>
          <mesh>
            <torusGeometry args={[spec.radius * 1.38, spec.isCenter ? 0.022 : 0.014, 8, 64]} />
            <meshBasicMaterial color={ringColor} transparent opacity={0.78} />
          </mesh>
          {orbitDots.map((pos, i) => (
            <mesh key={i} position={pos}>
              <sphereGeometry args={[spec.isCenter ? 0.028 : 0.018, 6, 6]} />
              <meshBasicMaterial color="#fef3c7" transparent opacity={0.9} />
            </mesh>
          ))}
        </group>
      </group>

      <group rotation={[-Math.PI / 2.6, -0.36, -0.25]}>
        <group ref={orbit2Ref}>
          <mesh>
            <torusGeometry args={[spec.radius * 1.34, spec.isCenter ? 0.018 : 0.012, 8, 64]} />
            <meshBasicMaterial color={ringColor} transparent opacity={0.58} />
          </mesh>
        </group>
      </group>

      {/* Instanced radial voice-waveform ring */}
      <instancedMesh ref={barsRef} args={[undefined, undefined, barCount]}>
        <boxGeometry args={[spec.isCenter ? 0.025 : 0.018, 0.35, 0.01]} />
        <meshBasicMaterial
          color={snapshot.state === "failed" ? "#ef4444" : spec.accent}
          transparent
          opacity={snapshot.state === "disconnected" ? 0.2 : 0.8}
        />
      </instancedMesh>

      {/* Center NOVA fine concentric HUD ticks */}
      {spec.isCenter &&
        hudTicks.map((pts, idx) => (
          <Line
            key={idx}
            points={pts}
            color="#22d3ee"
            lineWidth={idx % 6 === 0 ? 1.5 : 0.8}
            transparent
            opacity={0.42}
          />
        ))}

      {/* Selection / approval / failure outer halo */}
      {(selected || snapshot.state === "approval" || snapshot.state === "failed") && (
        <mesh rotation={[0, 0, 0]}>
          <ringGeometry args={[spec.radius * 1.58, spec.radius * 1.66, 48]} />
          <meshBasicMaterial
            color={
              snapshot.state === "failed"
                ? "#ef4444"
                : snapshot.state === "approval"
                  ? "#f59e0b"
                  : spec.accent
            }
            side={THREE.DoubleSide}
            transparent
            opacity={0.85}
          />
        </mesh>
      )}

      {/* Always-facing sharp HTML label (never overlaps, shows live backend status) */}
      <Html
        position={[0, -(spec.radius + (spec.isCenter ? 0.72 : 0.56)), 0]}
        center
        distanceFactor={spec.isCenter ? 10.5 : 11.5}
        zIndexRange={[10, 0]}
      >
        <button
          type="button"
          onClick={() => onSelect(spec.id)}
          className="select-none whitespace-nowrap rounded-lg border px-2.5 py-1 text-center backdrop-blur-md transition-all hover:scale-105"
          style={{
            backgroundColor: "rgba(3, 10, 24, 0.82)",
            borderColor: selected ? spec.accent : `${spec.accent}55`,
            boxShadow: selected ? `0 0 16px ${spec.accent}66` : "0 2px 10px rgba(0,0,0,0.4)",
          }}
        >
          <div className="flex items-center justify-center gap-1.5">
            <span
              className="h-2 w-2 rounded-full"
              style={{
                backgroundColor: spec.accent,
                boxShadow: `0 0 8px ${spec.accent}`,
              }}
            />
            <span className="text-[12px] font-semibold tracking-wide text-slate-100">
              {spec.label}
            </span>
            {snapshot.pendingApprovals.length > 0 && (
              <span className="rounded bg-amber-500/25 px-1 text-[10px] font-bold text-amber-300">
                !{snapshot.pendingApprovals.length}
              </span>
            )}
          </div>
          <div
            className="text-[10px] font-mono leading-tight mt-0.5"
            style={{ color: labelColor }}
          >
            {snapshot.statusText}
          </div>
        </button>
      </Html>
    </group>
  );
}
