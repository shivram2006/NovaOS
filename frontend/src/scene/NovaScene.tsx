import { Line, OrbitControls } from "@react-three/drei";
import { Canvas, useFrame, useThree } from "@react-three/fiber";
import { Component, type ReactNode, useEffect, useMemo, useRef, useState } from "react";
import * as THREE from "three";
import { AGENT_SPECS, type AgentLiveSnapshot } from "./agents";
import { AgentFallback2D } from "./AgentFallback2D";
import { AgentSphere, type QualityLevel } from "./AgentSphere";

interface NovaSceneProps {
  snapshots: Record<string, AgentLiveSnapshot>;
  selectedId: string | null;
  quality: QualityLevel;
  onQualityAutoDrop: (next: QualityLevel) => void;
  onFpsSample: (fps: number) => void;
  onSelect: (id: string) => void;
  micLevel: number;
  speakLevel: number;
  connected: boolean;
}

class WebGLErrorBoundary extends Component<
  { fallback: ReactNode; children: ReactNode },
  { hasError: boolean }
> {
  state = { hasError: false };
  static getDerivedStateFromError(): { hasError: boolean } {
    return { hasError: true };
  }
  componentDidCatch() {
    // Error handled gracefully by 2D fallback UI
  }
  render() {
    return this.state.hasError ? this.props.fallback : this.props.children;
  }
}

function Starfield({ count }: { count: number }) {
  const geo = useMemo(() => {
    const arr = new Float32Array(count * 3);
    for (let i = 0; i < count; i++) {
      const r = 14 + Math.random() * 18;
      const theta = Math.random() * Math.PI * 2;
      const phi = Math.acos(2 * Math.random() - 1);
      arr[i * 3] = r * Math.sin(phi) * Math.cos(theta);
      arr[i * 3 + 1] = r * Math.sin(phi) * Math.sin(theta);
      arr[i * 3 + 2] = r * Math.cos(phi);
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.BufferAttribute(arr, 3));
    return g;
  }, [count]);

  useEffect(() => () => geo.dispose(), [geo]);

  return (
    <points geometry={geo}>
      <pointsMaterial color="#7dd3fc" size={0.05} transparent opacity={0.45} sizeAttenuation />
    </points>
  );
}

function SceneRig({
  selectedId,
  reducedMotion,
  quality,
  onQualityAutoDrop,
  onFpsSample,
}: {
  selectedId: string | null;
  reducedMotion: boolean;
  quality: QualityLevel;
  onQualityAutoDrop: (next: QualityLevel) => void;
  onFpsSample: (fps: number) => void;
}) {
  const { camera } = useThree();
  const targetLook = useMemo(() => new THREE.Vector3(0, 0, 0), []);
  const targetPos = useMemo(() => new THREE.Vector3(0, 1.4, 12.6), []);
  const fpsFrames = useRef(0);
  const fpsClock = useRef(0);
  const lowFpsStreak = useRef(0);

  useFrame((state, delta) => {
    // Measure real FPS once per second
    fpsFrames.current += 1;
    fpsClock.current += delta;
    if (fpsClock.current >= 1.0) {
      const fps = Math.round(fpsFrames.current / fpsClock.current);
      onFpsSample(fps);
      if (fps < 22) {
        lowFpsStreak.current += 1;
        if (lowFpsStreak.current >= 3) {
          if (quality === "high") onQualityAutoDrop("medium");
          else if (quality === "medium") onQualityAutoDrop("low");
          lowFpsStreak.current = 0;
        }
      } else {
        lowFpsStreak.current = 0;
      }
      fpsFrames.current = 0;
      fpsClock.current = 0;
    }

    const spec = selectedId ? AGENT_SPECS.find((a) => a.id === selectedId) : null;
    if (spec) {
      targetLook.set(spec.position[0], spec.position[1], spec.position[2]);
      const dist = spec.isCenter ? 6.2 : 4.2;
      targetPos.set(
        spec.position[0] * 0.72,
        spec.position[1] + 0.5,
        spec.position[2] + dist,
      );
      camera.position.lerp(targetPos, reducedMotion ? 1 : 0.08);
      camera.lookAt(targetLook);
    } else if (!reducedMotion) {
      // Gentle mouse parallax on overview without fighting OrbitControls
      const px = state.pointer.x * 0.25;
      const py = state.pointer.y * 0.16;
      camera.position.x = THREE.MathUtils.lerp(camera.position.x, camera.position.x + px * 0.04, 0.2);
      camera.position.y = THREE.MathUtils.lerp(camera.position.y, camera.position.y + py * 0.04, 0.2);
    }
  });

  return (
    <OrbitControls
      enablePan={false}
      enableDamping
      dampingFactor={0.07}
      minDistance={4.8}
      maxDistance={18}
      autoRotate={!selectedId && !reducedMotion}
      autoRotateSpeed={0.22}
    />
  );
}

function EnergyBeams({ snapshots }: { snapshots: Record<string, AgentLiveSnapshot> }) {
  return (
    <group>
      {AGENT_SPECS.slice(1).map((spec) => {
        const snap = snapshots[spec.id];
        const active = snap?.beamFromNova;
        return (
          <Line
            key={spec.id}
            points={[[0, 0, 0], spec.position]}
            color={active ? spec.accent : "#1e3a5f"}
            lineWidth={active ? 2.2 : 0.6}
            transparent
            opacity={active ? 0.85 : 0.18}
          />
        );
      })}
    </group>
  );
}

export function NovaScene({
  snapshots,
  selectedId,
  quality,
  onQualityAutoDrop,
  onFpsSample,
  onSelect,
  micLevel,
  speakLevel,
  connected,
}: NovaSceneProps) {
  const [hidden, setHidden] = useState(false);
  const [contextLost, setContextLost] = useState(false);
  const reducedMotion = useMemo(
    () =>
      typeof window !== "undefined" &&
      window.matchMedia?.("(prefers-reduced-motion: reduce)").matches,
    [],
  );

  useEffect(() => {
    const onVis = () => setHidden(document.hidden);
    document.addEventListener("visibilitychange", onVis);
    return () => document.removeEventListener("visibilitychange", onVis);
  }, []);

  const fallback = (
    <AgentFallback2D
      snapshots={snapshots}
      selectedId={selectedId}
      onSelect={onSelect}
      reason={contextLost ? "WebGL context lost" : "WebGL unavailable on this browser"}
    />
  );

  if (contextLost) return fallback;

  const dpr: number | [number, number] =
    quality === "low" ? 1 : quality === "medium" ? [1, 1.25] : [1, 1.5];

  return (
    <WebGLErrorBoundary fallback={fallback}>
      <Canvas
        camera={{ position: [0, 1.2, 12.6], fov: 46, near: 0.1, far: 80 }}
        dpr={dpr}
        frameloop={hidden || !connected ? "demand" : "always"}
        gl={{
          antialias: quality !== "low",
          powerPreference: "low-power",
          alpha: false,
        }}
        onCreated={({ gl }) => {
          gl.domElement.addEventListener("webglcontextlost", (ev) => {
            ev.preventDefault();
            setContextLost(true);
          });
        }}
        onPointerMissed={() => onSelect("")}
        style={{
          background:
            "radial-gradient(circle at 50% 48%, #091d3b 0%, #040d1d 55%, #02060f 100%)",
        }}
      >
        <ambientLight intensity={0.65} color="#a5f3fc" />
        <pointLight position={[0, 0, 0]} intensity={3.2} distance={14} color="#22d3ee" />
        <pointLight position={[6, 5, 6]} intensity={1.1} color="#f59e0b" />

        <Starfield count={quality === "low" ? 180 : quality === "medium" ? 360 : 600} />
        <EnergyBeams snapshots={snapshots} />

        {AGENT_SPECS.map((spec) => (
          <AgentSphere
            key={spec.id}
            spec={spec}
            snapshot={snapshots[spec.id]}
            selected={selectedId === spec.id}
            quality={quality}
            reducedMotion={reducedMotion}
            micLevel={micLevel}
            speakLevel={speakLevel}
            onSelect={onSelect}
          />
        ))}

        <SceneRig
          selectedId={selectedId}
          reducedMotion={reducedMotion}
          quality={quality}
          onQualityAutoDrop={onQualityAutoDrop}
          onFpsSample={onFpsSample}
        />
      </Canvas>
    </WebGLErrorBoundary>
  );
}
