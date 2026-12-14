"""
Heaven AI — Domain Spec Normalizer + last-resort structured page renderer.

`normalize_domain_spec()` turns a raw user prompt into a clean, domain-specific brief
(exact brand/institution name with corrected spelling, sections, stats, offerings,
location, palette). That spec is passed to Claude / Gemini so they can design a bespoke
page, and `render_structured_page()` can render it as an emergency fallback when the
LLM call fails. The renderer is NOT the primary page path.
"""
from __future__ import annotations
import json
import logging
import re
from typing import Any, Callable, Dict, List, Optional

logger = logging.getLogger("heaven.spec")


DOMAIN_SPEC_PROMPT = """You are a Prompt Normalizer and Domain Content Strategist for website generation.
Convert a raw user prompt into a precise, domain-specific JSON brief that a designer will build from.

STRICT RULES:
1. brand_name = the EXACT institution / business / person name the user gave, with obvious typos
   corrected and proper capitalisation (e.g. "heven public scool" -> "Heaven Public School").
   Never invent a different name. If no name was given, use the candidate name provided.
   Never copy instruction text ("Build a clean, responsive website...") into any field.
2. Identify the real domain (school, hospital, restaurant, law firm, gym, portfolio, ...) and write
   everything in that domain's vocabulary. NO generic SaaS wording such as "Structured Interfaces
   Built for Clarity", "Core capabilities", "Key Highlights", "Get Started", "Lorem ipsum".
3. location = only a place the user mentioned, else "". Do not invent addresses or phone numbers.
4. stats = 3-4 items that are either numbers the user supplied or factual, non-boastful domain facts
   (e.g. "Classes Nursery-XII", "Mon-Sat 8:00-14:00"). Never fabricate awards, years in business,
   client counts or ratings.
5. offerings = 4-6 concrete programs / products / services typical for this exact domain.
6. sections = the 5-7 page sections this domain needs, in order, each with a purpose.
7. accent_hex = one palette-defining colour that suits the domain (6-digit hex).
8. hero_headline: 4-9 words, specific to the domain, never starts with "Welcome to".

Respond ONLY in valid JSON — no markdown:
{
  "brand_name": "Exact Name",
  "name_corrected_from": "name as typed by the user, or empty if no correction was needed",
  "domain_type": "e.g. school",
  "tagline": "short domain-specific tagline",
  "audience": "who the site is for",
  "location": "",
  "tone": "e.g. warm, trustworthy, academic",
  "accent_hex": "#F59E0B",
  "palette_hint": "e.g. deep green + warm ivory + saffron",
  "sections": [{"id": "programs", "title": "Programs", "purpose": "what this section does"}],
  "stats": [{"value": "Nursery-XII", "label": "Classes offered"}],
  "offerings": [{"title": "Primary Wing", "desc": "one concrete sentence", "tag": "Classes I-V"}],
  "hero_headline": "...",
  "hero_subheadline": "1-2 concrete sentences",
  "primary_cta": "domain-specific action, e.g. Enquire About Admission",
  "secondary_cta": "domain-specific secondary action",
  "about_title": "...",
  "about_summary": "2-3 concrete sentences",
  "takeaways": ["3-4 short domain-specific points"],
  "contact_title": "...",
  "contact_subtitle": "..."
}"""

# Backwards-compatible alias for older imports.
NORMALIZER_PROMPT = DOMAIN_SPEC_PROMPT


def _clean_text(val: str, fallback: str) -> str:
    if not isinstance(val, str):
        return fallback
    cleaned = re.sub(r"\s+", " ", val).strip(" ,")
    if not cleaned or cleaned.lower().startswith("welcome to "):
        return fallback
    return cleaned


_COMMAND_PREFIX_RE = re.compile(
    r"^\s*(?:please\s+)?(?:build|make|create|design|generate|develop|code)\s+(?:me\s+)?(?:an?\s+|the\s+)?",
    re.IGNORECASE,
)


def _summarize_idea(idea: str, brand: str) -> str:
    """One plain sentence derived from the user's own words (emergency fallback only)."""
    text = _COMMAND_PREFIX_RE.sub("", (idea or "").strip())
    text = re.sub(r"\s+", " ", text).strip(" .,")
    if len(text) < 12:
        return f"The official website of {brand}."
    text = text[0].upper() + text[1:]
    return (text[:157] + "...") if len(text) > 160 else text + "."


def default_content(project_name: str, idea: str) -> Dict[str, Any]:
    """Emergency-fallback content. Only reached when no LLM spec is available."""
    clean_brand = _clean_text(project_name, "Heaven Project")
    return {
        "brand_name": clean_brand,
        "domain_type": "",
        "tagline": "",
        "audience": "",
        "location": "",
        "tone": "",
        "palette_hint": "",
        "sections": [],
        "stats": [],
        "offerings": [],
        "hero_headline": clean_brand,
        "hero_subheadline": _summarize_idea(idea, clean_brand),
        "primary_cta": "Contact Us",
        "secondary_cta": "Learn More",
        "accent_hex": "#F59E0B",
        "highlights": [
            {"title": "About", "desc": f"Find out more about {clean_brand}.", "tag": "Overview"},
            {"title": "Services", "desc": f"What {clean_brand} offers its visitors.", "tag": "Offerings"},
            {"title": "Contact", "desc": f"Send {clean_brand} a message using the form below.", "tag": "Reach out"},
        ],
        "highlights_subtitle": "",
        "about_title": f"About {clean_brand}",
        "about_summary": _summarize_idea(idea, clean_brand),
        "takeaways": [
            "Clear navigation with a mobile menu and smooth section anchors",
            "Responsive layout for phones, tablets and desktops",
            "Contact form with instant validation and confirmation",
        ],
        "contact_title": f"Contact {clean_brand}",
        "contact_subtitle": "Send a note with your name, email, and details.",
    }


def render_structured_page(c: Dict[str, Any]) -> str:
    brand = _clean_text(c.get("brand_name", ""), "Heaven Project").replace("'", "\\'")
    headline = _clean_text(c.get("hero_headline", ""), brand).replace("'", "\\'")
    subheadline = _clean_text(c.get("hero_subheadline", ""), "").replace("'", "\\'")
    primary_cta = _clean_text(c.get("primary_cta", ""), "Contact Us").replace("'", "\\'")
    secondary_cta = _clean_text(c.get("secondary_cta", ""), "Learn More").replace("'", "\\'")
    accent = c.get("accent_hex", "#F59E0B")
    if not isinstance(accent, str) or not re.match(r"^#[0-9A-Fa-f]{6}$", accent):
        accent = "#F59E0B"

    highlights_list = c.get("highlights") or c.get("offerings") or []
    highlights_json = json.dumps(highlights_list[:6])
    highlights_title = _clean_text(c.get("highlights_title", ""), "What We Offer").replace("'", "\\'")
    highlights_subtitle = _clean_text(c.get("highlights_subtitle", ""), "").replace("'", "\\'")
    takeaways_json = json.dumps(c.get("takeaways", [])[:4])
    about_title = _clean_text(c.get("about_title", ""), "About").replace("'", "\\'")
    about_summary = _clean_text(c.get("about_summary", ""), "").replace("'", "\\'")
    contact_title = _clean_text(c.get("contact_title", ""), "Contact & Inquiry").replace("'", "\\'")
    contact_subtitle = _clean_text(c.get("contact_subtitle", ""), "").replace("'", "\\'")

    return f"""'use client';

import {{ FormEvent, useState }} from 'react';
import {{ Menu, X, CheckCircle2, ArrowRight }} from 'lucide-react';

const HIGHLIGHTS = {highlights_json};
const TAKEAWAYS = {takeaways_json};

export default function Home() {{
  const [menuOpen, setMenuOpen] = useState(false);
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [message, setMessage] = useState('');
  const [errorMsg, setErrorMsg] = useState('');
  const [submitted, setSubmitted] = useState(false);

  const handleSubmit = (e: FormEvent) => {{
    e.preventDefault();
    if (!name.trim() || !email.includes('@') || !message.trim()) {{
      setErrorMsg('Please enter your name, a valid email address, and a message.');
      return;
    }}
    setErrorMsg('');
    setSubmitted(true);
  }};

  return (
    <div className="min-h-screen overflow-x-hidden bg-slate-950 text-slate-100">
      {{/* 1. Top Navigation Bar */}}
      <header className="sticky top-0 z-50 backdrop-blur-md bg-slate-950/90 border-b border-slate-800">
        <div className="max-w-6xl mx-auto px-4 sm:px-6 h-16 flex items-center justify-between">
          <a href="#" className="text-lg font-bold tracking-tight text-white">
            {brand}
          </a>
          <nav className="hidden md:flex items-center gap-7 text-sm text-slate-300">
            <a href="#about" className="hover:text-white transition-colors">About</a>
            <a href="#highlights" className="hover:text-white transition-colors">Highlights</a>
            <a href="#contact" className="hover:text-white transition-colors">Contact</a>
          </nav>
          <button
            type="button"
            onClick={{() => setMenuOpen(!menuOpen)}}
            aria-label="Toggle navigation menu"
            className="md:hidden p-2 rounded-lg text-slate-200 hover:bg-slate-800 transition-colors"
          >
            {{menuOpen ? <X className="w-5 h-5" /> : <Menu className="w-5 h-5" />}}
          </button>
        </div>
        {{menuOpen && (
          <div className="md:hidden px-4 pb-4 pt-2 flex flex-col gap-3 text-sm text-slate-300 bg-slate-950 border-b border-slate-800">
            <a href="#about" onClick={{() => setMenuOpen(false)}} className="py-1 hover:text-white">About</a>
            <a href="#highlights" onClick={{() => setMenuOpen(false)}} className="py-1 hover:text-white">Highlights</a>
            <a href="#contact" onClick={{() => setMenuOpen(false)}} className="py-1 hover:text-white">Contact</a>
          </div>
        )}}
      </header>

      <main>
        {{/* 2. Hero Section */}}
        <section className="py-20 sm:py-28 px-4 sm:px-6 border-b border-slate-900">
          <div className="max-w-4xl mx-auto text-center">
            <h1 className="text-4xl sm:text-6xl font-extrabold tracking-tight text-white leading-tight mb-6">
              {headline}
            </h1>
            <p className="text-base sm:text-xl text-slate-300 max-w-2xl mx-auto leading-relaxed mb-10">
              {subheadline}
            </p>
            <div className="flex flex-wrap items-center justify-center gap-4">
              <a
                href="#contact"
                style={{{{ backgroundColor: '{accent}' }}}}
                className="inline-flex items-center gap-2 px-6 py-3 rounded-lg font-semibold text-slate-950 hover:opacity-90 transition-opacity"
              >
                {primary_cta} <ArrowRight className="w-4 h-4" />
              </a>
              <a
                href="#highlights"
                className="inline-flex items-center px-6 py-3 rounded-lg font-semibold text-slate-100 border border-slate-700 hover:bg-slate-900 transition-colors"
              >
                {secondary_cta}
              </a>
            </div>
          </div>
        </section>

        {{/* 3. 3-Card Highlights Grid */}}
        <section id="highlights" className="py-20 px-4 sm:px-6">
          <div className="max-w-6xl mx-auto">
            <div className="mb-12">
              <h2 className="text-2xl sm:text-4xl font-bold text-white mb-2">{highlights_title}</h2>
              <p className="text-slate-400">{highlights_subtitle}</p>
            </div>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
              {{HIGHLIGHTS.map((item: any, idx: number) => (
                <article
                  key={{idx}}
                  className="rounded-2xl bg-slate-900/80 border border-slate-800 p-6 hover:border-slate-600 hover:-translate-y-1 transition-all duration-200"
                >
                  <span
                    style={{{{ color: '{accent}' }}}}
                    className="inline-block text-xs font-semibold uppercase tracking-wider mb-3"
                  >
                    {{item.tag || 'Highlight'}}
                  </span>
                  <h3 className="text-xl font-bold text-white mb-2">{{item.title}}</h3>
                  <p className="text-sm text-slate-300 leading-relaxed">{{item.desc}}</p>
                </article>
              ))}}
            </div>
          </div>
        </section>

        {{/* 4. About / How It Works */}}
        <section id="about" className="py-20 px-4 sm:px-6 bg-slate-900/40 border-y border-slate-900">
          <div className="max-w-5xl mx-auto grid grid-cols-1 md:grid-cols-2 gap-10 items-start">
            <div>
              <h2 className="text-2xl sm:text-3xl font-bold text-white mb-4">{about_title}</h2>
              <p className="text-slate-300 leading-relaxed">{about_summary}</p>
            </div>
            <ul className="space-y-3">
              {{TAKEAWAYS.map((point: string, i: number) => (
                <li key={{i}} className="flex items-start gap-3 text-sm text-slate-200 bg-slate-900/90 border border-slate-800 rounded-xl p-4">
                  <CheckCircle2 style={{{{ color: '{accent}' }}}} className="w-5 h-5 shrink-0 mt-0.5" />
                  <span>{{point}}</span>
                </li>
              ))}}
            </ul>
          </div>
        </section>

        {{/* 5. Contact / Inquiry Form */}}
        <section id="contact" className="py-20 px-4 sm:px-6">
          <div className="max-w-2xl mx-auto rounded-2xl bg-slate-900/80 border border-slate-800 p-6 sm:p-8">
            <h2 className="text-2xl sm:text-3xl font-bold text-white mb-2">{contact_title}</h2>
            <p className="text-sm text-slate-400 mb-6">{contact_subtitle}</p>
            {{submitted ? (
              <div className="rounded-xl bg-emerald-950/60 border border-emerald-700/60 p-6 text-emerald-200">
                <p className="font-semibold mb-1">Inquiry received</p>
                <p className="text-sm text-emerald-300/90">Thanks {{name}} — your message has been recorded.</p>
                <button
                  type="button"
                  onClick={{() => {{ setSubmitted(false); setName(''); setEmail(''); setMessage(''); }}}}
                  className="mt-4 text-xs underline text-emerald-200"
                >
                  Send another message
                </button>
              </div>
            ) : (
              <form onSubmit={{handleSubmit}} noValidate className="space-y-4">
                {{errorMsg && (
                  <p className="text-sm text-rose-300 bg-rose-950/50 border border-rose-800/60 rounded-lg px-4 py-2.5">
                    {{errorMsg}}
                  </p>
                )}}
                <div>
                  <label className="block text-sm text-slate-300 mb-1.5">Name</label>
                  <input
                    type="text"
                    value={{name}}
                    onChange={{(e) => setName(e.target.value)}}
                    placeholder="Your name"
                    className="w-full rounded-lg bg-slate-950 border border-slate-700 px-4 py-2.5 text-white placeholder-slate-500 focus:outline-none focus:border-slate-400"
                  />
                </div>
                <div>
                  <label className="block text-sm text-slate-300 mb-1.5">Email</label>
                  <input
                    type="email"
                    value={{email}}
                    onChange={{(e) => setEmail(e.target.value)}}
                    placeholder="you@example.com"
                    className="w-full rounded-lg bg-slate-950 border border-slate-700 px-4 py-2.5 text-white placeholder-slate-500 focus:outline-none focus:border-slate-400"
                  />
                </div>
                <div>
                  <label className="block text-sm text-slate-300 mb-1.5">Message</label>
                  <textarea
                    rows={{4}}
                    value={{message}}
                    onChange={{(e) => setMessage(e.target.value)}}
                    placeholder="How can we help?"
                    className="w-full rounded-lg bg-slate-950 border border-slate-700 px-4 py-2.5 text-white placeholder-slate-500 focus:outline-none focus:border-slate-400"
                  />
                </div>
                <button
                  type="submit"
                  style={{{{ backgroundColor: '{accent}' }}}}
                  className="w-full py-3 rounded-lg font-semibold text-slate-950 hover:opacity-90 transition-opacity"
                >
                  Submit Inquiry
                </button>
              </form>
            )}}
          </div>
        </section>
      </main>

      {{/* 6. Compact Footer */}}
      <footer className="border-t border-slate-800 py-8 px-4 sm:px-6 text-sm text-slate-400">
        <div className="max-w-6xl mx-auto flex flex-col sm:flex-row items-center justify-between gap-4">
          <p>© 2026 {brand}. All rights reserved.</p>
          <div className="flex items-center gap-6">
            <a href="#about" className="hover:text-white transition-colors">About</a>
            <a href="#highlights" className="hover:text-white transition-colors">Highlights</a>
            <a href="#contact" className="hover:text-white transition-colors">Contact</a>
          </div>
        </div>
      </footer>
    </div>
  );
}}
"""


_HEX_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")


def _as_list_of_dicts(val: Any, limit: int) -> List[Dict[str, Any]]:
    if not isinstance(val, list):
        return []
    return [x for x in val if isinstance(x, dict)][:limit]


def normalize_domain_spec(
    raw_idea: str,
    project_name: str,
    project_type: str = "business",
    features: Optional[List[str]] = None,
    llm_call: Optional[Callable[..., Any]] = None,
) -> Dict[str, Any]:
    """Turn a raw prompt into a validated, domain-specific spec dict.

    Always returns a usable dict. The LLM (if given) overrides the defaults field by
    field; malformed fields are ignored rather than trusted. The result carries
    `_source` ("llm" or "default") and `_error` (reason when the LLM step failed).
    """
    spec = default_content(project_name, raw_idea)
    spec["domain_type"] = project_type if project_type and project_type != "business" else ""
    spec["_source"] = "default"
    llm_set_highlights = False
    if llm_call:
        feat_line = "; ".join(features[:8]) if features else ""
        try:
            normalized = llm_call(
                DOMAIN_SPEC_PROMPT,
                f"Raw prompt: {raw_idea}\nCandidate name: {project_name}\n"
                f"Detected type: {project_type}\nPlanned features: {feat_line}",
                None,
            )
            if not isinstance(normalized, dict):
                raise ValueError(f"normalizer returned {type(normalized).__name__}, expected dict")
            for key, val in normalized.items():
                if val is None or val == "":
                    continue
                if key in ("sections", "stats", "offerings", "highlights"):
                    items = _as_list_of_dicts(val, 8)
                    if items:
                        spec[key] = items
                        llm_set_highlights = llm_set_highlights or key == "highlights"
                elif key == "takeaways":
                    if isinstance(val, list) and all(isinstance(t, str) for t in val) and val:
                        spec[key] = val[:5]
                elif key == "accent_hex":
                    if isinstance(val, str) and _HEX_RE.match(val):
                        spec[key] = val
                elif isinstance(val, str):
                    spec[key] = val.strip()
            spec["_source"] = "llm"
        except Exception as exc:  # noqa: BLE001 - spec must never break the build
            spec["_error"] = f"{type(exc).__name__}: {exc}"
            logger.warning("normalize_domain_spec: LLM normalization failed (%s); using defaults", spec["_error"])

    spec["brand_name"] = _clean_text(spec.get("brand_name", ""), _clean_text(project_name, "Heaven Project"))
    if spec.get("offerings") and not llm_set_highlights:
        spec["highlights"] = [
            {"title": o.get("title", ""), "desc": o.get("desc", ""), "tag": o.get("tag", "")}
            for o in spec["offerings"][:6]
        ]
    return spec


def build_dynamic_page(
    project_type: str,
    project_name: str,
    raw_idea: str,
    llm_call: Any = None,
) -> str:
    """Render the structured emergency-fallback page. Not used as the primary page path."""
    spec = normalize_domain_spec(raw_idea, project_name, project_type, llm_call=llm_call)
    return render_structured_page(spec)
