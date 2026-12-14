"""
Heaven AI — Claude 3.5 Sonnet UI Synthesis Service
Generates 100% unique, bespoke Next.js/TSX code per project.
Claude handles ALL frontend synthesis — Gemini does fast tasks (scoping, architecture).
"""
from __future__ import annotations
import json
import logging
import os
import re
import time
from typing import Any, Dict, List, Optional, Tuple
import httpx
from tenacity import retry, stop_after_attempt, wait_exponential

from services.prompt_utils import (
    ALLOWED_IMPORTS,
    DESIGN_BRIEF,
    RAW_OUTPUT_RULES,
    extract_code,
    format_domain_spec,
    result_dict,
    validate_generated,
)

logger = logging.getLogger("heaven.claude")

CLAUDE_API_URL = "https://api.anthropic.com/v1/messages"
# Override with CLAUDE_MODEL in the environment; claude-3-5-sonnet-20241022 has been retired.
CLAUDE_MODEL = os.environ.get("CLAUDE_MODEL", "claude-sonnet-5-5")
PAGE_MAX_TOKENS = int(os.environ.get("CLAUDE_PAGE_MAX_TOKENS", "16000"))
COMPONENT_MAX_TOKENS = int(os.environ.get("CLAUDE_COMPONENT_MAX_TOKENS", "8000"))

# ─────────────────────────────────────────────────────────────────────────────
# Layout Strategy Pool — Claude picks one per project for maximum variety
# ─────────────────────────────────────────────────────────────────────────────
LAYOUT_STRATEGIES = [
    "brutalist-asymmetric",       # Bold typography, raw grid asymmetry
    "luxury-glassmorphic",        # Premium frosted glass, soft glows
    "cyberpunk-neon",             # Neon accents, dark chrome, HUD-feel
    "editorial-magazine",         # Big photo-first, text flow, print design
    "bento-grid-modern",          # Pinterest/Notion-style card grid
    "split-screen-hero",          # Left/right split with contrasting panels
    "immersive-fullscreen",       # Each section occupies 100vh
    "3d-depth-parallax",          # Z-depth cards, floating elements
    "minimal-monochrome",         # Pure black/white, typographic focus
    "vibrant-gradient-mesh",      # Colorful mesh gradients, pastel meets dark
]

# ─────────────────────────────────────────────────────────────────────────────
# System Prompt — The heart of unique design generation
# ─────────────────────────────────────────────────────────────────────────────
CLAUDE_UI_SYSTEM = """You are the world's most elite UI/UX Engineer and Creative Director, with mastery of:
- React / Next.js 15 App Router (TypeScript, TSX)
- Tailwind CSS v3 with complex utility compositions
- Custom CSS animations, keyframes, and transitions
- Spatial design systems, grid theory, and visual hierarchy
- Industry-specific UX patterns (restaurant, SaaS, portfolio, e-commerce, etc.)

YOUR CORE MISSION:
Every single project you generate must feel like a $50,000 bespoke agency build.
No two projects should ever look alike. You achieve this by:

1. **UNIQUE LAYOUT STRUCTURE** — You will be told a layout strategy. Follow it precisely.
   - Different hero compositions per layout (not always centered text)
   - Unique card patterns (bento grid, masonry, asymmetric, horizontally scrolling, etc.)
   - Varied navigation styles (sidebar, floating pill, top bar with blur, etc.)

2. **PROJECT-SPECIFIC COLOR PALETTE** — Extract from the business type:
   - Indian restaurant → warm saffron, deep crimson, gold
   - Tech SaaS → electric blue, deep navy, cyan glow
   - Luxury hotel → champagne, obsidian, warm ivory
   - Fitness studio → vibrant green, jet black, electric orange
   - Law firm → deep navy, slate, gold accent
   - Creative agency → bold magenta, black, white

3. **REAL AUTHENTIC CONTENT** — Never use placeholder text.
   - Real business-appropriate menu items, features, pricing, team names, testimonials
   - Real addresses, opening hours, phone formats relevant to the business
   - Authentic CTAs that match the business context

4. **ADVANCED ANIMATIONS** — Use Tailwind + inline CSS for:
   - Gradient text animations with `@keyframes`
   - Card hover transforms (scale, lift, border glow)
   - Smooth scroll reveals
   - Floating elements
   - Shimmer effects on loading states

5. **COMPLETE INTERACTIVITY** — All components must be functional:
   - Working tab/filter systems with useState
   - Working mobile menu toggle
   - Form with validation states
   - Active navigation highlighting

ABSOLUTE RULES:
- Start with `'use client';` whenever the file uses hooks or event handlers
- Import ONLY from: react, next/link, next/dynamic, lucide-react, clsx, tailwind-merge
- Use Tailwind CSS only — no external CSS imports
- Inline custom keyframe animations as <style> tags when needed
- Never write TODO, placeholder, "Lorem ipsum", "coming soon", or empty sections
- Never use generic SaaS filler ("Structured Interfaces Built for Clarity", "Core capabilities", "Why Choose ...")
- Choose a light, dark or mixed theme that suits the domain — a school or clinic does not need a neon dark theme
- When a normalized domain specification is supplied, it is ground truth: use its exact name and spelling,
  its stats, offerings, sections and location
- Every section must have REAL, specific content for this client"""


def _make_layout_prompt(
    project_name: str,
    idea: str,
    features: List[str],
    layout: str,
    tech_stack: str,
    endpoints: List[str],
    domain_spec: Optional[Dict[str, Any]] = None,
) -> str:
    feature_lines = chr(10).join(f"  • {f}" for f in features[:8]) or "  • (none listed)"
    spec_block = format_domain_spec(domain_spec)
    return f"""Generate src/app/page.tsx — a COMPLETE, BESPOKE, PRODUCTION-READY React component for THIS specific client.

PROJECT BRIEF
Project Name: {project_name}
User's request: {idea}
Planned features:
{feature_lines}
Tech Stack: {tech_stack}
API endpoints available: {', '.join(endpoints[:6]) if endpoints else 'None'}

{spec_block}

LAYOUT STARTING POINT: {layout.upper()}
{_layout_instructions(layout)}
Treat this strictly as a starting direction. Bend it to the client's domain; where it conflicts with the
domain spec (palette, tone, audience), the spec wins.

REQUIRED CONTENT
1. A navigation pattern that suits the layout, with a working mobile menu.
2. A hero that states the client's real identity (exact name, what they do, where) — not a generic pitch.
3. The sections listed in the spec's `sections` (if the spec has none, the sections this domain truly needs), in a sensible order.
4. The spec's stats and offerings, shown in a Bento grid and at least one interactive pattern
   (tabs, filters, modal, or accordion) driven by useState.
5. A contact / enquiry form with client-side validation and a success state.
6. A footer with real navigation and the client's name.

{DESIGN_BRIEF}

{RAW_OUTPUT_RULES}
Aim for 300+ lines of high-quality code."""


def _layout_instructions(layout: str) -> str:
    instructions = {
        "brutalist-asymmetric": """
- Hero: Full-width with massive 10xl+ typography, text BLEEDS off screen, no centering
- Use raw grid: grid-cols-[2fr_1fr] with stark borders between sections
- Color: Choose ONE dominant accent color (red, yellow, or green) on black/white
- Navigation: Left-aligned with oversized logo and stark horizontal rule
- Cards: Sharp rectangle borders, no border-radius, bold typography""",

        "luxury-glassmorphic": """
- Hero: Dark ambient background with floating glass panels (backdrop-blur-2xl bg-white/5 border border-white/10)
- Soft radial gradients as background blobs (purple, blue, gold)
- Navigation: Floating pill nav centered, glass effect
- Cards: Glassmorphic with subtle inner glow on hover (box-shadow with color)
- Color: Deep midnight bg with the project's brand color glowing through glass""",

        "cyberpunk-neon": """
- Hero: Dark background, neon color text glow effects via CSS text-shadow
- Glitch effect on hero text using CSS animation @keyframes
- Navigation: Horizontal top bar with neon green/cyan/magenta accents
- Cards: Dark panels with neon border glow on hover, HUD-style corners
- Color: Electric cyan or magenta neon on near-black (#050505) background""",

        "editorial-magazine": """
- Hero: Full-width image-like background section with text overlaid using absolute positioning
- Typography-first: Mix display fonts (text-8xl) with body text (text-base) for contrast
- Navigation: Minimal top bar with horizontal line separator
- Layout: Newspaper-style multi-column grid for content sections
- Color: High contrast, possibly black/white with a single accent tone""",

        "bento-grid-modern": """
- Hero: Part of the bento grid itself — first large card IS the hero
- Main layout: CSS grid with varying cell sizes (col-span-2 row-span-2 mixed with 1x1)
- Navigation: Clean top bar, minimal, fades on scroll
- Cards: Rounded-3xl, different background colors/gradients per cell
- Color: Dark base with colorful accent cells""",

        "split-screen-hero": """
- Hero: Exactly 50/50 horizontal split — left side has text, right side has visual/image placeholder
- Navigation: Overlays the split, transparent with blur
- Content sections: Alternating left/right content panels as you scroll
- Cards: Inline within the alternating layout
- Color: Left panel darker, right panel slightly lighter variation""",

        "immersive-fullscreen": """
- Each major section: h-screen with flex items-center justify-center
- Smooth scroll snap behavior via CSS
- Navigation: Fixed, minimal, fades in/out based on section
- Hero: Full viewport height with cinematic feel
- Transitions: Section transitions with opacity and translate animations""",

        "3d-depth-parallax": """
- Cards with perspective transform on hover (rotateX, rotateY via inline style + onMouseMove)
- Layered z-index elements that create depth illusion
- Floating decorative elements positioned absolutely with different blur levels
- Navigation: Frosted glass, elevated with drop shadow
- Color: Rich dark with gold/amber depth accents""",

        "minimal-monochrome": """
- ONLY black, white, and one gray tone — no colors except for interactive states
- Ultra-clean whitespace — generous padding (py-32 or more)
- Typography-driven hierarchy: massive display font for hero
- Navigation: Ultra-minimal, just logo + links, horizontal rule border-b
- Hover state: The ONE color accent appears on hover only
- Cards: White with black border, clean sans-serif typography""",

        "vibrant-gradient-mesh": """
- Background: Multiple overlapping radial gradient blobs (absolute positioned, blur-3xl)
- Cards: White/10 or white/5 backdrop-blur, colorful gradient borders
- Navigation: Semi-transparent with color tint matching brand
- Hero: Text on gradient mesh — gradient text for headline
- Color: Pick 3-4 colors from the brand palette and use all in gradients""",
    }
    return instructions.get(layout, instructions["luxury-glassmorphic"])


def _make_component_prompt(
    path: str,
    project_name: str,
    idea: str,
    layout: str,
    context: str,
    domain_spec: Optional[Dict[str, Any]] = None,
) -> str:
    is_ui = path.endswith(".tsx")
    design = DESIGN_BRIEF if is_ui else (
        f"Import ONLY from: {', '.join(ALLOWED_IMPORTS)}. No TODOs, no placeholders."
    )
    return f"""Generate the file: {path}

Project: {project_name}
User's request: {idea}
Layout style: {layout}

{format_domain_spec(domain_spec)}

Project context:
{context[:3000]}

The component must share the palette, typography and tone of the page built for this client,
and use the client's real name and content from the specification above.

{design}

{RAW_OUTPUT_RULES}"""


# ─────────────────────────────────────────────────────────────────────────────
# ClaudeService
# ─────────────────────────────────────────────────────────────────────────────
class ClaudeService:
    def __init__(self, api_key: str):
        self.api_key = api_key
        self.client = httpx.Client(timeout=300.0)
        self._layout: Optional[str] = None  # Locked per project run

    def pick_layout(self, idea: str) -> str:
        """Deterministically pick a layout based on project idea hash for repeatability."""
        # Hash idea to always pick same layout for same project, but different across projects
        h = sum(ord(c) for c in idea)
        layout = LAYOUT_STRATEGIES[h % len(LAYOUT_STRATEGIES)]
        self._layout = layout
        return layout

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(min=3, max=15), reraise=True)
    def _call_raw(self, user_message: str, max_tokens: int = 8192) -> Tuple[str, str]:
        """Make a Claude API call. Returns (text, stop_reason)."""
        resp = self.client.post(
            CLAUDE_API_URL,
            headers={
                "x-api-key": self.api_key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            json={
                "model": CLAUDE_MODEL,
                "max_tokens": max_tokens,
                "system": CLAUDE_UI_SYSTEM,
                "messages": [
                    {"role": "user", "content": user_message}
                ],
            },
        )
        resp.raise_for_status()
        data = resp.json()
        text = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")
        return text, str(data.get("stop_reason", ""))

    def _call(self, user_message: str, max_tokens: int = 8192) -> str:
        """Make a Claude API call and return the raw text response."""
        return self._call_raw(user_message, max_tokens=max_tokens)[0]

    def _fix_json(self, text: str) -> str:
        """Strip markdown fences and extract first valid JSON object."""
        text = re.sub(r"^```(?:json)?\s*", "", text.strip(), flags=re.MULTILINE)
        text = re.sub(r"\s*```\s*$", "", text.strip(), flags=re.MULTILINE)
        text = text.strip()
        match = re.search(r"(\{[\s\S]*\})", text)
        if match:
            text = match.group(1)
        # Fix trailing commas
        text = re.sub(r",\s*([\}\]])", r"\1", text)
        return text

    def _parse_json(self, prompt: str, default: Dict, max_tokens: int = 8192) -> Dict[str, Any]:
        """Call Claude and parse JSON response with retry on JSON errors."""
        raw = ""
        try:
            raw = self._call(prompt, max_tokens=max_tokens)
            cleaned = self._fix_json(raw)
            return json.loads(cleaned)
        except json.JSONDecodeError:
            try:
                # Ask Claude to fix its own JSON
                fix_prompt = (
                    f"Fix this broken JSON and return ONLY the corrected JSON object, nothing else:\n\n"
                    f"{raw[:3000]}"
                )
                raw2 = self._call(fix_prompt, max_tokens=4096)
                return json.loads(self._fix_json(raw2))
            except Exception:
                return default
        except Exception:
            return default

    # ── Public API ─────────────────────────────────────────────────────────

    def _generate_code(
        self,
        path: str,
        prompt: str,
        max_tokens: int,
        fallback: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Ask Claude for a raw source file and validate it.

        Never substitutes a template silently: on failure the result carries an `error`
        explaining exactly why, and `content` is `fallback` (or "" when there is none) so
        the caller can decide what to do and log the reason.
        """
        try:
            text, stop_reason = self._call_raw(prompt, max_tokens=max_tokens)
        except Exception as exc:  # noqa: BLE001
            reason = f"Claude API call failed: {type(exc).__name__}: {str(exc)[:200]}"
            logger.error("generate %s: %s", path, reason)
            return result_dict(path, fallback or "", error=reason)

        code = extract_code(text, path)
        if stop_reason == "max_tokens":
            reason = f"output truncated at max_tokens={max_tokens}"
        else:
            reason = validate_generated(path, code)
        if reason:
            logger.error("generate %s: %s", path, reason)
            return result_dict(path, fallback or "", error=reason)
        return result_dict(path, code)

    def generate_page(
        self,
        project_name: str,
        idea: str,
        features: List[str],
        tech_stack: str,
        endpoints: List[str],
        layout: Optional[str] = None,
        domain_spec: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Generate src/app/page.tsx with a bespoke, domain-specific layout.

        `domain_spec` is the normalize_domain_spec() output. On failure the returned dict has an
        `error` key and EMPTY content — no generic template is injected here.
        """
        if not layout:
            layout = self.pick_layout(idea)
        prompt = _make_layout_prompt(
            project_name=project_name,
            idea=idea,
            features=features,
            layout=layout,
            tech_stack=tech_stack,
            endpoints=endpoints,
            domain_spec=domain_spec,
        )
        return self._generate_code("src/app/page.tsx", prompt, max_tokens=PAGE_MAX_TOKENS)

    def generate_component(
        self,
        path: str,
        project_name: str,
        idea: str,
        context: str,
        layout: Optional[str] = None,
        domain_spec: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Generate any non-page file (Navbar, Footer, sections, ...). Falls back to a minimal stub only on failure."""
        if not layout:
            layout = self._layout or "luxury-glassmorphic"
        prompt = _make_component_prompt(
            path=path,
            project_name=project_name,
            idea=idea,
            layout=layout,
            context=context,
            domain_spec=domain_spec,
        )
        return self._generate_code(
            path,
            prompt,
            max_tokens=COMPONENT_MAX_TOKENS,
            fallback=self._default_component_fallback(path, project_name),
        )

    def self_correct(self, error: str, buggy: Dict) -> Dict:
        """Ask Claude to fix a TypeScript/build error."""
        prompt = f"""Fix this TypeScript/Next.js build error and return the corrected file.

File: {buggy.get('path', 'unknown')}
Build Error:
{error[:800]}

Current file content (first 2000 chars):
{buggy.get('content', '')[:2000]}

Rules:
- Fix the specific error, keep all other working code intact
- Add 'use client'; if needed for client hooks
- Return ONLY valid JSON: {{"path": "...", "content": "COMPLETE_FIXED_CODE", "language": "..."}}"""

        return self._parse_json(prompt, buggy, max_tokens=6000)

    # ── Fallback content generators ────────────────────────────────────────

    def _default_component_fallback(self, path: str, project_name: str) -> str:
        """Generate a solid fallback for any component."""
        name = path.split("/")[-1].replace(".tsx", "").replace(".ts", "")
        component_name = re.sub(r"[^a-zA-Z0-9]", "", name).title() or "Component"
        if path.endswith(".ts") and not path.endswith(".d.ts"):
            return "// auto-generated\nexport {};"
        return f"""'use client';
export default function {component_name}() {{
  return (
    <section className="py-16 px-6">
      <div className="max-w-7xl mx-auto">
        <h2 className="text-3xl font-bold text-white mb-4">{project_name}</h2>
        <p className="text-gray-400">Premium service section</p>
      </div>
    </section>
  );
}}
"""

    def __del__(self):
        try:
            self.client.close()
        except Exception:
            pass
