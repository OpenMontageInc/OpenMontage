import React from "react";
import { AbsoluteFill, spring, useCurrentFrame, useVideoConfig } from "remotion";

export interface CaptionOverlayProps {
  text: string;
  bottomOffset?: number;
}

export const CaptionOverlay: React.FC<CaptionOverlayProps> = ({
  text,
  bottomOffset = 340,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const entrance = spring({
    frame,
    fps,
    config: { damping: 14, stiffness: 160, mass: 0.6 },
  });

  return (
    <AbsoluteFill
      style={{
        pointerEvents: "none",
        justifyContent: "flex-end",
        alignItems: "center",
        paddingBottom: bottomOffset,
        paddingLeft: 64,
        paddingRight: 64,
      }}
    >
      <div
        style={{
          backgroundColor: "rgba(15, 18, 28, 0.82)",
          borderRadius: 20,
          padding: "18px 32px",
          border: "2px solid rgba(255, 255, 255, 0.16)",
          transform: `translateY(${(1 - entrance) * 24}px) scale(${0.94 + entrance * 0.06})`,
          opacity: entrance,
          boxShadow: "0 12px 32px rgba(0, 0, 0, 0.45)",
        }}
      >
        <span
          style={{
            color: "#FFFFFF",
            fontFamily:
              '"Be Vietnam Pro", "Noto Sans", "Segoe UI", system-ui, sans-serif',
            fontSize: 44,
            fontWeight: 700,
            lineHeight: 1.3,
            textAlign: "center",
            display: "block",
            letterSpacing: "0.01em",
          }}
        >
          {text}
        </span>
      </div>
    </AbsoluteFill>
  );
};
