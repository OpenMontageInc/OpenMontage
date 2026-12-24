# Capability Extension Protocol

## When to Use

When you encounter a production need that no existing tool covers. The agent can extend the system — but with guardrails. This replaces the blanket "do NOT write ad-hoc Python scripts" rule with a structured protocol.

## Assessment First

Before writing anything, classify the gap:

| Gap Type | Example | Action |
|----------|---------|--------|
| **One-off transform** | Custom image crop, color adjustment, format conversion | Write a project-scoped Python script |
| **Recurring visual need** | New illustration style, custom chart type | Generate a custom playbook or Remotion component |
| **Missing provider** | User wants a specific API not in the registry | Create a minimal tool wrapper |
| **Missing knowledge** | Agent doesn't know how to prompt a specific model | Use web search to learn, then document as a Layer 3 skill |

## Hosted-Model Gaps (a model is reachable with an existing key but has no tool)

The most common gap in practice is a model hosted by an already configured provider (for example a fal.ai endpoint) that has no wrapper in the registry, or whose wrapper is stale. In a field production, this gap led to three costly mistakes:

- lip-sync was reported "0/5" and the concept was designed around hidden mouths, while three working lip-sync/avatar endpoints were reachable through the configured key;
- the image model the user named was assumed not to exist, because the wrapper only knew an older one;
- the existing i2v wrapper sent the start frame to the wrong field, left paid audio on, limited duration to 5/10 s and under-estimated cost about 4×.

Protocol:

1. **Search before declaring absence.** For every capability the brief needs and the registry reports as missing, search the catalogs of configured hosting providers (for fal: the model search / OpenAPI endpoints). Report "not available" only after that search, and say what was searched.
2. **Read the endpoint's live schema** (OpenAPI) before the first call. Check field names (`image_url` vs `start_image_url`), defaults that cost money (`generate_audio`), allowed durations and aspect ratios. If an existing wrapper disagrees with the live schema, the wrapper is stale: do not route through it. Report the defect.
3. **Price from the provider, not from the wrapper.** Get the unit price from the provider's pricing API or page, announce it before the first paid call, and **reconcile after the call** using the billed units the provider returns (for fal, the `x-fal-billable-units` response header). Record both the estimated and the billed cost in the asset sidecar and the manifest.
4. **Wrap or script; never inline.** Call the endpoint from a persisted project script (`projects/<id>/scripts/<name>.py`) or a minimal project tool wrapper (see below). Do not use one-off heredocs in the shell. The generation recipe must survive context resets and be auditable; code that exists only in a chat log cannot be re-run by the next agent.
5. **Write a job record before the result is fetched.** Store the request id in a sidecar JSON (`<asset>.job.json`) as soon as the request is submitted. After an interruption, poll that request id instead of paying again.
6. **Log it.** One `capability_extension` decision per endpoint, the first time it is used (`options_considered` names the stale or missing wrapper). Tell the user which endpoint and price you are using and why the registry path does not work.
7. **Promote what generalizes.** If an endpoint proves useful beyond the project, propose a proper registry tool (or a fix to the stale wrapper) as follow-up work instead of copying the project script into the next project.

## Rules for Ad-Hoc Scripts

Scripts are allowed ONLY when:
1. No existing tool covers the need (verified against registry via preflight)
2. The script is idempotent (safe to re-run)
3. The script produces a file artifact in the project workspace
4. The script is logged in the decision log: `category: "capability_extension"`
5. The user is informed: "I wrote a custom script for X because no existing tool handles Y"
6. The script does NOT call external APIs without user approval

Scripts go in: `projects/<project-name>/scripts/`

### Script Template

```python
"""<One-line description of what this script does>

Created by capability extension protocol because: <reason no existing tool covers this>
Decision log entry: <decision_id>
"""
import sys
from pathlib import Path

def main(input_path: str, output_path: str) -> None:
    # Idempotent: check if output already exists
    out = Path(output_path)
    if out.exists():
        print(f"Output already exists: {out}")
        return

    # ... transformation logic ...

    print(f"Created: {out}")

if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
```

## Rules for Custom Playbooks

When the existing playbooks don't match the brief:
1. Use `lib/playbook_generator.py` to create a new playbook
2. Base it on the closest existing playbook if possible
3. Validate against `schemas/styles/playbook.schema.json`
4. Save to `styles/custom/<project-name>.yaml`
5. Log as decision: `category: "playbook_selection"`, `subject: "custom playbook created"`

## Rules for New Skills (Technique Learning)

When the agent discovers technique knowledge during web research:
1. Document it as a project-scoped skill: `projects/<project-name>/skills/<name>.md`
2. Follow the Layer 3 skill format:
   - Provider name and version
   - Provider-specific prompting patterns
   - Optimal parameters for this use case
   - Quality tips and known failure modes
   - Source URLs for the information
3. Reference it in the decision log
4. Suggest promoting to `.agents/skills/` if it's generally useful

## Rules for Tool Wrappers

When a user needs a specific provider that isn't in the registry:
1. The agent can create a minimal `BaseTool` subclass
2. Save to `projects/<project-name>/tools/<name>.py`
3. It MUST inherit from `BaseTool` and implement the full contract (input_schema, execute, capabilities, etc.)
4. It MUST be registered before use
5. Log as decision: `category: "capability_extension"`
6. Requires user approval before first paid API call

## What Is Still Forbidden

- Bypassing the pipeline (all production still goes through stages)
- Calling external APIs without user knowledge
- Modifying existing tools in `tools/` (create wrappers, don't modify originals)
- Skipping the decision log
- Writing scripts that have side effects beyond their output file (no sending emails, no pushing to remote, no deleting files outside project workspace)

## Decision Log Entry Format

Every extension must be logged:

```json
{
  "decision_id": "ext-001",
  "stage": "<current stage>",
  "category": "capability_extension",
  "subject": "Created custom <script|playbook|skill|tool> for <purpose>",
  "options_considered": [
    {"option_id": "existing-tool", "label": "<closest existing tool>", "rejected_because": "<why it doesn't work>"},
    {"option_id": "extension", "label": "<what was created>", "reason": "<why this approach>"}
  ],
  "selected": "extension",
  "reason": "<concise justification>",
  "user_visible": true,
  "confidence": 0.8
}
```
