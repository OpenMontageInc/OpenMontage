---
name: pixelrouter
description: Quote, pin and resume image or video generation through Pixel Router in OpenMontage.
---

# Pixel Router

Use `pixelrouter_image` or `pixelrouter_video` for one generated asset at a
time. Each tool needs a Live key and its own positive USD cap in the environment.
See [provider setup](../../../docs/PROVIDERS.md#pixel-router). Never print the key.

1. Prepare a prompt and optional settings from the tool schema. Supply only
   public HTTPS references the user authorizes sharing. Quoting sends these
   inputs to Pixel Router. Do not publish local files to obtain a URL.
2. Call the tool directly with `quote_only=True`. Show the selected model,
   settings and quoted USD price for approval. A quote reserves no funds.
3. Pin the returned model, keep the same inputs, set `max_cost` to the approved
   positive USD amount and remove `quote_only`. Give each shot a unique
   `output_path` and `job_path`. The environment cap still applies.
4. On timeout, pass the saved `resume_job` and `output_path` to the same tool.
   If submission was interrupted without a receipt, check dashboard activity
   before submitting again. A client timeout does not cancel a generation.
5. Inspect the downloaded file. Check aspect ratio, reference fidelity and,
   for video, duration and frame continuity.

[API documentation](https://pixelrouter.ai/docs)
