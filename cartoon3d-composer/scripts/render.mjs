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
    if (token === "--comp" && next) {
      args.comp = next;
      i++;
    } else if (token === "--props" && next) {
      args.props = next;
      i++;
    } else if (token === "--out" && next) {
      args.out = next;
      i++;
    } else if (token === "--gl" && next) {
      if (next !== "angle" && next !== "swangle") {
        throw new Error(`Invalid --gl value "${next}". Expected "angle" or "swangle".`);
      }
      args.gl = next;
      i++;
    } else if (token === "--scale" && next) {
      args.scale = Number(next);
      if (!Number.isFinite(args.scale) || args.scale <= 0) {
        throw new Error(`Invalid --scale value "${next}".`);
      }
      i++;
    } else if (token === "--still-frame" && next) {
      args.stillFrame = Number.parseInt(next, 10);
      if (!Number.isFinite(args.stillFrame) || args.stillFrame < 0) {
        throw new Error(`Invalid --still-frame value "${next}".`);
      }
      i++;
    }
  }

  if (!args.out) {
    throw new Error("Missing required --out <path> argument.");
  }
  return args;
}

function loadInputProps(propsArg) {
  if (!propsArg) return {};
  if (fs.existsSync(propsArg)) {
    return JSON.parse(fs.readFileSync(propsArg, "utf8"));
  }
  return JSON.parse(propsArg);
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

  const t0 = Date.now();
  const serveUrl = await bundle({
    entryPoint,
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
    await renderMedia({
      composition,
      serveUrl,
      outputLocation: outPath,
      inputProps,
      codec: "h264",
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
        return [
          ...head,
          "-profile:v",
          "high",
          "-level:v",
          "4.1",
          "-g",
          "30",
          "-keyint_min",
          "30",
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
