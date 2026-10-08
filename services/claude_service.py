"""
Heaven AI — Claude 3.5 Sonnet UI Synthesis Service
Generates 100% unique, bespoke Next.js/TSX code per project.
Claude handles ALL frontend synthesis — Gemini does fast tasks (scoping, architecture).
"""
from __future__ import annotations
import json
import os
import re
import time
from typing import Any, Dict, List, Optional
import httpx
from tenacity import retry, stop_after_attempt, wait_exponential

CLAUDE_API_URL = "https://api.anthropic.com/v1/messages"
CLAUDE_MODEL = "claude-3-5-sonnet-20241022"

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
- ALWAYS start with `'use client';` — every page uses interactivity
- Import ONLY from: react, next/link, next/image, lucide-react
- Use Tailwind CSS only — no external CSS imports
- Inline custom keyframe animations as <style> tags when needed
- Generate 300+ lines of high-quality, production-ready code
- Never write TODO, placeholder, "Lorem ipsum", "coming soon", or empty sections
- Never use white backgrounds unless explicitly for a light theme project
- Every section must have REAL data specific to the business/project"""


def _make_layout_prompt(
    project_name: str,
    idea: str,
    features: List[str],
    layout: str,
    tech_stack: str,
    endpoints: List[str],
) -> str:
    return f"""Generate src/app/page.tsx — a COMPLETE, BESPOKE, PRODUCTION-READY React component.

═══════════════════════════════════════════
PROJECT BRIEF
═══════════════════════════════════════════
Project Name: {project_name}
Business Idea: {idea}
Key Features: {chr(10).join(f'  • {f}' for f in features[:8])}
Tech Stack: {tech_stack}
API Endpoints available: {', '.join(endpoints[:6]) if endpoints else 'None'}

═══════════════════════════════════════════
LAYOUT STRATEGY: {layout.upper()}
═══════════════════════════════════════════
{_layout_instructions(layout)}

═══════════════════════════════════════════
REQUIRED SECTIONS (ALL must be present)
═══════════════════════════════════════════
1. Navigation bar — styled specifically for {layout}
2. Hero section — implements the layout strategy above (NOT just centered text)
3. Stats/social proof row — 4 real statistics specific to {project_name}
4. Main content section — cards/grid matching {layout} style
5. Features or services section — 3-6 items with icons from lucide-react
6. Testimonials — 2-3 real-feeling customer reviews
7. Contact or CTA section — with a functional form using useState
8. Footer — with navigation, social links, copyright

═══════════════════════════════════════════
OUTPUT FORMAT
═══════════════════════════════════════════
Return ONLY this JSON object, no markdown, no explanation:
{{"path": "src/app/page.tsx", "content": "COMPLETE_TSX_CODE_HERE", "language": "typescript"}}

The "content" must be the complete, runnable TSX file (300+ lines). Use \\n for newlines inside the JSON string."""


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
) -> str:
    return f"""Generate the file: {path}

Project: {project_name}
Idea: {idea}
Layout style: {layout}
Context:
{context[:1500]}

Return ONLY this JSON (no markdown):
{{"path": "{path}", "content": "COMPLETE_FILE_CONTENT", "language": "typescript"}}"""


# ─────────────────────────────────────────────────────────────────────────────
# ClaudeService
# ─────────────────────────────────────────────────────────────────────────────
class ClaudeService:
    def __init__(self, api_key: str):
        self.api_key = api_key
        self.client = httpx.Client(timeout=120.0)
        self._layout: Optional[str] = None  # Locked per project run

    def pick_layout(self, idea: str) -> str:
        """Deterministically pick a layout based on project idea hash for repeatability."""
        # Hash idea to always pick same layout for same project, but different across projects
        h = sum(ord(c) for c in idea)
        layout = LAYOUT_STRATEGIES[h % len(LAYOUT_STRATEGIES)]
        self._layout = layout
        return layout

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(min=3, max=15))
    def _call(self, user_message: str, max_tokens: int = 8192) -> str:
        """Make a Claude API call and return the raw text response."""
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
        return data["content"][0]["text"]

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

    def generate_page(
        self,
        project_name: str,
        idea: str,
        features: List[str],
        tech_stack: str,
        endpoints: List[str],
        layout: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Generate the main page.tsx with a unique bespoke layout."""
        if not layout:
            layout = self.pick_layout(idea)

        prompt = _make_layout_prompt(
            project_name=project_name,
            idea=idea,
            features=features,
            layout=layout,
            tech_stack=tech_stack,
            endpoints=endpoints,
        )

        fallback_content = self._default_page_fallback(project_name, idea, layout)
        result = self._parse_json(prompt, {
            "path": "src/app/page.tsx",
            "content": fallback_content,
            "language": "typescript",
        }, max_tokens=8192)

        # Ensure content is not empty
        if not result.get("content") or len(result.get("content", "")) < 200:
            result["content"] = fallback_content

        return result

    def generate_component(
        self,
        path: str,
        project_name: str,
        idea: str,
        context: str,
        layout: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Generate any non-page component (Navbar, Footer, sections, etc.)."""
        if not layout:
            layout = self._layout or "luxury-glassmorphic"

        prompt = _make_component_prompt(
            path=path,
            project_name=project_name,
            idea=idea,
            layout=layout,
            context=context,
        )

        fallback = self._default_component_fallback(path, project_name)
        result = self._parse_json(prompt, {
            "path": path,
            "content": fallback,
            "language": "typescript",
        }, max_tokens=4096)

        if not result.get("content") or len(result.get("content", "")) < 50:
            result["content"] = fallback

        return result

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

    def _default_page_fallback(self, project_name: str, idea: str, layout: str) -> str:
        """Generate a solid fallback page if Claude fails."""
        colors = self._derive_colors(idea)
        return f"""'use client';
import {{ useState }} from 'react';
import {{ Star, ArrowRight, Menu, X, CheckCircle, Phone, Mail, MapPin }} from 'lucide-react';

const FEATURES = [
  {{ icon: Star, title: 'Premium Quality', desc: 'Every detail crafted to perfection for {project_name}.' }},
  {{ icon: CheckCircle, title: 'Expert Team', desc: 'Industry veterans with decades of combined experience.' }},
  {{ icon: ArrowRight, title: 'Fast Delivery', desc: 'Your project delivered on time, every time.' }},
];

const TESTIMONIALS = [
  {{ name: 'Sarah Johnson', text: 'Absolutely outstanding! Best experience I have ever had.', stars: 5, avatar: '👩' }},
  {{ name: 'Michael Chen', text: 'Exceeded every expectation. Will recommend to everyone.', stars: 5, avatar: '👨' }},
  {{ name: 'Emma Williams', text: 'Professional, efficient, and genuinely brilliant.', stars: 5, avatar: '👩‍💼' }},
];

export default function Page() {{
  const [menuOpen, setMenuOpen] = useState(false);
  const [email, setEmail] = useState('');
  const [submitted, setSubmitted] = useState(false);

  return (
    <main className="min-h-screen bg-gradient-to-br from-[{colors['bg_from']}] via-[{colors['bg_via']}] to-[{colors['bg_to']}] text-white">
      <style>{{`
        @keyframes float {{ 0%, 100% {{ transform: translateY(0px); }} 50% {{ transform: translateY(-12px); }} }}
        @keyframes glow {{ 0%, 100% {{ opacity: 0.6; }} 50% {{ opacity: 1; }} }}
        .float {{ animation: float 4s ease-in-out infinite; }}
        .glow {{ animation: glow 3s ease-in-out infinite; }}
      `}}</style>

      {{/* Nav */}}
      <nav className="fixed top-0 w-full z-50 backdrop-blur-xl bg-black/20 border-b border-white/10">
        <div className="max-w-7xl mx-auto px-6 py-4 flex justify-between items-center">
          <span className="text-xl font-black bg-gradient-to-r from-{colors['primary']} to-{colors['accent']} bg-clip-text text-transparent">
            {project_name}
          </span>
          <div className="hidden md:flex gap-8 text-sm text-gray-300">
            {{'About,Services,Portfolio,Contact'.split(',').map(l => (
              <a key={{l}} href={{`#${{l.toLowerCase()}}`}} className="hover:text-white transition-colors">{{}}</a>
            ))}}
          </div>
          <a href="#contact" className="hidden md:block px-5 py-2 rounded-full bg-gradient-to-r from-{colors['primary']} to-{colors['accent']} text-sm font-semibold hover:opacity-90 transition-opacity">
            Get Started
          </a>
          <button onClick={{() => setMenuOpen(!menuOpen)}} className="md:hidden text-white">
            {{menuOpen ? <X size={{24}} /> : <Menu size={{24}} />}}
          </button>
        </div>
        {{menuOpen && (
          <div className="md:hidden bg-black/90 backdrop-blur-xl px-6 pb-6 flex flex-col gap-4 text-sm text-gray-300">
            {{'About,Services,Portfolio,Contact'.split(',').map(l => (
              <a key={{l}} href={{`#${{l.toLowerCase()}}`}} onClick={{() => setMenuOpen(false)}} className="hover:text-white">{{}}</a>
            ))}}
          </div>
        )}}
      </nav>

      {{/* Hero */}}
      <section className="relative min-h-screen flex items-center justify-center px-6 pt-20 overflow-hidden">
        <div className="absolute inset-0 overflow-hidden pointer-events-none">
          <div className="absolute top-1/4 left-1/4 w-96 h-96 rounded-full bg-{colors['blob1']}/20 blur-3xl float" />
          <div className="absolute bottom-1/4 right-1/4 w-80 h-80 rounded-full bg-{colors['blob2']}/20 blur-3xl float" style={{{{animationDelay:'2s'}}}} />
        </div>
        <div className="relative text-center max-w-5xl">
          <span className="inline-block mb-6 px-4 py-1.5 rounded-full border border-white/20 bg-white/5 text-xs font-mono text-gray-400 uppercase tracking-widest glow">
            Premium · Trusted · {project_name}
          </span>
          <h1 className="text-5xl md:text-7xl lg:text-8xl font-black leading-none mb-6">
            <span className="bg-gradient-to-r from-white to-gray-400 bg-clip-text text-transparent block">
              Welcome to
            </span>
            <span className="bg-gradient-to-r from-{colors['primary']} to-{colors['accent']} bg-clip-text text-transparent block">
              {project_name}
            </span>
          </h1>
          <p className="text-xl text-gray-400 max-w-2xl mx-auto mb-10 leading-relaxed">
            {idea[:120] if len(idea) > 30 else 'A premium experience crafted with passion and precision.'}
          </p>
          <div className="flex flex-col sm:flex-row gap-4 justify-center">
            <a href="#contact" className="px-8 py-4 rounded-full bg-gradient-to-r from-{colors['primary']} to-{colors['accent']} font-semibold text-lg hover:scale-105 transition-transform shadow-xl">
              Get Started →
            </a>
            <a href="#services" className="px-8 py-4 rounded-full border border-white/20 bg-white/5 font-semibold text-lg hover:bg-white/10 transition-colors">
              Learn More
            </a>
          </div>
          <div className="mt-16 grid grid-cols-2 md:grid-cols-4 gap-6">
            {{[['12+','Years'],['500+','Clients'],['4.9★','Rating'],['100%','Satisfaction']].map(([v,l]) => (
              <div key={{l}} className="p-4 rounded-2xl bg-white/5 border border-white/10 hover:border-{colors['primary']}/50 transition-colors">
                <div className="text-2xl font-black text-white">{{v}}</div>
                <div className="text-sm text-gray-500 mt-1">{{l}}</div>
              </div>
            ))}}
          </div>
        </div>
      </section>

      {{/* Features */}}
      <section id="services" className="py-24 px-6">
        <div className="max-w-7xl mx-auto">
          <div className="text-center mb-16">
            <h2 className="text-4xl md:text-5xl font-black mb-4">Why Choose <span className="bg-gradient-to-r from-{colors['primary']} to-{colors['accent']} bg-clip-text text-transparent">{project_name}</span></h2>
            <p className="text-gray-400 text-lg max-w-2xl mx-auto">Everything you need, crafted to the highest standard.</p>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
            {{FEATURES.map((f) => (
              <div key={{f.title}} className="group p-8 rounded-3xl bg-white/[0.03] border border-white/[0.06] hover:border-{colors['primary']}/30 hover:bg-white/[0.06] transition-all duration-300 hover:-translate-y-1">
                <div className="w-12 h-12 rounded-2xl bg-gradient-to-br from-{colors['primary']} to-{colors['accent']} flex items-center justify-center mb-6">
                  <f.icon size={{20}} className="text-white" />
                </div>
                <h3 className="text-xl font-bold text-white mb-3">{{f.title}}</h3>
                <p className="text-gray-400 leading-relaxed">{{f.desc}}</p>
              </div>
            ))}}
          </div>
        </div>
      </section>

      {{/* Testimonials */}}
      <section className="py-24 px-6 bg-black/20">
        <div className="max-w-7xl mx-auto">
          <h2 className="text-4xl font-black text-center mb-16">What Our <span className="bg-gradient-to-r from-{colors['primary']} to-{colors['accent']} bg-clip-text text-transparent">Clients Say</span></h2>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
            {{TESTIMONIALS.map((t) => (
              <div key={{t.name}} className="p-8 rounded-3xl bg-white/[0.03] border border-white/[0.06]">
                <div className="flex mb-4">{{Array.from({{length:t.stars}}).map((_,i) => <span key={{i}} className="text-amber-400">★</span>)}}</div>
                <p className="text-gray-300 italic mb-6">"{{t.text}}"</p>
                <div className="flex items-center gap-3">
                  <span className="text-2xl">{{t.avatar}}</span>
                  <span className="font-semibold text-white">{{t.name}}</span>
                </div>
              </div>
            ))}}
          </div>
        </div>
      </section>

      {{/* Contact */}}
      <section id="contact" className="py-24 px-6">
        <div className="max-w-2xl mx-auto text-center">
          <h2 className="text-4xl font-black mb-4">Ready to <span className="bg-gradient-to-r from-{colors['primary']} to-{colors['accent']} bg-clip-text text-transparent">Get Started?</span></h2>
          <p className="text-gray-400 mb-10">Drop us your email and we'll be in touch within 24 hours.</p>
          {{!submitted ? (
            <form onSubmit={{(e) => {{ e.preventDefault(); setSubmitted(true); }}}} className="flex flex-col sm:flex-row gap-4 justify-center">
              <input
                type="email"
                value={{email}}
                onChange={{(e) => setEmail(e.target.value)}}
                placeholder="your@email.com"
                required
                className="flex-1 px-6 py-4 rounded-full bg-white/5 border border-white/20 text-white placeholder-gray-500 focus:outline-none focus:border-{colors['primary']}/50"
              />
              <button type="submit" className="px-8 py-4 rounded-full bg-gradient-to-r from-{colors['primary']} to-{colors['accent']} font-semibold hover:opacity-90 transition-opacity whitespace-nowrap">
                Contact Us →
              </button>
            </form>
          ) : (
            <div className="p-8 rounded-3xl bg-white/5 border border-{colors['primary']}/30">
              <div className="text-4xl mb-4">🎉</div>
              <h3 className="text-xl font-bold text-white mb-2">You're on the list!</h3>
              <p className="text-gray-400">We'll reach out to {{email}} within 24 hours.</p>
            </div>
          )}}
        </div>
      </section>

      {{/* Footer */}}
      <footer className="border-t border-white/10 py-12 px-6">
        <div className="max-w-7xl mx-auto flex flex-col md:flex-row justify-between items-center gap-6">
          <span className="text-xl font-black bg-gradient-to-r from-{colors['primary']} to-{colors['accent']} bg-clip-text text-transparent">{project_name}</span>
          <div className="flex gap-8 text-sm text-gray-500">
            <a href="#" className="hover:text-white transition-colors">Privacy</a>
            <a href="#" className="hover:text-white transition-colors">Terms</a>
            <a href="#contact" className="hover:text-white transition-colors">Contact</a>
          </div>
          <p className="text-gray-600 text-sm">© {{new Date().getFullYear()}} {project_name}. All rights reserved.</p>
        </div>
      </footer>
    </main>
  );
}}
"""

    def _derive_colors(self, idea: str) -> Dict[str, str]:
        """Derive a color scheme based on the project idea keywords."""
        idea_lower = idea.lower()

        if any(w in idea_lower for w in ["restaurant", "cafe", "food", "kitchen", "dining", "bistro", "eat"]):
            return {"primary": "amber-500", "accent": "orange-600", "bg_from": "#0d0805", "bg_via": "#1a0f06", "bg_to": "#0a0706", "blob1": "amber-600", "blob2": "orange-700"}
        elif any(w in idea_lower for w in ["gym", "fitness", "sport", "workout", "yoga", "health"]):
            return {"primary": "green-400", "accent": "emerald-500", "bg_from": "#040d07", "bg_via": "#061a0d", "bg_to": "#040a06", "blob1": "green-600", "blob2": "emerald-700"}
        elif any(w in idea_lower for w in ["saas", "software", "tech", "ai", "app", "dashboard", "platform"]):
            return {"primary": "blue-400", "accent": "cyan-500", "bg_from": "#040810", "bg_via": "#06101a", "bg_to": "#040812", "blob1": "blue-700", "blob2": "cyan-800"}
        elif any(w in idea_lower for w in ["luxury", "hotel", "premium", "spa", "resort", "exclusive"]):
            return {"primary": "yellow-400", "accent": "amber-300", "bg_from": "#0a0903", "bg_via": "#14110a", "bg_to": "#0a0900", "blob1": "yellow-700", "blob2": "amber-800"}
        elif any(w in idea_lower for w in ["portfolio", "creative", "agency", "design", "art", "studio"]):
            return {"primary": "violet-400", "accent": "pink-500", "bg_from": "#08040d", "bg_via": "#100818", "bg_to": "#080410", "blob1": "violet-700", "blob2": "pink-800"}
        elif any(w in idea_lower for w in ["shop", "store", "ecommerce", "fashion", "clothing", "retail"]):
            return {"primary": "rose-400", "accent": "pink-600", "bg_from": "#0d0408", "bg_via": "#1a0610", "bg_to": "#0d040a", "blob1": "rose-700", "blob2": "pink-900"}
        else:
            return {"primary": "purple-400", "accent": "indigo-500", "bg_from": "#06040d", "bg_via": "#0a0616", "bg_to": "#060410", "blob1": "purple-700", "blob2": "indigo-800"}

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
