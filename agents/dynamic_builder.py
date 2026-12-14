"""
Heaven AI — Dynamic Page Builder with Prompt Normalizer
Normalizes raw prompts into clean structured briefs and renders high-contrast TSX.
"""
from __future__ import annotations
import json
import re
from typing import Any, Dict


NORMALIZER_PROMPT = """You are a Prompt Normalizer and Content Strategist for web generation.
Convert a raw user prompt into a clean, structured JSON brief.

STRICT RULES:
1. Never copy raw technical prompt instructions (like "Build a clean, responsive single-page website...") as the brand_name or headline.
2. Never start hero_headline with "Welcome to" and never include trailing commas.
3. Keep hero_headline punchy (4-8 words) and hero_subheadline to 1-2 clear sentences.
4. Provide 3 high-value cards/highlights tailored to the actual subject (no fake stats like "12+ Years" or fake client names).
5. Use high-contrast dark text (text-slate-950) on bright accent buttons so text is always readable.

Respond ONLY in valid JSON — no markdown:
{
  "brand_name": "Clean Brand or Entity Name",
  "hero_headline": "Clear Value-Driven Headline",
  "hero_subheadline": "Concise 1-2 sentence overview tailored to the request.",
  "primary_cta": "Get Started",
  "secondary_cta": "Explore Highlights",
  "accent_hex": "#F59E0B",
  "highlights": [
    {"title": "Highlight One", "desc": "Concrete benefit or capability.", "tag": "Core"},
    {"title": "Highlight Two", "desc": "Concrete benefit or capability.", "tag": "Design"},
    {"title": "Highlight Three", "desc": "Concrete benefit or capability.", "tag": "Reliability"}
  ],
  "about_title": "How It Works",
  "about_summary": "Clear explanation of the structure and workflow.",
  "takeaways": [
    "Responsive layout across mobile, tablet, and desktop with zero horizontal overflow",
    "Semantic structure with clear visual hierarchy and accessible contrast",
    "Interactive inquiry workflow with immediate client-side validation"
  ],
  "contact_title": "Send an Inquiry",
  "contact_subtitle": "Share your details and requirements below."
}"""


def _clean_text(val: str, fallback: str) -> str:
    if not isinstance(val, str):
        return fallback
    cleaned = re.sub(r"\s+", " ", val).strip(" ,")
    if not cleaned or cleaned.lower().startswith("welcome to "):
        return fallback
    return cleaned


def default_content(project_name: str, idea: str) -> Dict[str, Any]:
    clean_brand = _clean_text(project_name, "Aether Studio")
    return {
        "brand_name": clean_brand,
        "hero_headline": "Structured Interfaces Built for Clarity",
        "hero_subheadline": "Responsive layouts, clear hierarchy, and interactive workflows designed for every screen size.",
        "primary_cta": "Get Started",
        "secondary_cta": "Learn More",
        "accent_hex": "#F59E0B",
        "highlights": [
            {
                "title": "Responsive Layout",
                "desc": "Adapts cleanly across mobile, tablet, and desktop viewports with zero horizontal overflow.",
                "tag": "Layout",
            },
            {
                "title": "Clear Visual Hierarchy",
                "desc": "Balanced typography, spacing, and high-contrast surfaces keep key actions easy to scan.",
                "tag": "UI/UX",
            },
            {
                "title": "Interactive Workflows",
                "desc": "Mobile navigation toggles, smooth anchor scrolling, and validated forms ready out of the box.",
                "tag": "Interactive",
            },
        ],
        "about_title": "How It Works",
        "about_summary": f"{clean_brand} organizes information into focused sections so visitors can explore highlights and reach out without friction.",
        "takeaways": [
            "Clean navigation with mobile drawer toggle and smooth section anchors",
            "Three-column highlight grid with subtle hover transitions and crisp spacing",
            "Client-validated contact form with instant confirmation feedback",
        ],
        "contact_title": "Contact & Inquiry",
        "contact_subtitle": "Send a note with your name, email, and project details.",
    }


def render_structured_page(c: Dict[str, Any]) -> str:
    brand = _clean_text(c.get("brand_name", ""), "Aether Studio").replace("'", "\\'")
    headline = _clean_text(c.get("hero_headline", ""), "Structured Interfaces Built for Clarity").replace("'", "\\'")
    subheadline = _clean_text(
        c.get("hero_subheadline", ""),
        "Responsive layouts, clear hierarchy, and interactive workflows designed for every screen size.",
    ).replace("'", "\\'")
    primary_cta = _clean_text(c.get("primary_cta", ""), "Get Started").replace("'", "\\'")
    secondary_cta = _clean_text(c.get("secondary_cta", ""), "Learn More").replace("'", "\\'")
    accent = c.get("accent_hex", "#F59E0B")
    if not isinstance(accent, str) or not re.match(r"^#[0-9A-Fa-f]{6}$", accent):
        accent = "#F59E0B"

    highlights_json = json.dumps(c.get("highlights", [])[:3])
    takeaways_json = json.dumps(c.get("takeaways", [])[:4])
    about_title = _clean_text(c.get("about_title", ""), "How It Works").replace("'", "\\'")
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
              <h2 className="text-2xl sm:text-4xl font-bold text-white mb-2">Key Highlights</h2>
              <p className="text-slate-400">Core capabilities structured for speed, clarity, and responsiveness.</p>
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


def build_dynamic_page(
    project_type: str,
    project_name: str,
    raw_idea: str,
    llm_call: Any = None,
) -> str:
    content = default_content(project_name, raw_idea)
    if llm_call:
        try:
            normalized = llm_call(
                NORMALIZER_PROMPT,
                f"Raw prompt: {raw_idea}\nCandidate name: {project_name}\nDetected type: {project_type}",
                default_content(project_name, raw_idea),
            )
            if isinstance(normalized, dict):
                content.update({k: v for k, v in normalized.items() if v is not None})
        except Exception:
            content = default_content(project_name, raw_idea)

    content["brand_name"] = _clean_text(content.get("brand_name", ""), _clean_text(project_name, "Aether Studio"))
    return render_structured_page(content)