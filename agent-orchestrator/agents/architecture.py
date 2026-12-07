"""Architecture Agent: designs the change — impacted modules, API surface,
data model deltas — before any code is written."""
from . import llm

def run(ctx: dict) -> dict:
    scenario = ctx.get("scenario", "brownfield")
    if scenario not in ("greenfield", "brownfield"):
        scenario = "brownfield"  # clarified/unknown scenarios execute as brownfield
    design = {
        "greenfield": {
            "impacted_modules": ["controller.UrlController", "service.UrlService",
                                 "model.ShortUrl", "model.ClickEvent",
                                 "repository.ShortUrlRepository", "repository.ClickEventRepository"],
            "api_changes": ["POST /api/urls", "GET /api/urls/{code}", "GET /{code} (302)",
                            "GET /api/urls/{code}/analytics", "DELETE /api/urls/{code}"],
            "data_model": ["short_urls(id, original_url, short_code unique, created_at, expires_at, click_count, active)",
                           "click_events(id, short_code, clicked_at, user_agent, referer)"],
        },
        "brownfield": {
            "impacted_modules": ["service.UrlService (default expiry)", "controller.UrlController (purge endpoint)",
                                 "config: app.url.default-expiry-days"],
            "api_changes": ["POST /api/urls applies default expiresAt when none is supplied",
                            "DELETE /api/urls/expired purges expired URLs (new)"],
            "data_model": ["short_urls.expires_at already exists; no migration needed",
                           "new behaviour: expired rows are deactivated by purge, redirect stays 410"],
        },
    }[scenario]
    note = llm.generate(f"Review this design for a {scenario} URL-shortener change: {design}. Flag risks in 2-3 sentences.")
    return {"agent": "architecture", "design": design, "llm_note": note}
