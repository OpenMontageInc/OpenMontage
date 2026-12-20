import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { bundle } from "@remotion/bundler";
import { renderMedia, renderStill, selectComposition } from "@remotion/renderer";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const PROJECT_ROOT = path.resolve(__dirname, "..");

function parseArgs(argv) {
  const args = {
    comp: "DioramaShort",
    props: undefined,
    out: undefined,
    gl: "angle",
    scale: 1,
    stillFrame: undefined,
  };

  for (let i = 0; i < argv.length; i++) {
    const token = argv[i];
    const next = argv[i + 1];

    if (token === "--comp") {
      if (!next || next.startsWith("--")) {
        throw new Error("Missing value for --comp.");
      }
      args.comp = next;
      i++;
    } else if (token === "--props") {
      if (!next || next.startsWith("--")) {
        throw new Error("Missing value for --props.");
      }
      args.props = next;
      i++;
    } else if (token === "--out") {
      if (!next || next.startsWith("--")) {
        throw new Error("Missing value for --out.");
      }
      args.out = next;
      i++;
    } else if (token === "--gl") {
      if (next !== "angle" && next !== "swangle") {
        throw new Error(`Invalid --gl value "${next}". Expected "angle" or "swangle".`);
      }
      args.gl = next;
      i++;
    } else if (token === "--scale") {
      args.scale = Number(next);
      if (!Number.isFinite(args.scale) || args.scale <= 0) {
        throw new Error(`Invalid --scale value "${next}".`);
      }
      i++;
    } else if (token === "--still-frame") {
      args.stillFrame = Number.parseInt(next, 10);
      if (!Number.isFinite(args.stillFrame) || args.stillFrame < 0) {
        throw new Error(`Invalid --still-frame value "${next}".`);
      }
      i++;
    } else {
      throw new Error(`Unknown CLI argument: ${token}`);
    }
  }

  if (!args.out) {
    throw new Error("Missing required --out <path> argument.");
  }
  return args;
}

function loadInputProps(propsArg) {
  if (!propsArg) return {};
  const trimmed = propsArg.trim();
  if (trimmed.startsWith("{")) {
    return JSON.parse(trimmed);
  }
  if (!fs.existsSync(propsArg)) {
    throw new Error(`Props file not found: ${propsArg}`);
  }
  return JSON.parse(fs.readFileSync(propsArg, "utf8"));
}

async function main() {
  const args = parseArgs(process.argv.slice(2));

  const remotionTmp = process.env.REMOTION_TMP;
  if (remotionTmp) {
    fs.mkdirSync(remotionTmp, { recursive: true });
    process.env.TMP = remotionTmp;
    process.env.TEMP = remotionTmp;
  }

  const outPath = path.resolve(args.out);
  fs.mkdirSync(path.dirname(outPath), { recursive: true });

  const inputProps = loadInputProps(args.props);
  const entryPoint = path.join(PROJECT_ROOT, "src", "index.ts");

  const publicDir = path.join(PROJECT_ROOT, "public");
  const t0 = Date.now();
  const serveUrl = await bundle({
    entryPoint,
    ...(fs.existsSync(publicDir) ? { publicDir } : {}),
    onProgress: () => {},
  });

  const composition = await selectComposition({
    serveUrl,
    id: args.comp,
    inputProps,
    chromiumOptions: { gl: args.gl },
  });

  if (args.stillFrame !== undefined) {
    await renderStill({
      composition,
      serveUrl,
      output: outPath,
      frame: args.stillFrame,
      inputProps,
      scale: args.scale,
      chromiumOptions: { gl: args.gl },
    });
  } else {
    const gop = String(composition.fps || 30);
    await renderMedia({
      composition,
      serveUrl,
      outputLocation: outPath,
      inputProps,
      codec: "h264",
      imageFormat: "png",
      pixelFormat: "yuv420p",
      crf: 18,
      x264Preset: "medium",
      scale: args.scale,
      chromiumOptions: { gl: args.gl },
      ffmpegOverride: ({ args: ffArgs }) => {
        if (!ffArgs.includes("libx264") || ffArgs.includes("copy")) {
          return ffArgs;
        }
        const outIdx = ffArgs.length - 1;
        const head = ffArgs.slice(0, outIdx);
        const tail = ffArgs[outIdx];
        const forcedPixFmt = head.includes("-pix_fmt")
          ? []
          : ["-pix_fmt", "yuv420p"];
        return [
          ...head,
          ...forcedPixFmt,
          "-profile:v",
          "high",
          "-level:v",
          "4.1",
          "-g",
          gop,
          "-keyint_min",
          gop,
          "-sc_threshold",
          "0",
          tail,
        ];
      },
    });
  }

  const elapsedSec = ((Date.now() - t0) / 1000).toFixed(2);
  console.log(
    JSON.stringify({
      status: "ok",
      comp: args.comp,
      gl: args.gl,
      out: outPath,
      stillFrame: args.stillFrame ?? null,
      elapsedSec: Number(elapsedSec),
    })
  );
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
