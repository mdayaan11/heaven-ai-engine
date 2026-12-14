"""
Heaven AI — Page Type Detector & Structured Page Dispatch
"""
from __future__ import annotations
from agents.dynamic_builder import build_dynamic_page


def detect_project_type(idea: str) -> str:
    idea_lower = idea.lower()
    if any(w in idea_lower for w in ("cafe", "coffee", "restaurant", "bakery", "food", "menu", "brunch", "bistro", "diner")):
        return "cafe"
    if any(w in idea_lower for w in ("portfolio", "personal", "resume", "cv", "freelance", "developer")):
        return "portfolio"
    if any(w in idea_lower for w in ("shop", "store", "ecommerce", "e-commerce", "buy", "product", "cart", "shoes", "clothing")):
        return "ecommerce"
    if any(w in idea_lower for w in ("saas", "dashboard", "analytics", "admin", "crm", "project management")):
        return "saas"
    if any(w in idea_lower for w in ("gym", "fitness", "workout", "health", "yoga", "training")):
        return "fitness"
    if any(w in idea_lower for w in ("agency", "studio", "creative", "marketing", "digital")):
        return "agency"
    if any(w in idea_lower for w in ("blog", "news", "magazine", "article", "content")):
        return "blog"
    if any(w in idea_lower for w in ("3d", "three", "animated", "animation", "immersive", "interactive")):
        return "creative"
    return "business"


def get_premium_page(project_type: str, project_name: str) -> str:
    return build_dynamic_page(project_type=project_type, project_name=project_name, raw_idea=project_name, llm_call=None)