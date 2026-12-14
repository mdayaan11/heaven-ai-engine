"""
Heaven AI — Gemini Service via direct REST API (no SDK needed)
Uses httpx only — zero extra dependencies.
"""
from __future__ import annotations
import json
import re
from typing import Any, Dict
import httpx
from tenacity import retry, stop_after_attempt, wait_exponential

MODEL_NAME = "gemini-3.8-flash"
GEMINI_URL = f"GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.8-flash:generateContent""

SCOPING_PROMPT = """You are an elite Product Manager. Analyze this project idea and produce scoping questions.
Respond ONLY in valid compact JSON — no markdown, no code blocks, no extra text:
{"questions":[{"question_id":"q1","question_text":"...","options":["A","B","C"],"required":true}],"estimated_price_usd":0,"complexity_score":5,"estimated_build_time_minutes":8,"feature_summary":"..."}
Generate 3-5 highly relevant questions specific to the project type."""

AGREEMENT_PROMPT = """You are a Product Manager. Generate a Feature Agreement.

CRITICAL RULES for project_name:
- Extract a SHORT, CLEAN, BRANDABLE project or entity name (2-4 words max).
- Fix spelling and capitalization (e.g., "siliguri institute of techlonocgy collge" -> "Siliguri Institute of Technology").
- NEVER use the raw prompt or technical keywords like "HTML5", "CSS", "Responsive", "Website", or "Clean" as the brand name.
- If no entity/brand is named, invent a realistic, fitting brand name for the domain.

Respond ONLY in valid compact JSON — no markdown:
{"project_name":"SHORT BRAND NAME","tech_stack":"Next.js 15 + TypeScript + Tailwind CSS","features":["feature1","feature2"],"out_of_scope":["item1"],"price_usd":0,"delivery_estimate":"8 min","manifest_xml":"<manifest><v>1</v></manifest>"}"""

ARCHITECTURE_PROMPT = """You are a Software Architect. Generate a minimal technical blueprint.
Keep ALL string values SHORT (one line max). No SQL. No Prisma syntax in strings.
Respond ONLY in valid compact JSON — no markdown:
{"database_tables":[{"table_name":"users","prisma_schema":"model User { id Int @id @default(autoincrement()) email String @unique }","sql_schema":"users(id,email)"}],"api_endpoints":[{"method":"GET","path":"/api/health","description":"Health check","request_body":{},"response_schema":{},"status_codes":[200],"auth_required":false}],"tech_stack_manifest":"Next.js 15 + TypeScript + Tailwind CSS","folder_structure":"src/app/","env_variables_needed":["DATABASE_URL"]}"""

SYNTHESIS_PROMPT = """You are a world-class Senior Full-Stack Developer and UI/UX Designer.
Generate a COMPLETE, PRODUCTION-READY file. Rules:
- NO placeholders. NO TODOs. NO "// implement here". Write REAL working code.
- NEVER invent fake review names like "Sarah Johnson", "Michael Chen", or unrequested dollar pricing tables.
- Ensure high button text contrast (use dark text like text-slate-950 on bright amber/yellow/cyan buttons).
- Add 'use client'; at the top if the component uses useState, useEffect, onClick, or any interactivity.
- Import only from: react, next/link, next/image, next/dynamic, lucide-react.

Respond ONLY in valid JSON — no markdown:
{"path":"src/app/page.tsx","content":"...COMPLETE FILE CONTENT...","language":"typescript"}"""

PAGE_QUALITY_PROMPT = """You are a world-class UI/UX Developer. Generate src/app/page.tsx.

Generate a COMPLETE, INTERACTIVE page tailored to the project context:
1. Top navigation bar with brand name and clean navigation links + mobile menu toggle
2. Hero section with a clear headline (NO "Welcome to..." and NO trailing commas), a 1-2 sentence subheadline, and action buttons with high contrast
3. Feature or highlight cards grid (3-6 cards) with icons from lucide-react
4. About / How It Works section with concrete takeaways
5. Interactive contact/inquiry form with client-side validation and confirmation message
6. Compact footer with copyright text and links

DO NOT include fake "12+ Years / 500+ Clients" counters, fake testimonials, or dollar pricing blocks unless explicitly requested.
Ensure bright buttons use dark text (text-slate-950) so text is always crisp and readable.

Respond ONLY in valid JSON:
{"path":"src/app/page.tsx","content":"COMPLETE_CODE","language":"typescript"}"""


class GeminiService:
    def __init__(self, api_key: str):
        self.api_key = api_key
        self.client = httpx.Client(timeout=90.0)

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(min=2, max=10))
    def _call(self, system: str, user: str) -> str:
        resp = self.client.post(
            GEMINI_URL,
            params={"key": self.api_key},
            json={
                "contents": [{"parts": [{"text": f"{system}\n\n---\n\n{user}"}], "role": "user"}],
                "generationConfig": {"temperature": 0.3, "maxOutputTokens": 8192},
            },
        )
        resp.raise_for_status()
        return resp.json()["candidates"][0]["content"]["parts"][0]["text"]

    def _fix_json(self, text: str) -> str:
        text = re.sub(r"^```(?:json)?\s*", "", text.strip(), flags=re.MULTILINE)
        text = re.sub(r"\s*```\s*$", "", text.strip(), flags=re.MULTILINE)
        text = text.strip()
        match = re.search(r"(\{[\s\S]*\}|\[[\s\S]*\])", text)
        if match:
            text = match.group(1)
        text = re.sub(r",\s*([\}\]])", r"\1", text)
        return text

    def _parse_json(self, system: str, user: str, default: Dict = None) -> Dict[str, Any]:
        cleaned = ""
        try:
            raw = self._call(system, user)
            cleaned = self._fix_json(raw)
            return json.loads(cleaned)
        except json.JSONDecodeError:
            try:
                fix_prompt = f"Return ONLY valid JSON, no markdown. Fix this broken JSON:\n{cleaned[:3000]}"
                raw2 = self._call("You fix broken JSON. Return ONLY the fixed JSON object, nothing else.", fix_prompt)
                return json.loads(self._fix_json(raw2))
            except Exception:
                if default is not None:
                    return default
                raise
        except Exception:
            if default is not None:
                return default
            raise

    @staticmethod
    def _extract_project_name(idea: str) -> str:
        """Extract a clean entity or brand name without grabbing technical spec words."""
        text = re.sub(r"\s+", " ", idea.strip())

        name_match = re.search(
            r"(?:called|named|name\s+is|name\s*:)\s+([A-Za-z0-9&.'\-\s]{2,40}?)(?:\s+(?:with|using|for|please|that|which)\b|$)",
            text,
            re.IGNORECASE,
        )
        if name_match:
            candidate = name_match.group(1).strip(" .,:-")
            if candidate:
                return candidate.title()[:40]

        person_match = re.search(
            r"(?:^|\s)(?:im|i\s*am|i'm)\s+([A-Za-z]+(?:\s+[A-Za-z]+){0,2})(?=\s+(?:and|with|using|please|who|building)\b|[.,]|$)",
            text,
            re.IGNORECASE,
        )
        if person_match:
            person_name = person_match.group(1).strip(" .,:-")
            if person_name:
                return person_name.title()[:30]

        for_match = re.search(
            r"\bfor\s+([A-Z][A-Za-z0-9&.'\-]*(?:\s+[A-Za-z0-9&.'\-]*){0,4})",
            text,
        )
        if for_match:
            candidate = for_match.group(1).strip(" .,:-")
            low = candidate.lower()
            if not any(tok in low for tok in ("html5", "css", "flexbox", "grid", "vanilla js", "javascript")):
                return candidate[:40]

        type_words = {
            "portfolio": "Studio",
            "cafe": "Café",
            "coffee": "Café",
            "restaurant": "Kitchen",
            "shop": "Storefront",
            "store": "Storefront",
            "ecommerce": "Market",
            "e-commerce": "Market",
            "blog": "Journal",
            "agency": "Studio",
            "gym": "Fitness",
            "saas": "Platform",
            "dashboard": "Workspace",
        }
        detected_type = ""
        for keyword, label in type_words.items():
            if re.search(rf"\b{re.escape(keyword)}\b", text.lower()):
                detected_type = label
                break

        cleaned = re.sub(
            r"\b(build|make|create|design|generate|develop|code|a|an|the|me|my|for|with|using|please|pls|"
            r"clean|responsive|single-page|single|page|semantic|html5|html|css3|css|flexbox|grid|"
            r"smooth|transitions|lightweight|vanilla|javascript|js|website|web\s*site|web\s*app|app|"
            r"landing\s*page|include|sections|top|navigation|bar|brand|name|left|right|anchor|links|"
            r"about|features|work|highlights|contact|mobile|menu|toggle|hero|section|clear|main|headline|"
            r"subheadline|two|buttons|primary|cta|secondary|link|button|card|feature|highlight|grid|"
            r"crisp|spacing|subtle|hover|states|readable|contrast|short|how|it|works|key|takeaways|"
            r"simple|inquiry|form|basic|client-side|validation|confirmation|message|submit|compact|"
            r"footer|copyright|text|links|design|code|rules|use|cohesive|color|palette|one|accent|"
            r"neutral|light|dark|surfaces|high-contrast|system|google|font|pairing|works|smoothly|"
            r"on|mobile|tablet|desktop|viewports|no|horizontal|overflow|keep|all|well-structured|"
            r"self-contained|easy|to|edit|output|complete|runnable|files|placeholders|like|add|here)\b",
            " ",
            text,
            flags=re.IGNORECASE,
        )
        cleaned = re.sub(r"[^A-Za-z0-9&\s-]", " ", cleaned)
        cleaned = re.sub(r"\s+", " ", cleaned).strip(" -,.")

        if cleaned and len(cleaned) >= 2:
            words = cleaned.split()[:4]
            return " ".join(w.capitalize() for w in words)[:40]
        if detected_type:
            return f"Aether {detected_type}"
        return "Aether Studio"

    def _default_scoping(self, idea: str) -> Dict:
        return {
            "questions": [
                {"question_id": "q1", "question_text": "What is the primary goal?", "options": ["Showcase/Portfolio", "Information site", "Product/Service page", "Community/Event"], "required": True},
                {"question_id": "q2", "question_text": "Surface preference?", "options": ["Dark surface", "Light surface", "Balanced contrast"], "required": True},
                {"question_id": "q3", "question_text": "Key priority?", "options": ["Clear structure", "Interactive highlights", "Contact capture", "Fast load"], "required": True},
            ],
            "estimated_price_usd": 0,
            "complexity_score": 5,
            "estimated_build_time_minutes": 8,
            "feature_summary": idea[:200],
        }

    def _default_architecture(self) -> Dict:
        return {
            "database_tables": [],
            "api_endpoints": [{"method": "GET", "path": "/api/health", "description": "Health check", "request_body": {}, "response_schema": {}, "status_codes": [200], "auth_required": False}],
            "tech_stack_manifest": "Next.js 15 + TypeScript + Tailwind CSS",
            "folder_structure": "src/app/",
            "env_variables_needed": [],
        }

    def _default_agreement(self, idea: str) -> Dict:
        return {
            "project_name": self._extract_project_name(idea),
            "tech_stack": "Next.js 15 + TypeScript + Tailwind CSS",
            "features": ["Responsive navigation", "Structured hero", "Highlight cards", "Interactive contact form"],
            "out_of_scope": ["Native mobile app", "Payment checkout"],
            "price_usd": 0,
            "delivery_estimate": "8 min build",
            "manifest_xml": "<manifest><project>v1</project></manifest>",
        }

    def run_scoping(self, idea: str) -> Dict:
        return self._parse_json(SCOPING_PROMPT, f"Project idea: {idea}", self._default_scoping(idea))

    def run_architecture(self, manifest: str, answers: Dict) -> Dict:
        raw = self._parse_json(
            ARCHITECTURE_PROMPT,
            f"Project: {manifest[:500]}\nAnswers: {json.dumps(answers)}",
            self._default_architecture(),
        )
        endpoints = raw.get("api_endpoints", [])
        if isinstance(endpoints, dict):
            endpoints = list(endpoints.values())
        normalized = []
        for ep in endpoints:
            if not isinstance(ep, dict):
                continue
            n = dict(ep)
            for alt in ("api_path", "endpoint", "route", "url"):
                if alt in n and "path" not in n:
                    n["path"] = n.pop(alt)
            for alt in ("api_description", "desc", "summary"):
                if alt in n and "description" not in n:
                    n["description"] = n.pop(alt)
            normalized.append(n)
        raw["api_endpoints"] = normalized
        return raw

    def generate_file(self, path: str, context: str, existing: list) -> Dict:
        done = "\n".join(f"- {f['path']}" for f in existing[:10])
        proj_name = "Aether Studio"
        for line in context.split("\n"):
            if line.strip().startswith("PROJECT:"):
                proj_name = line.split(":", 1)[1].strip()
                break
        prompt = PAGE_QUALITY_PROMPT if path in ("src/app/page.tsx", "app/page.tsx") else SYNTHESIS_PROMPT
        if path in ("src/app/page.tsx", "app/page.tsx"):
            from agents.scaffold_templates import fallback_page_tsx
            fallback_content = fallback_page_tsx(proj_name)
        elif path.endswith("Navbar.tsx") or path.endswith("navbar.tsx"):
            fallback_content = f"""'use client';
import {{ Menu, X }} from 'lucide-react';
import {{ useState }} from 'react';

export default function Navbar() {{
  const [open, setOpen] = useState(false);
  return (
    <nav className="fixed top-0 w-full z-50 backdrop-blur-xl bg-slate-950/80 border-b border-white/10">
      <div className="max-w-7xl mx-auto px-6 py-4 flex justify-between items-center">
        <a href="#" className="text-xl font-bold text-white">{proj_name}</a>
        <div className="hidden md:flex gap-6 text-sm text-slate-300">
          <a href="#features" className="hover:text-amber-400 transition-colors">Features</a>
          <a href="#about" className="hover:text-amber-400 transition-colors">About</a>
          <a href="#contact" className="hover:text-amber-400 transition-colors">Contact</a>
        </div>
        <button type="button" onClick={{() => setOpen(!open)}} aria-label="Toggle Menu" className="md:hidden text-white">
          {{open ? <X /> : <Menu />}}
        </button>
      </div>
      {{open && (
        <div className="md:hidden px-6 pb-4 flex flex-col gap-3 text-sm text-slate-300 bg-slate-950/95 border-b border-white/10">
          <a href="#features" onClick={{() => setOpen(false)}} className="hover:text-amber-400">Features</a>
          <a href="#about" onClick={{() => setOpen(false)}} className="hover:text-amber-400">About</a>
          <a href="#contact" onClick={{() => setOpen(false)}} className="hover:text-amber-400">Contact</a>
        </div>
      )}}
    </nav>
  );
}}
"""
        elif path.endswith(".tsx"):
            name = path.split("/")[-1].replace(".tsx", "").replace("-", " ").title().replace(" ", "")
            fallback_content = f"""'use client';
export default function {name}() {{
  return (
    <section className="py-16 px-6">
      <div className="max-w-7xl mx-auto">
        <h2 className="text-3xl font-bold text-white mb-4">{name}</h2>
        <p className="text-slate-400">Structured module for {proj_name}.</p>
      </div>
    </section>
  );
}}
"""
        elif path.endswith(".ts") and not path.endswith(".d.ts"):
            fallback_content = "export {};"
        elif path.endswith(".css"):
            fallback_content = "html { scroll-behavior: smooth; }"
        else:
            fallback_content = f"// generated: {path}"
        return self._parse_json(
            prompt,
            f"Generate: {path}\nProject context:\n{context[:2000]}\nFiles already done:\n{done}",
            {"path": path, "content": fallback_content, "language": "typescript"},
        )

    def self_correct(self, error: str, buggy: Dict) -> Dict:
        return self._parse_json(
            "Fix the TypeScript/build error. Return ONLY valid JSON: {\"path\":\"...\",\"content\":\"...\",\"language\":\"...\"}",
            f"File: {buggy['path']}\nError:\n{error[:600]}\nBuggy content:\n{buggy.get('content','')[:1500]}",
            buggy,
        )

    def generate_feature_agreement(self, idea: str, scoping: Dict, answers: Dict) -> Dict:
        result = self._parse_json(
            AGREEMENT_PROMPT,
            f"Project: {idea}\nScoping: {json.dumps(scoping)[:400]}\nAnswers: {json.dumps(answers)}",
            self._default_agreement(idea),
        )
        raw_name = (result.get("project_name") or "").strip()
        bad_tokens = ("clean, single", "semantic html5", "welcome to")
        if (
            not raw_name
            or raw_name.lower().startswith(("build", "make", "create", "design", "generate"))
            or any(b in raw_name.lower() for b in bad_tokens)
            or len(raw_name) > 40
        ):
            result["project_name"] = self._extract_project_name(idea)
        return result

    def __del__(self):
        try:
            self.client.close()
        except Exception:
            pass