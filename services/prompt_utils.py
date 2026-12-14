"""
Heaven AI — shared prompt + output helpers for Claude and Gemini page generation.

Keeps the design brief, the domain-spec block and the "raw code out" handling in ONE
place so both LLM services behave identically.
"""
from __future__ import annotations

import json
import logging
from typing import Any, Dict, Optional

from agents.scaffold_templates import is_valid_tsx, is_valid_ts, strip_code_fences

logger = logging.getLogger("heaven.llm")

# Packages that are guaranteed to be in the generated package.json.
ALLOWED_IMPORTS = ("react", "lucide-react", "clsx", "tailwind-merge", "next/link", "next/dynamic")

# Phrases that mark generic SaaS filler. The LLM is told never to emit them.
BANNED_PHRASES = (
    "Structured Interfaces Built for Clarity",
    "Core capabilities",
    "Key Highlights",
    "Lorem ipsum",
    "Welcome to",
    "Premium Quality",
    "Expert Team",
    "Fast Delivery",
    "Why Choose",
    "coming soon",
    "Your Name Here",
    "Sarah Johnson",
    "Michael Chen",
)

DESIGN_BRIEF = f"""DESIGN DIRECTION — this must look like it was designed for THIS client, not a template:
- Invent a bespoke layout for this domain. Do not reuse a stock hero + 3 cards + testimonials + footer skeleton.
  Compose the page around the domain's real content: sections, order and emphasis come from the spec.
- Choose a colour palette that belongs to the domain (use the spec's accent_hex / palette_hint as the anchor)
  and a deliberate typography hierarchy (display size, section titles, body, captions) with real contrast.
  Light, dark or mixed themes are all fine — pick what suits the domain, but text must always be readable.
- Use at least one Bento-style grid (mixed col-span / row-span cells) for the offerings or highlights.
- Include genuine client-side interactivity with useState: at least two of — tabs, category filters,
  a modal / dialog, an accordion (FAQ / curriculum / menu), a working mobile menu, a validated form.
- Write realistic, specific copy in the domain's own vocabulary using the spec's name, location,
  stats and offerings. Where the spec is silent, invent plausible domain-appropriate detail, but never
  fabricate awards, ratings, client counts, phone numbers or street addresses.
- Responsive from 360px up, no horizontal overflow. Accessible: labels on inputs, aria-label on icon buttons.

HARD RULES
- Never write generic SaaS filler. These strings are banned anywhere in the output: {", ".join(f'"{p}"' for p in BANNED_PHRASES)}.
- Import ONLY from: {", ".join(ALLOWED_IMPORTS)}. No other packages, no next/image, no CSS imports, no fonts packages.
- Start the file with 'use client'; when it uses hooks or event handlers.
- Export a React component as the default export.
- No TODOs, no placeholder sections, no empty handlers."""

RAW_OUTPUT_RULES = """OUTPUT FORMAT
Return ONLY the complete file contents as plain source code.
No JSON wrapper, no markdown, no ``` fences, no explanation before or after."""


def spec_display_name(spec: Optional[Dict[str, Any]], default: str) -> str:
    """Best-effort brand name from a normalized spec."""
    if isinstance(spec, dict):
        for key in ("brand_name", "institution_name", "name", "project_name"):
            val = spec.get(key)
            if isinstance(val, str) and val.strip():
                return val.strip()
    return default


def format_domain_spec(spec: Optional[Dict[str, Any]], limit: int = 6000) -> str:
    """Render the normalized domain spec as a prompt block the LLM must treat as ground truth."""
    if not spec:
        return ""
    clean = {k: v for k, v in spec.items() if not str(k).startswith("_") and v not in (None, "", [], {})}
    try:
        body = json.dumps(clean, ensure_ascii=False, indent=2)
    except (TypeError, ValueError):
        body = str(clean)
    if len(body) > limit:
        body = body[:limit] + "\n... (truncated)"
    name = spec_display_name(spec, "")
    name_rule = (
        f'The client\'s exact name is "{name}" — use that spelling everywhere, never a variant.\n' if name else ""
    )
    return (
        "NORMALIZED DOMAIN SPECIFICATION (ground truth — build the site from this):\n"
        f"{name_rule}"
        "Use the stated stats, offerings, sections and location. Keep their meaning; you may reword for tone.\n"
        f"{body}"
    )


def extract_code(text: str, path: str = "") -> str:
    """Pull plain source out of an LLM reply.

    Handles ```tsx fences and the legacy {"path":..., "content":...} JSON wrapper. Markdown and
    JSON files are treated carefully: markdown legitimately contains fences, and a JSON file
    may itself have a "content" key.
    """
    raw = (text or "").strip()
    lower = path.lower()
    if lower.endswith((".md", ".mdx")):
        return strip_code_fences(raw) if raw.startswith("```") and raw.endswith("```") else raw
    code = strip_code_fences(raw)
    if not lower.endswith(".json") and code.startswith("{") and '"content"' in code[:400]:
        try:
            data = json.loads(code)
            if isinstance(data, dict) and isinstance(data.get("content"), str):
                return strip_code_fences(data["content"])
        except ValueError:
            pass
    return code


def validate_generated(path: str, code: str) -> Optional[str]:
    """Return None when `code` is acceptable for `path`, else the exact reason it is not."""
    if not code or not code.strip():
        return "empty response"
    if path.endswith(".tsx"):
        if not is_valid_tsx(code):
            return "response is not a React component with JSX (no component export or no JSX markup)"
    elif path.endswith(".ts") and not path.endswith(".d.ts"):
        if not is_valid_ts(code):
            return "response is not valid TypeScript source"
    return None


def result_dict(path: str, code: str, error: Optional[str] = None, language: str = "typescript") -> Dict[str, Any]:
    """Uniform return shape for generate_* helpers. `error` is set only when generation failed."""
    out: Dict[str, Any] = {"path": path, "content": code, "language": language}
    if error:
        out["error"] = error
    return out
