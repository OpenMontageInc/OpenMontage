import React, { Fragment } from "react";
import {
  AbsoluteFill,
  Sequence,
  interpolate,
  spring,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import type { CaptionsConfig, WordCaption } from "../lib/schema";

export interface CaptionOverlayProps {
  captions?: Partial<CaptionsConfig>;
  fallbackText?: string;
}

interface CaptionPage {
  words: WordCaption[];
  startSec: number;
  endSec: number;
}

function buildPages(words: WordCaption[], wordsPerPage: number): CaptionPage[] {
  const pages: CaptionPage[] = [];
  let current: WordCaption[] = [];

  const flush = () => {
    if (current.length === 0) return;
    pages.push({
      words: current,
      startSec: current[0].start_sec,
      endSec: current[current.length - 1].end_sec,
    });
    current = [];
  };

  for (const w of words) {
    current.push(w);
    if (current.length >= wordsPerPage || w.pageBreakAfter) {
      flush();
    }
  }
  flush();
  return pages;
}

const PageView: React.FC<{
  page: CaptionPage;
  bottomOffset: number;
  highlightColor: string;
}> = ({ page, bottomOffset, highlightColor }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const currentSec = page.startSec + frame / fps;
  const entrance = spring({
    frame,
    fps,
    config: { damping: 16, stiffness: 150, mass: 0.7 },
  });

  return (
    <AbsoluteFill
      style={{
        pointerEvents: "none",
        justifyContent: "flex-end",
        alignItems: "center",
        paddingBottom: bottomOffset,
        paddingLeft: 72,
        paddingRight: 72,
      }}
    >
      <div
        style={{
          backgroundColor: "rgba(15, 18, 28, 0.84)",
          borderRadius: 20,
          padding: "16px 30px",
          maxWidth: "82%",
          border: "2px solid rgba(255, 255, 255, 0.16)",
          transform: `translateY(${interpolate(entrance, [0, 1], [18, 0])}px)`,
          opacity: entrance,
          boxShadow: "0 12px 32px rgba(0, 0, 0, 0.45)",
          textAlign: "center",
        }}
      >
        <span
          style={{
            fontFamily:
              '"Be Vietnam Pro", "Noto Sans", "Segoe UI", system-ui, sans-serif',
            fontSize: 44,
            fontWeight: 800,
            lineHeight: 1.32,
            letterSpacing: "0.01em",
            whiteSpace: "pre-wrap",
          }}
        >
          {page.words.map((w, idx) => {
            const isActive = w.start_sec <= currentSec && w.end_sec > currentSec;
            const isPast = w.end_sec <= currentSec;
            const popFrame = Math.max(
              0,
              Math.round((currentSec - w.start_sec) * fps)
            );
            const pop = isActive
              ? spring({
                  frame: popFrame,
                  fps,
                  config: { damping: 12, stiffness: 220 },
                })
              : 0;
            const scale = isActive ? 1 + pop * 0.08 : 1;

            return (
              <Fragment key={`${w.start_sec}-${idx}`}>
                {idx > 0 ? " " : ""}
                <span
                  style={{
                    display: "inline-block",
                    color: isActive
                      ? highlightColor
                      : isPast
                      ? "#FFFFFF"
                      : "rgba(255, 255, 255, 0.68)",
                    transform: `scale(${scale})`,
                    textShadow: "0 2px 10px rgba(0, 0, 0, 0.55)",
                  }}
                >
                  {w.word}
                </span>
              </Fragment>
            );
          })}
        </span>
      </div>
    </AbsoluteFill>
  );
};

export const CaptionOverlay: React.FC<CaptionOverlayProps> = ({
  captions,
  fallbackText,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const enabled = captions?.enabled ?? true;
  if (!enabled) {
    return null;
  }

  const bottomOffset = captions?.bottomOffset ?? 340;
  const wordsPerPage = captions?.wordsPerPage ?? 5;
  const highlightColor = captions?.highlightColor ?? "#FACC15";
  const words = captions?.words ?? [];

  if (words.length === 0) {
    if (!fallbackText) {
      return null;
    }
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
          paddingLeft: 72,
          paddingRight: 72,
        }}
      >
        <div
          style={{
            backgroundColor: "rgba(15, 18, 28, 0.84)",
            borderRadius: 20,
            padding: "18px 32px",
            maxWidth: "82%",
            border: "2px solid rgba(255, 255, 255, 0.16)",
            transform: `translateY(${(1 - entrance) * 24}px) scale(${
              0.94 + entrance * 0.06
            })`,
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
              lineHeight: 1.32,
              textAlign: "center",
              display: "block",
              letterSpacing: "0.01em",
            }}
          >
            {fallbackText}
          </span>
        </div>
      </AbsoluteFill>
    );
  }

  const pages = buildPages(words, wordsPerPage);

  return (
    <>
      {pages.map((page, idx) => {
        const startFrame = Math.max(0, Math.round(page.startSec * fps));
        const endFrame = Math.max(startFrame + 1, Math.round(page.endSec * fps));
        const durationInFrames = endFrame - startFrame;
        return (
          <Sequence
            key={`cap-page-${idx}-${startFrame}`}
            from={startFrame}
            durationInFrames={durationInFrames}
          >
            <PageView
              page={page}
              bottomOffset={bottomOffset}
              highlightColor={highlightColor}
            />
          </Sequence>
        );
      })}
    </>
  );
};
