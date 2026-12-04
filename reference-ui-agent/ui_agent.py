"""
Reference Driven UI Agent — Screenshot / Image version
=======================================================
DNotifier multi-agent workflow (same dnotifier-app project):

    screenshot.png
        -> ui-analyzer  (Gemini 2.0 Flash, vision — reads the image)
        -> ui-planner   (Gemini 2.0 Flash — layout hierarchy + design tokens)
        -> ui-builder   (GPT-4o — writes single-file HTML + Tailwind)
        -> ui-reviewer  (Gemini 2.0 Flash — spec vs code, fix list)
        -> ui-builder (2nd pass, only if reviewer found fixes)
        -> output.html (saved via ui.save_code, or from the builder reply)

Run (needs DNotifier Starter — AI is Live on this project):
    pip install -r requirements.txt
    # .env  (never commit it)
    # DNOTIFIER_APP_ID=app_...
    # DNOTIFIER_SECRET=...
    python ui_agent.py --image reference.png --out output.html

    # Optional:
    python ui_agent.py --image reference.png --out output.html \
        --prompt "Make it responsive, keep the same colours" \
        --stack "HTML + Tailwind CDN, single file"

Dry run (no keys, no credits — only checks prompts + saves a template):
    python ui_agent.py --image reference.png --dry-run

Notes, honestly:
- The image is sent to the analyzer as a multimodal message
  (DNotifier ImageContentPart: {"type": "image", "mimeType": ...,
  "base64": ...}), so the vision model actually sees the screenshot.
- First output is usually 70-80% close, not 100% pixel-perfect.
  The reviewer + 2nd builder pass is what closes the gap.
- Do not use it to make an exact copy of someone else's copyrighted
  design — use a reference for layout / style inspiration, then make
  the text and branding your own.
"""

import argparse
import asyncio
import base64
import json
import mimetypes
import os
import re
import sys
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

DEFAULT_STACK = "HTML + Tailwind CDN, single self-contained file, no build step"
MIME_FALLBACK = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg",
                "jfif": "image/jpeg", "webp": "image/webp", "gif": "image/gif"}


# ---------------------------------------------------------------- helpers
def load_image(image_path: str) -> tuple[str, str]:
    """Return (mime_type, base64) for a screenshot file."""
    path = Path(image_path)
    if not path.exists():
        raise FileNotFoundError(f"Screenshot not found: {image_path}")
    mime, _ = mimetypes.guess_type(str(path))
    if not mime:
        mime = MIME_FALLBACK.get(path.suffix.lower().lstrip("."), "image/png")
    return mime, base64.b64encode(path.read_bytes()).decode("utf-8")


def extract_html(text: str) -> str:
    """Pull the HTML out of a model reply (fenced code block or raw)."""
    if not text:
        return ""
    match = re.search(r"```(?:html)?\s*(.*?)```", text, re.DOTALL | re.IGNORECASE)
    if match:
        return match.group(1).strip()
    return text.strip()


def extract_json(text: str) -> dict:
    """Pull a JSON object out of a model reply, tolerantly."""
    if not text:
        return {}
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        return {}
    try:
        return json.loads(match.group(0))
    except json.JSONDecodeError:
        return {}


def looks_like_html(text: str) -> bool:
    """True when text contains a real HTML document, not a confirmation."""
    return bool(text) and "<html" in text.lower()


def resolve_html(raw: str, saved_file: str | None = None) -> str:
    """Return the real HTML for a builder reply.

    The builder sometimes calls ui.save_code (saving to its own filename)
    and replies with only a confirmation sentence. Prefer the saved file,
    otherwise pull the HTML out of the reply text.
    """
    if saved_file:
        path = Path(saved_file)
        if path.exists():
            saved = path.read_text(encoding="utf-8").strip()
            if looks_like_html(saved):
                return saved
    return extract_html(raw or "")


def vision_input(image_mime: str, image_b64: str, instruction: str) -> dict:
    """Multimodal DNotifier input: text + image content parts."""
    return {
        "messages": [
            {"role": "user", "content": [
                {"type": "text", "text": instruction},
                {"type": "image", "mimeType": image_mime, "base64": image_b64},
            ]}
        ]
    }


def output_of(result) -> str:
    """run_agent / ctx.run_agent return shape varies — normalise to text."""
    if isinstance(result, str):
        return result
    if isinstance(result, dict):
        return str(result.get("output") or result.get("text") or result)
    return str(result)


# ---------------------------------------------------------------- prompts
ANALYZER_INSTRUCTION = """You are the UI Analyzer. Look at the attached screenshot carefully
and describe it as a precise JSON spec — no code yet, only analysis.
Return ONLY valid JSON with these keys:
{
  "page_type": "landing page / dashboard / login / pricing / etc",
  "layout": "overall structure, top to bottom, left to right",
  "sections": [{"name": "...", "position": "top / left / centre ...",
                "elements": ["header", "button", ...]}],
  "colors": {"primary": "#hex", "background": "#hex", "text": "#hex",
             "accent": "#hex"},
  "typography": "headings font style/size, body font style/size",
  "components": ["navbar", "hero", "card grid", "button", "form", ...],
  "spacing_and_style": "rounded corners, shadows, gaps, borders",
  "text_content": "all visible headings, button labels and key text, exactly as shown"
}
If a colour is uncertain, give your best estimate. Do not invent
sections that are not in the screenshot."""

PLANNER_INSTRUCTION = """You are the UI Planner. You get a JSON UI spec from the analyzer.
Turn it into a build plan as JSON — no code yet:
{
  "page_title": "...",
  "structure": ["header", "hero", "features", "footer", ...],
  "design_tokens": {"colors": {...}, "fonts": "...", "radius": "...",
                    "spacing": "..."},
  "components": [{"name": "...", "html": "header/nav/section/div...",
                  "classes": "Tailwind classes to use", "content": "..."}],
  "responsive_notes": "how it should behave on mobile",
  "assets_needed": "use CSS gradients / emoji / inline SVG only, no external images"
}
Keep the plan faithful to the reference. Return ONLY valid JSON."""

BUILDER_INSTRUCTION = """You are the UI Builder. You get a JSON build plan.
Write ONE complete, self-contained HTML file for it:
- Use Tailwind via CDN, plus a small <style> block only if needed.
- Real text from the plan — no lorem ipsum, no placeholder boxes.
- Responsive: stack on mobile, grid on desktop.
- No external images; use gradients and inline SVG for visuals.
- Return ONLY the HTML code, no explanation — your reply itself must
  contain the complete code, never just a confirmation like "saved".
- Also call the ui.save_code tool with the full HTML, using the filename
  given in the build request, so it is saved to disk."""

REVIEWER_INSTRUCTION = """You are the UI Reviewer. You get the original UI spec JSON
and the generated HTML. Compare them and return ONLY valid JSON:
{
  "score_out_of_10": 7,
  "matches": ["what is already right"],
  "fixes": ["concrete fix 1", "concrete fix 2"]
}
Be strict but fair. If score is 8 or more, fixes may be empty.
Do not rewrite the HTML yourself."""


# ---------------------------------------------------------------- agent
async def main():
    parser = argparse.ArgumentParser(description="Reference Driven UI Agent")
    parser.add_argument("--image", required=True, help="Reference screenshot (png/jpg/webp)")
    parser.add_argument("--out", default="output.html", help="Output HTML file")
    parser.add_argument("--prompt", default="", help="Extra instructions, e.g. 'make it responsive'")
    parser.add_argument("--stack", default=DEFAULT_STACK)
    parser.add_argument("--builder-provider", default=os.environ.get("UI_BUILDER_PROVIDER", "open_ai"),
                        help="open_ai (gpt-4o) or google_gemini")
    parser.add_argument("--builder-model", default=os.environ.get("UI_BUILDER_MODEL", "gpt-4o"))
    parser.add_argument("--vision-provider", default=os.environ.get("UI_VISION_PROVIDER", "google_gemini"),
                        help="Provider for analyzer/planner/reviewer (vision). "
                             "Use open_ai if Gemini is not Live on this project.")
    parser.add_argument("--vision-model", default=os.environ.get("UI_VISION_MODEL", "gemini-2.0-flash"),
                        help="e.g. gemini-2.0-flash, or gpt-4o with --vision-provider open_ai")
    parser.add_argument("--dry-run", action="store_true",
                        help="No DNotifier call — print prompts and save a template")
    args = parser.parse_args()

    mime, image_b64 = load_image(args.image)
    print(f"Reference: {args.image} ({mime}, {len(image_b64)//1024} KB base64)")

    if args.dry_run:
        template = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="UTF-8">
<title>Reference UI — dry run template</title>
<script src="https://cdn.tailwindcss.com"></script></head>
<body class="bg-white text-slate-900">
<!-- DRY RUN: no live agent call was made. -->
<!-- Replace this file by running without --dry-run with a real screenshot. -->
<!-- Stack: {args.stack} | Extra prompt: {args.prompt or '-'} -->
<main class="max-w-5xl mx-auto p-8"><h1 class="text-3xl font-bold">Reference UI (dry run)</h1>
<p class="mt-2 text-slate-600">Run without --dry-run to generate the real UI from {args.image}.</p></main>
</body></html>
"""
        Path(args.out).write_text(template, encoding="utf-8")
        print(f"Dry run OK — template saved to {args.out}")
        print("Prompts ready: analyzer / planner / builder / reviewer (see ui_agent.py).")
        return

    # --- live run: DNotifier -------------------------------------------------
    from dnotifier import DNotifier, define_agent

    app_id = os.environ.get("DNOTIFIER_APP_ID")
    secret = os.environ.get("DNOTIFIER_SECRET")
    if not app_id or not secret:
        print("Missing DNOTIFIER_APP_ID / DNOTIFIER_SECRET in .env or Colab Secrets.",
              file=sys.stderr)
        print("Tip: run with --dry-run to test without keys.", file=sys.stderr)
        raise SystemExit(2)

    notifier = DNotifier(app_id=app_id, secret=secret,
                         user_id="quickstart", transport="http")
    await notifier.connect()
    print(f"Connected. AI enabled: {getattr(notifier, 'ai_enabled', 'unknown')}")

    state: dict = {"out": args.out, "saved": False, "saved_file": None}

    async def save_code(tool_args, context):
        code = extract_html(tool_args.get("code", ""))
        filename = tool_args.get("filename") or args.out
        Path(filename).write_text(code, encoding="utf-8")
        state["saved"] = True
        state["saved_file"] = filename
        return {"saved": filename, "chars": len(code)}

    save_tool = notifier.tools.register({
        "name": "ui.save_code",
        "description": "Save the final generated HTML to a file.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "filename": {"type": "string"},
                "code": {"type": "string"},
            },
            "required": ["code"],
        },
        "execute": save_code,
    })

    analyzer = define_agent(
        name="ui-analyzer",
        instructions=ANALYZER_INSTRUCTION,
        provider=args.vision_provider, model=args.vision_model,
        observability=True,
    )
    planner = define_agent(
        name="ui-planner",
        instructions=PLANNER_INSTRUCTION,
        provider=args.vision_provider, model=args.vision_model,
        observability=True,
    )
    builder = define_agent(
        name="ui-builder",
        instructions=BUILDER_INSTRUCTION,
        provider=args.builder_provider, model=args.builder_model,
        tools=[save_tool], permissions={"ui.save_code": ["execute"]},
        observability=True,
    )
    reviewer = define_agent(
        name="ui-reviewer",
        instructions=REVIEWER_INSTRUCTION,
        provider=args.vision_provider, model=args.vision_model,
        observability=True,
    )

    async def record(ctx, label: str) -> None:
        """record_step is a coroutine in dnotifier 1.0.17 — await it if so."""
        res = ctx.record_step({"label": label})
        if asyncio.iscoroutine(res):
            await res

    async def entry(ctx):
        await record(ctx, "1. Analyze screenshot")
        analysis = output_of(await ctx.run_agent(
            "ui-analyzer",
            input_data=vision_input(mime, image_b64,
                ANALYZER_INSTRUCTION + f"\nExtra request: {args.prompt or 'none'}"),
        ))
        ctx.state["analysis"] = analysis
        print("--- Analyzer done ---")

        await record(ctx, "2. Plan layout")
        plan = output_of(await ctx.run_agent(
            "ui-planner",
            input_data=f"UI spec JSON:\n{analysis}\nStack: {args.stack}",
        ))
        ctx.state["plan"] = plan
        print("--- Planner done ---")

        await record(ctx, "3. Build HTML")
        html_raw = output_of(await ctx.run_agent(
            "ui-builder",
            input_data=f"Build plan JSON:\n{plan}\nStack: {args.stack}\n"
                       f"Extra request: {args.prompt or 'none'}\n"
                       f"Save the file with ui.save_code using this exact filename: {args.out}\n"
                       "Also return the complete HTML code in your reply, not just a confirmation.",
        ))
        html = resolve_html(html_raw, state.get("saved_file"))
        if not looks_like_html(html):
            raise RuntimeError(
                "Builder did not return HTML code (it only confirmed a save). "
                "Run again — the builder must return the full HTML in its reply.")
        ctx.state["html"] = html
        print("--- Builder done ---")

        await record(ctx, "4. Review vs reference")
        review = extract_json(output_of(await ctx.run_agent(
            "ui-reviewer",
            input_data=f"Original spec:\n{analysis}\n\nGenerated HTML:\n{html}",
        )))
        print(f"--- Reviewer: {review.get('score_out_of_10', '?')}/10, "
              f"{len(review.get('fixes', []))} fixes ---")

        fixes = review.get("fixes") or []
        if fixes:
            await record(ctx, "5. Fix pass (builder round 2)")
            html2_raw = output_of(await ctx.run_agent(
                "ui-builder",
                input_data=f"Fix this HTML. Fixes:\n" + "\n".join(f"- {f}" for f in fixes) +
                           f"\n\nCurrent HTML:\n{html}\n"
                           f"Save the file with ui.save_code using this exact filename: {args.out}\n"
                           "Also return the complete HTML code in your reply, not just a confirmation.",
            ))
            html2 = resolve_html(html2_raw, state.get("saved_file"))
            if looks_like_html(html2):
                html = html2
                ctx.state["html"] = html

        # Always write the resolved HTML to the requested output file, even
        # when the builder saved it elsewhere via ui.save_code.
        Path(args.out).write_text(html, encoding="utf-8")
        print(f"Saved output to {args.out}")
        return {"output_file": args.out,
                "review_score": review.get("score_out_of_10"),
                "fixes_applied": len(fixes)}

    flow = DNotifier.Workflow(
        name="reference-ui-agent",
        description="Screenshot -> analysis -> plan -> HTML -> review -> fix",
        entry=entry, observability=True,
    ).register_agents({
        "ui-analyzer": analyzer,
        "ui-planner": planner,
        "ui-builder": builder,
        "ui-reviewer": reviewer,
    })

    result = await notifier.run_workflow(flow, input_data={
        "image": args.image, "prompt": args.prompt, "stack": args.stack,
    }, sender_id="quickstart")
    print(f"Done — output: {args.out}")
    print(f"Workflow result: {result}")


if __name__ == "__main__":
    asyncio.run(main())
