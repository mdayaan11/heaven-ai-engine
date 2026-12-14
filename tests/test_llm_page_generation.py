"""
Verifies that page.tsx is written by the LLM path (Claude / Gemini), never by _scaffold_content,
that real AI-written TSX passes validation, and that the static fallback only fires -- with a
logged reason -- when the LLM failed.

Run:  python -m pytest tests/test_llm_page_generation.py -v
"""
from __future__ import annotations

import json
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import agents.build_runner as br  # noqa: E402
from agents.dynamic_builder import default_content, normalize_domain_spec, render_structured_page  # noqa: E402
from agents.scaffold_templates import (  # noqa: E402
    detect_imports,
    is_valid_package_json,
    is_valid_ts,
    is_valid_tsx,
    package_json,
    strip_code_fences,
)
from models.schemas import BuildState, GeneratedFile  # noqa: E402
from services.claude_service import ClaudeService  # noqa: E402
from services.gemini_service import GeminiService  # noqa: E402

IDEA = "build me a website for heven public scool in durgapur"

SPEC = {
    "brand_name": "Heaven Public School",
    "domain_type": "school",
    "location": "Durgapur",
    "accent_hex": "#12805C",
    "palette_hint": "deep green + warm ivory",
    "sections": [{"id": "programs", "title": "Programs", "purpose": "classes offered"}],
    "stats": [{"value": "Nursery-XII", "label": "Classes offered"}],
    "offerings": [{"title": "Primary Wing", "desc": "Classes I-V", "tag": "I-V"}],
    "hero_headline": "Learning that feels like home",
    "hero_subheadline": "A day school in Durgapur for Nursery to Class XII.",
}

# Valid, realistic AI output that the OLD brace-counting validator rejected:
# a '{' inside a string literal and a template literal with ${ } expressions.
AI_PAGE = """'use client';
import { useState } from 'react';
import { GraduationCap, Phone } from 'lucide-react';

const OPEN_BRACE = '{';
const PROGRAMS = [
  { id: 'primary', title: 'Primary Wing', blurb: 'Classes I to V with activity-based learning.' },
  { id: 'senior', title: 'Senior Secondary', blurb: 'Science and commerce streams for Classes XI-XII.' },
];

export default function HeavenPublicSchool() {
  const [tab, setTab] = useState('primary');
  const active = PROGRAMS.find((p) => p.id === tab)!;
  return (
    <main className="min-h-screen bg-emerald-950 text-amber-50">
      <header className="px-6 py-5 flex items-center gap-3">
        <GraduationCap className="w-6 h-6" />
        <span className="font-serif text-2xl">Heaven Public School</span>
      </header>
      <section className="px-6 py-16 grid md:grid-cols-[2fr_1fr] gap-8">
        <div>
          <h1 className="font-serif text-5xl">Learning that feels like home {OPEN_BRACE}</h1>
          <div className="mt-8 flex gap-2" role="tablist">
            {PROGRAMS.map((p) => (
              <button key={p.id} onClick={() => setTab(p.id)} className={`px-4 py-2 rounded-full ${tab === p.id ? 'bg-amber-400 text-emerald-950' : 'bg-white/10'}`}>
                {p.title}
              </button>
            ))}
          </div>
          <p className="mt-4 max-w-xl">{active.blurb}</p>
        </div>
        <aside className="rounded-3xl bg-white/10 p-6">
          <Phone className="w-5 h-5" /> Admissions open for Nursery to Class XII
        </aside>
      </section>
    </main>
  );
}
"""


def _old_brace_check(content: str) -> bool:
    """The validator this change replaces (naive brace counting)."""
    s = content.strip()
    return bool(s) and not s.startswith("```") and s.count("{") == s.count("}")


# ─────────────────────────────────────────────────────────────────────────────
# Fakes for the pipeline
# ─────────────────────────────────────────────────────────────────────────────
class FakeGemini:
    page_handler = None  # callable(path, domain_spec) -> dict
    calls: list = []

    def __init__(self, api_key: str):
        pass

    @staticmethod
    def _extract_project_name(idea: str) -> str:
        return "Fallback Name"

    def _parse_json(self, system, user, default=None):
        return dict(SPEC)  # the domain normalizer call

    def generate_feature_agreement(self, idea, scoping, answers):
        return {
            "project_name": "Heven Public Scool",
            "tech_stack": "Next.js 15 + TypeScript + Tailwind CSS",
            "features": ["Admissions enquiry", "Programs"],
        }

    def run_architecture(self, manifest, answers):
        return {
            "database_tables": [{"table_name": "enquiries", "prisma_schema": "model Enquiry { id Int @id }"}],
            "api_endpoints": [{"method": "POST", "path": "/api/enquiry", "description": "enquiry"}],
        }

    def generate_file(self, path, context, existing, domain_spec=None):
        FakeGemini.calls.append((path, domain_spec))
        if path in br.PAGE_PATHS and FakeGemini.page_handler:
            return FakeGemini.page_handler(path, domain_spec)
        return {"path": path, "content": "export {};", "language": "typescript"}

    def self_correct(self, error, buggy):
        return buggy


class FakeClaude:
    page_handler = None
    page_calls: list = []

    def __init__(self, api_key: str):
        pass

    def pick_layout(self, idea):
        return "editorial-magazine"

    def generate_page(self, **kwargs):
        FakeClaude.page_calls.append(kwargs)
        return FakeClaude.page_handler(kwargs)

    def generate_component(self, path, project_name, idea, context, layout=None, domain_spec=None):
        return {"path": path, "content": AI_PAGE.replace("HeavenPublicSchool", "Navbar"), "language": "typescript"}

    def self_correct(self, error, buggy):
        return buggy


class FakeGitHub:
    committed: dict = {}

    def __init__(self, token, username):
        pass

    def create_repo(self, repo_name, private=False):
        return {"html_url": "https://github.com/u/r", "full_name": "u/r", "repo_name": "r"}

    def commit_files(self, repo_full_name, files, commit_message):
        FakeGitHub.committed = {f.path: f.content for f in files}


@pytest.fixture()
def pipeline(monkeypatch):
    """Returns run(claude=True) -> (BuildState, committed_files)."""
    for k, v in (("GEMINI_API_KEY", "g"), ("GITHUB_TOKEN", "t"), ("GITHUB_USERNAME", "u")):
        monkeypatch.setenv(k, v)
    monkeypatch.delenv("E2B_API_KEY", raising=False)
    monkeypatch.setattr(br, "GeminiService", FakeGemini)
    monkeypatch.setattr(br, "ClaudeService", FakeClaude)
    monkeypatch.setattr(br, "GitHubService", FakeGitHub)
    monkeypatch.setattr(br, "push_log", lambda *a, **k: None)
    monkeypatch.setattr(br, "set_build_state", lambda *a, **k: None)
    FakeGemini.calls, FakeGemini.page_handler = [], None
    FakeClaude.page_calls, FakeClaude.page_handler = [], None
    FakeGitHub.committed = {}

    def run(claude: bool = True):
        if claude:
            monkeypatch.setenv("ANTHROPIC_API_KEY", "a")
        else:
            monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
        build = BuildState(task_id="t1", raw_project_idea=IDEA, scoping_answers={})
        br.run_full_pipeline(build)
        return build, FakeGitHub.committed

    return run


def _forbid_fallback_renderer(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("render_structured_page was used although the LLM produced a valid page")

    monkeypatch.setattr(br, "render_structured_page", boom)


def _messages(build) -> str:
    return "\n".join(entry.message for entry in build.logs)


# ─────────────────────────────────────────────────────────────────────────────
# 1. _scaffold_content no longer owns page.tsx
# ─────────────────────────────────────────────────────────────────────────────
def test_scaffold_returns_none_for_page_even_with_llm_active(monkeypatch):
    monkeypatch.setattr(br, "_current_llm", FakeGemini("k"))
    assert br._scaffold_content("src/app/page.tsx", "X", raw_idea=IDEA) is None
    assert br._scaffold_content("app/page.tsx", "X", raw_idea=IDEA) is None


def test_scaffold_still_covers_infrastructure_files():
    for path in ("tsconfig.json", "next.config.ts", "tailwind.config.ts", "postcss.config.js",
                 "prisma/schema.prisma", "src/lib/db.ts", "src/lib/auth.ts", "src/lib/utils.ts",
                 "src/middleware.ts"):
        assert br._scaffold_content(path, "X"), f"{path} should still be scaffolded"
    assert br._scaffold_content("package.json", "X") is None  # built later from detected imports


# ─────────────────────────────────────────────────────────────────────────────
# 2. Validation
# ─────────────────────────────────────────────────────────────────────────────
def test_real_ai_tsx_passes_new_validator_but_failed_the_old_one():
    assert _old_brace_check(AI_PAGE) is False, "sample must reproduce the old false rejection"
    assert is_valid_tsx(AI_PAGE) is True


def test_fenced_tsx_is_accepted_and_unwrapped():
    fenced = "Here is the page:\n```tsx\n" + AI_PAGE + "\n```\nHope it helps!"
    assert is_valid_tsx(fenced)
    assert strip_code_fences(fenced) == AI_PAGE.strip()
    assert strip_code_fences("```\nexport default function A(){return <div/>}\n```").startswith("export default")


@pytest.mark.parametrize("bad", [
    "", "   ", "Sorry, I cannot help with that.",
    "export const x = 1;",                                # export but no JSX
    "const A = () => <div/>;",                            # JSX but no export
    "export const data = useState<string>('a');",         # generic, not JSX
])
def test_non_components_are_rejected(bad):
    assert is_valid_tsx(bad) is False


def test_is_valid_ts_ignores_brace_balance_but_rejects_fences_and_empty():
    assert is_valid_ts("export const OPEN = '{';\n") is True
    assert is_valid_ts("") is False
    assert is_valid_ts("```ts\nexport {};\n```") is False


# ─────────────────────────────────────────────────────────────────────────────
# 3. End-to-end: page.tsx comes from the LLM path
# ─────────────────────────────────────────────────────────────────────────────
def test_pipeline_claude_path_ships_llm_page_untouched(pipeline, monkeypatch):
    _forbid_fallback_renderer(monkeypatch)
    FakeClaude.page_handler = lambda kw: {"path": "src/app/page.tsx", "content": AI_PAGE, "language": "typescript"}

    build, files = pipeline(claude=True)

    page = files["src/app/page.tsx"]
    assert page == AI_PAGE.strip() or page == AI_PAGE, "LLM page must be committed unchanged"
    assert is_valid_tsx(page)
    assert "Structured Interfaces Built for Clarity" not in page

    # Claude got the normalized spec and the corrected brand name.
    (call,) = FakeClaude.page_calls
    assert call["domain_spec"]["brand_name"] == "Heaven Public School"
    assert call["project_name"] == "Heaven Public School"
    assert "heven" not in files["src/app/layout.tsx"].lower()

    # package.json validates.
    pkg = files["package.json"]
    data = json.loads(pkg)
    assert is_valid_package_json(pkg)
    assert {"next", "react", "react-dom", "lucide-react"} <= set(data["dependencies"])
    assert "FALLBACK" not in _messages(build)


def test_pipeline_gemini_path_when_no_anthropic_key_unwraps_fences(pipeline, monkeypatch):
    _forbid_fallback_renderer(monkeypatch)
    # (The real GeminiService strips fences itself; the sanitizer must also tolerate them.)
    FakeGemini.page_handler = lambda path, spec: {
        "path": path, "content": "```tsx\n" + AI_PAGE + "\n```", "language": "typescript"}

    build, files = pipeline(claude=False)

    assert FakeClaude.page_calls == []
    page_calls = [c for c in FakeGemini.calls if c[0] == "src/app/page.tsx"]
    assert len(page_calls) == 1 and page_calls[0][1]["brand_name"] == "Heaven Public School"
    page = files["src/app/page.tsx"]
    assert not page.lstrip().startswith("```") and "```" not in page
    assert is_valid_tsx(page)
    assert "HeavenPublicSchool" in page  # the LLM's component, not the template


def test_claude_error_retries_with_gemini_before_any_static_fallback(pipeline, monkeypatch):
    _forbid_fallback_renderer(monkeypatch)
    FakeClaude.page_handler = lambda kw: {"path": "src/app/page.tsx", "content": "", "error": "API down"}
    FakeGemini.page_handler = lambda path, spec: {"path": path, "content": AI_PAGE, "language": "typescript"}

    build, files = pipeline(claude=True)

    assert "HeavenPublicSchool" in files["src/app/page.tsx"]
    assert "retrying with Gemini" in _messages(build)


# ─────────────────────────────────────────────────────────────────────────────
# 4. Fallback only on failure, and the reason is logged
# ─────────────────────────────────────────────────────────────────────────────
def test_fallback_when_llm_call_raises_logs_exact_reason(pipeline):
    def boom(kw):
        raise RuntimeError("anthropic 529 overloaded")

    FakeClaude.page_handler = boom
    build, files = pipeline(claude=True)

    msgs = _messages(build)
    assert "FALLBACK src/app/page.tsx" in msgs and "anthropic 529 overloaded" in msgs
    page = files["src/app/page.tsx"]
    assert is_valid_tsx(page) and "Heaven Public School" in page  # spec-driven, not the old generic text


def test_fallback_when_llm_returns_non_jsx_text(pipeline):
    FakeClaude.page_handler = lambda kw: {"path": "src/app/page.tsx", "content": "I'm sorry, I can't do that.", "language": "typescript"}
    FakeGemini.page_handler = lambda path, spec: {"path": path, "content": "", "error": "empty response"}
    build, files = pipeline(claude=True)  # Claude returns prose (no error key) -> sanitizer decides

    msgs = _messages(build)
    assert "FALLBACK src/app/page.tsx" in msgs and "no React component export or no JSX markup" in msgs
    assert is_valid_tsx(files["src/app/page.tsx"])


def test_fallback_page_has_no_generic_saas_filler():
    page = render_structured_page(normalize_domain_spec(IDEA, "Heaven Public School", llm_call=lambda s, u, d: dict(SPEC)))
    for banned in ("Structured Interfaces Built for Clarity", "Core capabilities", "Key Highlights", "Lorem ipsum"):
        assert banned not in page
    assert "Heaven Public School" in page and is_valid_tsx(page)


# ─────────────────────────────────────────────────────────────────────────────
# 5. Service prompts carry the spec and the design rules
# ─────────────────────────────────────────────────────────────────────────────
def _assert_prompt_rules(text: str):
    assert "Heaven Public School" in text and "Nursery-XII" in text and "Primary Wing" in text   # spec content
    assert "Bento" in text and "useState" in text                                                # bespoke + interactive
    assert "Structured Interfaces Built for Clarity" in text and "Core capabilities" in text    # listed as BANNED
    assert "react, lucide-react, clsx, tailwind-merge, next/link, next/dynamic" in text          # import whitelist
    allowed_line = text.split("Import ONLY from:")[1].split(".")[0]
    assert allowed_line.strip() == "react, lucide-react, clsx, tailwind-merge, next/link, next/dynamic"


def test_claude_generate_page_prompt_and_result(monkeypatch):
    svc = ClaudeService("k")
    seen = {}

    def fake_call(prompt, max_tokens=8192):
        seen["prompt"], seen["max_tokens"] = prompt, max_tokens
        return "```tsx\n" + AI_PAGE + "\n```", "end_turn"

    monkeypatch.setattr(svc, "_call_raw", fake_call)
    out = svc.generate_page("Heaven Public School", IDEA, ["Programs"], "Next.js", ["POST /api/enquiry"], domain_spec=SPEC)

    _assert_prompt_rules(seen["prompt"])
    assert out["path"] == "src/app/page.tsx" and "error" not in out
    assert out["content"] == AI_PAGE.strip() and is_valid_tsx(out["content"])


def test_claude_unwraps_legacy_json_reply(monkeypatch):
    svc = ClaudeService("k")
    wrapped = json.dumps({"path": "src/app/page.tsx", "content": AI_PAGE, "language": "typescript"})
    monkeypatch.setattr(svc, "_call_raw", lambda p, max_tokens=8192: (wrapped, "end_turn"))
    out = svc.generate_page("X", IDEA, [], "Next.js", [], domain_spec=SPEC)
    assert out["content"] == AI_PAGE.strip() and "error" not in out


@pytest.mark.parametrize("reply,stop,reason", [
    ("", "end_turn", "empty response"),
    ("Sorry, no.", "end_turn", "not a React component"),
    (AI_PAGE[:300], "max_tokens", "truncated"),
])
def test_claude_failures_return_empty_content_with_reason_not_a_template(monkeypatch, reply, stop, reason):
    svc = ClaudeService("k")
    monkeypatch.setattr(svc, "_call_raw", lambda p, max_tokens=8192: (reply, stop))
    out = svc.generate_page("X", IDEA, [], "Next.js", [], domain_spec=SPEC)
    assert out["content"] == "" and reason in out["error"]


def test_claude_api_exception_is_reported_not_raised(monkeypatch):
    svc = ClaudeService("k")

    def boom(*a, **k):
        raise RuntimeError("connection reset")

    monkeypatch.setattr(svc, "_call_raw", boom)
    out = svc.generate_page("X", IDEA, [], "Next.js", [], domain_spec=SPEC)
    assert out["content"] == "" and "connection reset" in out["error"]


def test_claude_component_prompt_gets_spec_and_falls_back_to_minimal_stub(monkeypatch):
    svc = ClaudeService("k")
    seen = {}

    def fake_call(prompt, max_tokens=8192):
        seen["prompt"] = prompt
        return "nope", "end_turn"

    monkeypatch.setattr(svc, "_call_raw", fake_call)
    out = svc.generate_component("src/components/Navbar.tsx", "Heaven Public School", IDEA, "ctx", domain_spec=SPEC)
    assert "Heaven Public School" in seen["prompt"] and "Nursery-XII" in seen["prompt"]
    assert out["error"] and "export default" in out["content"]


def test_gemini_generate_file_page_prompt_and_result(monkeypatch):
    svc = GeminiService("k")
    seen = {}

    def fake_call(system, user, max_tokens=8192, temperature=0.3):
        seen.update(system=system, user=user, max_tokens=max_tokens, temperature=temperature)
        return "```tsx\n" + AI_PAGE + "\n```", "STOP"

    monkeypatch.setattr(svc, "_call_raw", fake_call)
    out = svc.generate_file("src/app/page.tsx", "PROJECT: Heven", [], domain_spec=SPEC)

    _assert_prompt_rules(seen["system"] + "\n" + seen["user"])
    assert "bg-gradient-to-br from-[#0a0a0a]" not in seen["system"]      # old fixed dark theme is gone
    assert out["content"] == AI_PAGE.strip() and "error" not in out
    assert seen["max_tokens"] >= 16000


def test_gemini_page_failure_returns_empty_content_with_reason(monkeypatch):
    svc = GeminiService("k")
    monkeypatch.setattr(svc, "_call_raw", lambda s, u, max_tokens=8192, temperature=0.3: (AI_PAGE[:200], "MAX_TOKENS"))
    out = svc.generate_file("src/app/page.tsx", "PROJECT: Heven", [], domain_spec=SPEC)
    assert out["content"] == "" and "truncated" in out["error"]


# ─────────────────────────────────────────────────────────────────────────────
# 6. package.json
# ─────────────────────────────────────────────────────────────────────────────
def test_package_json_is_valid_json_and_picks_up_page_imports():
    files = [GeneratedFile(path="src/app/page.tsx", content=AI_PAGE)]
    deps, dev = detect_imports(files)
    pkg = package_json("Heaven Public School", deps, dev)
    data = json.loads(pkg)
    assert is_valid_package_json(pkg)
    assert data["name"] == "heaven-public-school" and "\\n" not in pkg
    assert "lucide-react" in data["dependencies"]


def test_domain_spec_defaults_have_no_generic_headline_when_llm_fails():
    def boom(*a):
        raise RuntimeError("api down")

    spec = normalize_domain_spec(IDEA, "Heaven Public School", llm_call=boom)
    assert spec["_source"] == "default" and "api down" in spec["_error"]
    assert spec["hero_headline"] == "Heaven Public School"
    assert default_content("X", IDEA)["hero_headline"] != "Structured Interfaces Built for Clarity"
