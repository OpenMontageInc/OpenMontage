import React from "react";
import { AbsoluteFill, spring } from "remotion";
import type { StoryShot, VfxEvent } from "../lib/schema.ts";
import {
  computeLightningBoost,
  computeTransitionOverlay,
} from "./vfxMath.ts";

export interface RemotionVfxLayerProps {
  activeShot: StoryShot;
  shotLocalFrame: number;
  globalFrame: number;
  fps: number;
  vfxEvents: VfxEvent[];
}

export const RemotionVfxLayer: React.FC<RemotionVfxLayerProps> = ({
  activeShot,
  shotLocalFrame,
  globalFrame,
  fps,
  vfxEvents,
}) => {
  const globalSec = globalFrame / Math.max(1, fps);
  const rainIntensity = activeShot.weather?.rainIntensity ?? 0;

  const flashBoost = computeLightningBoost(vfxEvents, globalSec);
  const transition = computeTransitionOverlay(
    activeShot.transitionIn?.type ?? "cut",
    shotLocalFrame,
    activeShot.transitionIn?.durationFrames ?? 8
  );

  const activeSpeedLines = vfxEvents.find(
    (ev) =>
      ev.type === "speed_lines" &&
      globalSec >= ev.start_sec &&
      globalSec <= ev.end_sec
  );
  const activeVignette = vfxEvents.find(
    (ev) =>
      ev.type === "vignette_pulse" &&
      globalSec >= ev.start_sec &&
      globalSec <= ev.end_sec
  );
  const activeCallouts = vfxEvents.filter(
    (ev) =>
      (ev.type === "stat_callout" || ev.type === "countdown_badge") &&
      globalSec >= ev.start_sec &&
      globalSec <= ev.end_sec &&
      Boolean(ev.text)
  );

  const rainDropCount = Math.round(rainIntensity * 38);

  return (
    <AbsoluteFill style={{ pointerEvents: "none", overflow: "hidden" }}>
      {/* Deterministic slanted rain streaks */}
      {rainDropCount > 0 && (
        <svg
          width="1080"
          height="1920"
          viewBox="0 0 1080 1920"
          style={{ position: "absolute", inset: 0, opacity: 0.45 * rainIntensity + 0.15 }}
        >
          {Array.from({ length: rainDropCount }, (_, i) => {
            const xBase = ((i * 137 + 41) % 1080);
            const yBase = ((i * 251 + globalFrame * (46 + (i % 5) * 9)) % 2060) - 140;
            const len = 65 + (i % 4) * 28;
            return (
              <line
                key={i}
                x1={xBase}
                y1={yBase}
                x2={xBase - 18}
                y2={yBase + len}
                stroke="#cbd5e1"
                strokeWidth={1.6 + (i % 2) * 0.8}
                strokeLinecap="round"
              />
            );
          })}
        </svg>
      )}

      {/* Comic radial edge speed lines */}
      {activeSpeedLines && (
        <svg
          width="1080"
          height="1920"
          viewBox="0 0 1080 1920"
          style={{
            position: "absolute",
            inset: 0,
            opacity: 0.35 + (activeSpeedLines.intensity ?? 0.7) * 0.35,
          }}
        >
          {Array.from({ length: 24 }, (_, i) => {
            const angle = (i / 24) * Math.PI * 2 + (globalFrame % 4) * 0.08;
            const rInner = 460 + ((i * 29 + globalFrame * 17) % 120);
            const rOuter = 1150;
            const cx = 540;
            const cy = 860;
            return (
              <line
                key={i}
                x1={cx + Math.cos(angle) * rInner}
                y1={cy + Math.sin(angle) * rInner}
                x2={cx + Math.cos(angle) * rOuter}
                y2={cy + Math.sin(angle) * rOuter}
                stroke="#f8fafc"
                strokeWidth={i % 3 === 0 ? 5 : 2.5}
              />
            );
          })}
        </svg>
      )}

      {/* Suspense vignette pulse */}
      {activeVignette && (
        <AbsoluteFill
          style={{
            background:
              "radial-gradient(circle at 46% 45%, rgba(2,6,23,0) 42%, rgba(2,6,23,0.68) 100%)",
            opacity:
              (0.55 + 0.3 * Math.sin(globalFrame * 0.35)) *
              (activeVignette.intensity ?? 0.8),
          }}
        />
      )}

      {/* Shorts safe-zone Vietnamese kinetic callout badges */}
      {activeCallouts.map((ev, idx) => {
        const localF = Math.max(0, Math.round((globalSec - ev.start_sec) * fps));
        const pop = spring({
          frame: localF,
          fps,
          config: { damping: 14, stiffness: 180, mass: 0.65 },
        });
        const isCountdown = ev.type === "countdown_badge";
        const accent = ev.accentColor ?? (isCountdown ? "#ef4444" : "#facc15");
        const topPx = ev.position === "upper_mid" ? 260 : 165;

        return (
          <div
            key={`${ev.type}-${idx}`}
            style={{
              position: "absolute",
              top: topPx + idx * 96,
              left: 56,
              maxWidth: 780,
              transform: `scale(${0.86 + pop * 0.14})`,
              opacity: Math.min(1, pop * 1.4),
              backgroundColor: isCountdown
                ? "rgba(127, 29, 29, 0.88)"
                : "rgba(15, 23, 42, 0.84)",
              border: `3px solid ${accent}`,
              borderRadius: 16,
              padding: "12px 24px",
              boxShadow: "0 10px 26px rgba(0,0,0,0.45)",
              fontFamily: "'Be Vietnam Pro', 'Inter', sans-serif",
            }}
          >
            <div
              style={{
                color: accent,
                fontSize: 40,
                fontWeight: 900,
                letterSpacing: 1,
                lineHeight: 1.15,
                textShadow: "0 2px 6px rgba(0,0,0,0.7)",
              }}
            >
              {ev.text}
            </div>
            {ev.subtext && (
              <div
                style={{
                  color: "#f8fafc",
                  fontSize: 24,
                  fontWeight: 700,
                  marginTop: 4,
                }}
              >
                {ev.subtext}
              </div>
            )}
          </div>
        );
      })}

      {/* Lightning / impact white flash */}
      {flashBoost > 0.01 && (
        <AbsoluteFill
          style={{
            backgroundColor: "#f8fafc",
            opacity: Math.min(0.82, flashBoost * 0.78),
          }}
        />
      )}

      {/* Atmospheric shot transition overlay */}
      {transition.opacity > 0.005 && (
        <AbsoluteFill
          style={{
            backgroundColor: transition.color,
            opacity: transition.opacity,
          }}
        />
      )}
    </AbsoluteFill>
  );
};
