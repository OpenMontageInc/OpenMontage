import { cancelRender, continueRender, delayRender } from "remotion";

import playfairItalicUrl from "../fonts/PlayfairDisplay-Italic-latin.woff2";
import playfairItalicExtUrl from "../fonts/PlayfairDisplay-Italic-latin-ext.woff2";
import playfairUrl from "../fonts/PlayfairDisplay-latin.woff2";
import playfairExtUrl from "../fonts/PlayfairDisplay-latin-ext.woff2";
import spaceGroteskUrl from "../fonts/SpaceGrotesk-latin.woff2";
import spaceGroteskExtUrl from "../fonts/SpaceGrotesk-latin-ext.woff2";

/**
 * Fonts bundled with the compositions instead of fetched from Google Fonts at
 * render time, so a render needs no network and a flaky connection cannot fail
 * it. The files are the exact latin and latin-ext woff2 files
 * @remotion/google-fonts requests (Space Grotesk v22, Playfair Display v40;
 * SIL OFL 1.1, licences in ../fonts), registered the same way: one FontFace
 * per requested weight and subset, same family name, same unicode range, so
 * glyphs render identically.
 *
 * Registration is DEFERRED to a microtask. Remotion's delay-render module runs
 * `window.remotion_delayRenderHandles = []` when it is evaluated, and this
 * bundle holds two copies of it. A handle created during bundle evaluation,
 * before the second copy ran, was wiped from the list while its timeout
 * survived: continueRender could not find it and the render failed "not
 * cleared after 28000ms" (2 of 3 collage renders, measured 2026-09-16). A
 * microtask runs after the whole synchronous bundle evaluation — so after every
 * Remotion init — and before any frame can be captured.
 */

const LATIN =
  "U+0000-00FF, U+0131, U+0152-0153, U+02BB-02BC, U+02C6, U+02DA, U+02DC, U+0304, U+0308, U+0329, U+2000-206F, U+20AC, U+2122, U+2191, U+2193, U+2212, U+2215, U+FEFF, U+FFFD";

// Google Fonts' "latin-ext" subset of the same families: "latin" alone lacks
// Turkish (Ğ, ğ, İ, Ş, ş, ₺) and Central/Eastern European diacritics, so those
// glyphs fell back to a mismatched system font.
const LATIN_EXT =
  "U+0100-02BA, U+02BD-02C5, U+02C7-02CC, U+02CE-02D7, U+02DD-02FF, U+0304, U+0308, U+0329, U+1D00-1DBF, U+1E00-1E9F, U+1EF2-1EFF, U+2020, U+20A0-20AB, U+20AD-20C4, U+2113, U+2C60-2C7F, U+A720-A7FF";

const loaded = new Set<string>();

const register = (
  family: string,
  faces: readonly [url: string, unicodeRange: string][],
  style: "normal" | "italic",
  weights: string[],
) => {
  if (typeof FontFace === "undefined") return family;
  for (const weight of weights) {
    const key = `${family}-${style}-${weight}`;
    if (loaded.has(key)) continue;
    loaded.add(key);
    for (const [url, unicodeRange] of faces) {
      queueMicrotask(() => {
        const handle = delayRender(`Loading bundled font ${key}`);
        const face = new FontFace(family, `url(${url}) format('woff2')`, {
          weight,
          style,
          unicodeRange,
        });
        face
          .load()
          .then(() => {
            document.fonts.add(face);
            continueRender(handle);
          })
          // Never silently fall back to a system font: fail the render.
          .catch((err) =>
            cancelRender(new Error(`Bundled font ${key} failed to load: ${err}`)),
          );
      });
    }
  }
  return family;
};

export const loadSpaceGrotesk = (weights: string[]) => ({
  fontFamily: register(
    "Space Grotesk",
    [
      [spaceGroteskUrl, LATIN],
      [spaceGroteskExtUrl, LATIN_EXT],
    ],
    "normal",
    weights,
  ),
});
export const loadPlayfair = (style: "normal" | "italic", weights: string[]) => ({
  fontFamily: register(
    "Playfair Display",
    style === "italic"
      ? [
          [playfairItalicUrl, LATIN],
          [playfairItalicExtUrl, LATIN_EXT],
        ]
      : [
          [playfairUrl, LATIN],
          [playfairExtUrl, LATIN_EXT],
        ],
    style,
    weights,
  ),
});
