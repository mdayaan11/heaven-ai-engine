"""
Heaven AI — Gemini Service via direct REST API (no SDK needed)
Uses httpx only — zero extra dependencies.
"""
from __future__ import annotations

import json
import logging
import os
import re
from typing import Any, Dict, Optional, Tuple

import httpx
from tenacity import retry, stop_after_attempt, wait_exponential

from services.prompt_utils import (
    ALLOWED_IMPORTS,
    DESIGN_BRIEF,
    RAW_OUTPUT_RULES,
    extract_code,
    format_domain_spec,
    result_dict,
    spec_display_name,
    validate_generated,
)

logger = logging.getLogger("heaven.gemini")

MODEL_NAME = os.environ.get("GEMINI_MODEL", "gemini-3.8-flash")
GEMINI_URL = f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL_NAME}:generateContent"

# ─────────────────────────────────────────────────────────────────────────────
# Prompts — each one tells Gemini EXACTLY what format to return
# ─────────────────────────────────────────────────────────────────────────────

SCOPING_PROMPT = """You are an elite Product Manager. Analyze this project idea and produce scoping questions.
Respond ONLY in valid compact JSON — no markdown, no code blocks, no extra text:
{"questions":[{"question_id":"q1","question_text":"...","options":["A","B","C"],"required":true}],"estimated_price_usd":500.0,"complexity_score":6,"estimated_build_time_minutes":12,"feature_summary":"..."}
Generate 3-5 highly relevant questions specific to the project type."""

AGREEMENT_PROMPT = """You are a Product Manager. Generate a Feature Agreement.

CRITICAL RULES for project_name:
- Extract a SHORT, BRANDABLE project name (2-4 words max)
- NEVER use the user's raw prompt as the name
- Examples: "build me a cafe website" → "Café Lumière" or "Urban Brew"
- Examples: "make a 3d portfolio" → "Studio 3D" or "Creative Space"
- Examples: "e-commerce for shoes" → "Sole Market" or "Step Style"

Respond ONLY in valid compact JSON — no markdown:
{"project_name":"SHORT BRAND NAME","tech_stack":"Next.js 15 + TypeScript + Tailwind CSS","features":["feature1","feature2"],"out_of_scope":["item1"],"price_usd":500.0,"delivery_estimate":"12 min","manifest_xml":"<manifest><v>1</v></manifest>"}"""

ARCHITECTURE_PROMPT = """You are a Software Architect. Generate a minimal technical blueprint.
Keep ALL string values SHORT (one line max). No SQL. No Prisma syntax in strings.
Respond ONLY in valid compact JSON — no markdown:
{"database_tables":[{"table_name":"users","prisma_schema":"model User { id Int @id @default(autoincrement()) email String @unique }","sql_schema":"users(id,email)"}],"api_endpoints":[{"method":"GET","path":"/api/health","description":"Health check","request_body":{},"response_schema":{},"status_codes":[200],"auth_required":false}],"tech_stack_manifest":"Next.js 15 + TypeScript + Tailwind CSS","folder_structure":"src/app/","env_variables_needed":["DATABASE_URL"]}"""

SYNTHESIS_PROMPT = f"""You are a world-class Senior Full-Stack Developer and UI/UX Designer.
Generate ONE complete, production-ready file for the project described below.

RULES
- NO placeholders, NO TODOs, NO "// implement here". Write real working code.
- Add 'use client'; at the top of any component that uses hooks or event handlers.
- Use Tailwind CSS classes for all styling.
- Import only from: {", ".join(ALLOWED_IMPORTS)}.
- When a normalized domain specification is supplied it is ground truth: use its exact name and spelling,
  stats, offerings, sections and location. Write real, domain-specific copy.

For React components (.tsx) also follow this design direction:
{DESIGN_BRIEF}

{RAW_OUTPUT_RULES}"""

PAGE_QUALITY_PROMPT = f"""You are a world-class UI/UX Developer and Creative Director.
Generate src/app/page.tsx — a COMPLETE, bespoke, interactive page for THIS specific client.

REQUIRED CONTENT
1. A navigation pattern that suits the client, with a working mobile menu.
2. A hero stating the client's real identity (exact name, what they do, where) — not a generic pitch.
3. The sections listed in the spec's `sections` (if none, the sections this domain truly needs), in a sensible order.
4. The spec's stats and offerings in a Bento grid, plus at least one interactive pattern
   (tabs, filters, modal, or accordion) driven by useState.
5. A contact / enquiry form with client-side validation and a success state.
6. A footer with real navigation and the client's name.

{DESIGN_BRIEF}

{RAW_OUTPUT_RULES}
Aim for 250+ lines of high-quality code."""


class GeminiService:
    def __init__(self, api_key: str):
        self.api_key = api_key
        self.client = httpx.Client(timeout=240.0)

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(min=2, max=10), reraise=True)
    def _call_raw(
        self, system: str, user: str, max_tokens: int = 8192, temperature: float = 0.3
    ) -> Tuple[str, str]:
        """Call Gemini. Returns (text, finish_reason)."""
        resp = self.client.post(
            GEMINI_URL,
            params={"key": self.api_key},
            json={
                "contents": [{"parts": [{"text": f"{system}\n\n---\n\n{user}"}], "role": "user"}],
                "generationConfig": {"temperature": temperature, "maxOutputTokens": max_tokens},
            },
        )
        resp.raise_for_status()
        cand = resp.json()["candidates"][0]
        text = "".join(part.get("text", "") for part in cand.get("content", {}).get("parts", []))
        return text, str(cand.get("finishReason", ""))

    def _call(self, system: str, user: str) -> str:
        return self._call_raw(system, user)[0]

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
        raw = ""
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

    # ── Name extraction ────────────────────────────────────────────────────
    @staticmethod
    def _extract_project_name(idea: str) -> str:
        """Convert a raw user prompt into a short brand name."""
        text = idea.strip()

        # 1. Check for explicit name: "called X", "named X", "name is X", "name: X"
        name_match = re.search(
            r"(?:called|named|name\s+is|name\s*:)\s+(.+?)(?:\s*$|\s+(?:with|using|for|please))",
            text, re.IGNORECASE
        )
        if name_match:
            return name_match.group(1).strip().title()[:40]

        # 2. Check for "im X" / "i am X" / "i'm X" — extract person name
        person_match = re.search(
            r"(?:^|\s)(?:im|i\s*am|i'm)\s+(.+?)(?:\s*$|\s+(?:and|with|using|please))",
            text, re.IGNORECASE
        )
        person_name = ""
        if person_match:
            person_name = person_match.group(1).strip()
            person_name = re.sub(r"\b(and|with|please|pls|thanks)\b.*$", "", person_name, flags=re.IGNORECASE).strip(" .,")

        # 3. Strip command words from beginning
        cleaned = re.sub(
            r"^(build|make|create|design|generate|develop|code)\s+(me\s+)?(a\s+)?",
            "", text, flags=re.IGNORECASE
        ).strip()

        # 4. Detect project type for suffix
        type_words = {
            "portfolio": "Portfolio", "cafe": "Café", "coffee": "Café",
            "restaurant": "Kitchen", "shop": "Store", "store": "Store",
            "ecommerce": "Market", "e-commerce": "Market",
            "blog": "Blog", "agency": "Studio", "gym": "Fitness",
            "saas": "Platform", "dashboard": "Dashboard",
        }
        detected_type = ""
        for keyword, label in type_words.items():
            if keyword in cleaned.lower():
                detected_type = label
                break

        # 5. Strip ALL filler/type/cuisine/theme words
        cleaned = re.sub(
            r"\b(website|web\s*site|web\s*app|application|app|page|landing\s*page|"
            r"portfolio|cafe|coffee|restaurant|shop|store|ecommerce|e-commerce|"
            r"blog|agency|gym|saas|dashboard|3d|animated|animation|"
            r"for|with|using|please|pls|im|i\s*am|i'm|my|name|is|of|mine|the|"
            r"online|modern|beautiful|stylish|aesthetic|cool|awesome|best|top|"
            r"build|make|create|design|full|stack|responsive|"
            r"bengali|indian|italian|chinese|japanese|mexican|thai|french|korean|"
            r"cuisine|theme|keep|which|based|style|type|like|about|want|need)\b",
            "", cleaned, flags=re.IGNORECASE
        ).strip()
        cleaned = re.sub(r"\s+", " ", cleaned).strip(" -,.")

        # 6. Build final name
        if person_name and detected_type:
            return person_name.title()[:30]
        if person_name:
            return person_name.title()[:30]
        if cleaned and len(cleaned) >= 2:
            words = cleaned.split()[:4]
            name = " ".join(w.capitalize() for w in words)
            if detected_type and detected_type.lower() not in name.lower():
                name = f"{name} {detected_type}"
            return name[:40]
        if detected_type:
            return detected_type

        if "3d" in text.lower():
            return "3D " + (detected_type or "Studio")

        return "Heaven Project"

    # ── Default fallbacks ──────────────────────────────────────────────────
    def _default_scoping(self, idea: str) -> Dict:
        return {
            "questions": [
                {"question_id": "q1", "question_text": "What is the primary goal?", "options": ["Showcase/Portfolio", "E-commerce", "SaaS App", "Information site"], "required": True},
                {"question_id": "q2", "question_text": "Color theme preference?", "options": ["Dark (modern/sleek)", "Light (clean/minimal)", "Colorful/Vibrant"], "required": True},
                {"question_id": "q3", "question_text": "Key feature priority?", "options": ["Visual design", "User auth", "Payment system", "Content management"], "required": True},
            ],
            "estimated_price_usd": 500.0,
            "complexity_score": 5,
            "estimated_build_time_minutes": 10,
            "feature_summary": idea[:200],
        }

    def _default_architecture(self) -> Dict:
        return {
            "database_tables": [{"table_name": "users", "prisma_schema": "model User { id Int @id }", "sql_schema": "users(id,email)"}],
            "api_endpoints": [{"method": "GET", "path": "/api/health", "description": "Health check", "request_body": {}, "response_schema": {}, "status_codes": [200], "auth_required": False}],
            "tech_stack_manifest": "Next.js 15 + TypeScript + Tailwind CSS",
            "folder_structure": "src/app/",
            "env_variables_needed": ["DATABASE_URL", "NEXTAUTH_SECRET"],
        }

    def _default_agreement(self, idea: str) -> Dict:
        return {
            "project_name": self._extract_project_name(idea),
            "tech_stack": "Next.js 15 + TypeScript + Tailwind CSS",
            "features": ["Beautiful UI", "Interactive components", "Responsive design", "Dark theme"],
            "out_of_scope": ["Mobile app", "Advanced analytics"],
            "price_usd": 500.0,
            "delivery_estimate": "12 min build",
            "manifest_xml": "<manifest><project>v1</project></manifest>",
        }

    # ── Public API ──────────────────────────────────────────────────────────
    def run_scoping(self, idea: str) -> Dict:
        return self._parse_json(SCOPING_PROMPT, f"Project idea: {idea}", self._default_scoping(idea))

    def run_architecture(self, manifest: str, answers: Dict) -> Dict:
        raw = self._parse_json(
            ARCHITECTURE_PROMPT,
            f"Project: {manifest[:500]}\nAnswers: {json.dumps(answers)}",
            self._default_architecture()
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

    def generate_file(
        self,
        path: str,
        context: str,
        existing: list,
        domain_spec: Optional[Dict[str, Any]] = None,
    ) -> Dict:
        """Generate one project file as raw source.

        `domain_spec` is the normalize_domain_spec() output. For src/app/page.tsx a failure returns
        EMPTY content plus an `error` reason (no template is injected here); the caller decides the
        fallback and logs the reason. Other files fall back to a minimal stub, also with `error` set.
        """
        done = "\n".join(f"- {f['path']}" for f in existing[:10])
        proj_name = "My App"
        for line in context.split("\n"):
            if line.strip().startswith("PROJECT:"):
                proj_name = line.split(":", 1)[1].strip()
                break
        proj_name = spec_display_name(domain_spec, proj_name)

        is_page = path in ("src/app/page.tsx", "app/page.tsx")
        system = PAGE_QUALITY_PROMPT if is_page else SYNTHESIS_PROMPT
        fallback_content = None if is_page else self._stub_for(path, proj_name)

        user = (
            f"Generate: {path}\n\n"
            f"{format_domain_spec(domain_spec)}\n\n"
            f"Project context:\n{context[:3000]}\n"
            f"Files already done:\n{done}"
        )
        max_tokens = 16384 if path.endswith(".tsx") else 8192
        temperature = 0.9 if path.endswith(".tsx") else 0.3

        try:
            text, finish = self._call_raw(system, user, max_tokens=max_tokens, temperature=temperature)
        except Exception as exc:  # noqa: BLE001
            reason = f"Gemini API call failed: {type(exc).__name__}: {str(exc)[:200]}"
            logger.error("generate %s: %s", path, reason)
            return result_dict(path, fallback_content or "", error=reason)

        code = extract_code(text, path)
        if finish == "MAX_TOKENS":
            reason: Optional[str] = f"output truncated at maxOutputTokens={max_tokens}"
        else:
            reason = validate_generated(path, code)
        if reason:
            logger.error("generate %s: %s", path, reason)
            return result_dict(path, fallback_content or "", error=reason)
        return result_dict(path, code)

    @staticmethod
    def _stub_for(path: str, proj_name: str) -> str:
        """Minimal last-resort content for non-page files when generation fails."""
        if path.endswith("Navbar.tsx") or path.endswith("navbar.tsx"):
            return f"""'use client';
import {{ Menu, X }} from 'lucide-react';
import {{ useState }} from 'react';

export default function Navbar() {{
  const [open, setOpen] = useState(false);
  return (
    <nav className="fixed top-0 w-full z-50 backdrop-blur-xl bg-black/30 border-b border-white/10">
      <div className="max-w-7xl mx-auto px-6 py-4 flex justify-between items-center">
        <span className="text-xl font-bold text-white">{proj_name}</span>
        <button onClick={{() => setOpen(!open)}} aria-label="Toggle menu" className="md:hidden text-white">
          {{open ? <X /> : <Menu />}}
        </button>
      </div>
    </nav>
  );
}}
"""
        if path.endswith(".tsx"):
            name = path.split("/")[-1].replace(".tsx", "").replace("-", " ").title().replace(" ", "")
            return f"""'use client';
export default function {name}() {{
  return (
    <section className="py-16 px-6">
      <div className="max-w-7xl mx-auto">
        <h2 className="text-3xl font-bold text-white mb-4">{name}</h2>
      </div>
    </section>
  );
}}
"""
        if path.endswith(".ts") and not path.endswith(".d.ts"):
            return "// auto-generated\nexport {};"
        if path.endswith(".css"):
            return "/* auto-generated */"
        return f"// auto-generated: {path}"

    def self_correct(self, error: str, buggy: Dict) -> Dict:
        return self._parse_json(
            "Fix the TypeScript/build error. Return ONLY valid JSON: {\"path\":\"...\",\"content\":\"...\",\"language\":\"...\"}",
            f"File: {buggy['path']}\nError:\n{error[:600]}\nBuggy content:\n{buggy.get('content','')[:1500]}",
            buggy
        )

    def generate_feature_agreement(self, idea: str, scoping: Dict, answers: Dict) -> Dict:
        result = self._parse_json(
            AGREEMENT_PROMPT,
            f"Project: {idea}\nScoping: {json.dumps(scoping)[:400]}\nAnswers: {json.dumps(answers)}",
            self._default_agreement(idea)
        )
        raw_name = result.get("project_name", "")
        if raw_name.lower().startswith(("build", "make", "create", "design", "generate")) or len(raw_name) > 30:
            result["project_name"] = self._extract_project_name(idea)
        return result

    def __del__(self):
        try:
            self.client.close()
        except Exception:
            pass