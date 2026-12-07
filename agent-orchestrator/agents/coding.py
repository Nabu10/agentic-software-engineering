"""Coding Agent: applies a REAL, reviewable change to the isolated workspace
copy of the URL shortener. Deterministic template edits (no LLM key needed);
an LLM may additionally propose the change summary. Edits are idempotent:
re-running a task whose marker is already present reports 'already applied'.
"""
import os
from pathlib import Path

BASE = Path("com/niebex/urlshortener")

def _read(p: Path) -> str:
    return p.read_text(encoding="utf-8")

def _replace(path: Path, old: str, new: str, label: str, changes: list, marker: str | None = None):
    """Idempotent edit: skip when `marker` (a distinctive snippet of the new
    code) is already present — the surrounding code may have changed since
    an earlier workflow merged, so the full replacement text is not a
    reliable already-applied check."""
    text = _read(path)
    if marker is not None and marker in text:
        changes.append(f"{label}: already applied")
        return
    if marker is None and new.strip() in text:
        changes.append(f"{label}: already applied")
        return
    if old not in text:
        raise RuntimeError(f"coding agent: pattern not found for {label} in {path}")
    path.write_text(text.replace(old, new, 1), encoding="utf-8")
    changes.append(label)

def _brownfield(ws: Path, changes: list):
    src = ws / "url-shortener" / "src" / "main" / "java" / BASE
    res = ws / "url-shortener" / "src" / "main" / "resources" / "application.properties"
    test_dir = ws / "url-shortener" / "src" / "test" / "java" / BASE
    service = src / "service" / "UrlService.java"
    controller = src / "controller" / "UrlController.java"

    _replace(res, "management.endpoints.web.exposure.include=health,info",
             "management.endpoints.web.exposure.include=health,info\napp.url.default-expiry-days=${URL_DEFAULT_EXPIRY_DAYS:30}",
             "config: app.url.default-expiry-days=30", changes, marker="app.url.default-expiry-days")
    _replace(service, "import java.time.Instant;",
             "import java.time.Instant;\nimport java.time.temporal.ChronoUnit;\nimport org.springframework.beans.factory.annotation.Value;",
             "service: imports (ChronoUnit, @Value)", changes, marker="java.time.temporal.ChronoUnit")
    _replace(service, "    private final SecureRandom random = new SecureRandom();",
             "    private final SecureRandom random = new SecureRandom();\n\n    @Value(\"${app.url.default-expiry-days:30}\")\n    private int defaultExpiryDays = 30;",
             "service: defaultExpiryDays field", changes, marker="defaultExpiryDays")
    _replace(service, '        if (expiresAt != null && expiresAt.isBefore(Instant.now())) throw new InvalidUrlException("expiresAt must be in the future");',
             '        if (expiresAt != null && expiresAt.isBefore(Instant.now())) throw new InvalidUrlException("expiresAt must be in the future");\n'
             '        if (expiresAt == null && defaultExpiryDays > 0) expiresAt = Instant.now().plus(defaultExpiryDays, ChronoUnit.DAYS);',
             "service: apply default expiry on create", changes, marker="plus(defaultExpiryDays")
    _replace(service, "    @Transactional\n    public void delete(String code) {",
             "    /** Deactivate all expired URLs; returns how many were purged. */\n"
             "    @Transactional\n"
             "    public long purgeExpired() {\n"
             "        java.util.List<ShortUrl> expired = urls.findAll().stream()\n"
             "                .filter(u -> u.isActive() && u.isExpired()).toList();\n"
             "        expired.forEach(u -> u.setActive(false));\n"
             "        urls.saveAll(expired);\n"
             "        return expired.size();\n"
             "    }\n\n"
             "    @Transactional\n    public void delete(String code) {",
             "service: purgeExpired()", changes, marker="public long purgeExpired()")
    _replace(controller, '    @DeleteMapping("/api/urls/{code}")',
             '    @DeleteMapping("/api/urls/expired")\n'
             '    public java.util.Map<String, Object> purgeExpired() {\n'
             '        return java.util.Map.of("purged", service.purgeExpired());\n'
             '    }\n\n'
             '    @DeleteMapping("/api/urls/{code}")',
             "controller: DELETE /api/urls/expired", changes, marker='DeleteMapping("/api/urls/expired")')
    test = test_dir / "ExpirationDefaultsTest.java"
    if not test.exists():
        test.write_text(EXPIRATION_TEST, encoding="utf-8")
        changes.append("tests: ExpirationDefaultsTest.java (new)")
    else:
        changes.append("tests: ExpirationDefaultsTest.java already present")

def _greenfield(ws: Path, changes: list):
    src = ws / "url-shortener" / "src" / "main" / "java" / BASE
    test_dir = ws / "url-shortener" / "src" / "test" / "java" / BASE
    service = src / "service" / "UrlService.java"
    controller = src / "controller" / "UrlController.java"
    _replace(service, "    public List<ClickEvent> analytics(String code) {",
             "    /** Analytics summary: total clicks + most recent click, for the dashboard. */\n"
             "    public java.util.Map<String, Object> analyticsSummary(String code) {\n"
             "        ShortUrl u = get(code);\n"
             "        java.util.List<ClickEvent> events = clicks.findByShortCodeOrderByClickedAtDesc(code);\n"
             "        return java.util.Map.of(\"shortCode\", code, \"clickCount\", u.getClickCount(),\n"
             "                \"lastClickedAt\", events.isEmpty() ? null : events.get(0).getClickedAt().toString(),\n"
             "                \"eventsRecorded\", events.size());\n"
             "    }\n\n"
             "    public List<ClickEvent> analytics(String code) {",
             "service: analyticsSummary()", changes, marker="analyticsSummary")
    _replace(controller, '    @DeleteMapping("/api/urls/{code}")',
             '    @GetMapping("/api/urls/{code}/analytics/summary")\n'
             '    public java.util.Map<String, Object> analyticsSummary(@PathVariable String code) {\n'
             '        return service.analyticsSummary(code);\n'
             '    }\n\n'
             '    @DeleteMapping("/api/urls/{code}")',
             "controller: GET /api/urls/{code}/analytics/summary", changes, marker='GetMapping("/api/urls/{code}/analytics/summary")')
    test = test_dir / "AnalyticsSummaryTest.java"
    if not test.exists():
        test.write_text(ANALYTICS_TEST, encoding="utf-8")
        changes.append("tests: AnalyticsSummaryTest.java (new)")
    else:
        changes.append("tests: AnalyticsSummaryTest.java already present")

def run(ctx: dict) -> dict:
    ws = Path(ctx["workspace"])
    scenario = ctx.get("scenario", "brownfield")
    changes: list = []
    if not (ws / "url-shortener" / "pom.xml").exists():
        return {"agent": "coding", "changes": [],
                "note": "workspace has no url-shortener project to modify (scaffold task should have created it)",
                "failed": True}
    if scenario == "greenfield":
        _greenfield(ws, changes)
    else:
        _brownfield(ws, changes)
    return {"agent": "coding", "changes": changes,
            "note": f"applied {len([c for c in changes if 'already' not in c])} new change(s) in isolated workspace"}

EXPIRATION_TEST = '''package com.niebex.urlshortener;

import com.fasterxml.jackson.databind.ObjectMapper;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.http.MediaType;
import org.springframework.test.web.servlet.MockMvc;

import java.time.Instant;
import java.time.temporal.ChronoUnit;
import java.util.Map;

import static org.hamcrest.Matchers.*;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.*;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.*;

/** Added by the Coding Agent (brownfield expiration scenario). */
@SpringBootTest
@AutoConfigureMockMvc
class ExpirationDefaultsTest {
    @Autowired MockMvc mockMvc;
    @Autowired ObjectMapper mapper;
    @Autowired com.niebex.urlshortener.repository.ShortUrlRepository repo;

    @Test void createWithoutExpiryGetsDefault() throws Exception {
        var res = mockMvc.perform(post("/api/urls").contentType(MediaType.APPLICATION_JSON)
                        .content("{\\"originalUrl\\":\\"https://example.com/default-exp\\"}"))
                .andExpect(status().isCreated())
                .andExpect(jsonPath("$.expiresAt").exists()).andReturn();
        String exp = mapper.readValue(res.getResponse().getContentAsString(), Map.class).get("expiresAt").toString();
        long days = ChronoUnit.DAYS.between(Instant.now(), Instant.parse(exp));
        org.junit.jupiter.api.Assertions.assertTrue(days >= 29 && days <= 31, "default expiry ~30d, got " + days);
    }

    @Test void purgeExpiredDeactivatesOnlyExpired() throws Exception {
        // Clear any expired rows left by other test classes (shared in-memory DB),
        // so the count below is deterministic regardless of execution order.
        mockMvc.perform(delete("/api/urls/expired")).andExpect(status().isOk());
        var gone = new com.niebex.urlshortener.model.ShortUrl("https://example.com/gone2", "gone-purge", Instant.now().minusSeconds(60));
        repo.save(gone);
        mockMvc.perform(delete("/api/urls/expired")).andExpect(status().isOk())
                .andExpect(jsonPath("$.purged").value(1));
        mockMvc.perform(get("/api/urls/gone-purge")).andExpect(status().isNotFound());
    }
}
'''

ANALYTICS_TEST = '''package com.niebex.urlshortener;

import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.http.MediaType;
import org.springframework.test.web.servlet.MockMvc;

import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.*;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.*;

/** Added by the Coding Agent (greenfield scenario). */
@SpringBootTest
@AutoConfigureMockMvc
class AnalyticsSummaryTest {
    @Autowired MockMvc mockMvc;

    @Test void summaryReflectsClicks() throws Exception {
        var res = mockMvc.perform(post("/api/urls").contentType(MediaType.APPLICATION_JSON)
                        .content("{\\"originalUrl\\":\\"https://example.com/summary\\",\\"customCode\\":\\"sum-1\\"}"))
                .andExpect(status().isCreated()).andReturn();
        mockMvc.perform(get("/sum-1")).andExpect(status().isFound());
        mockMvc.perform(get("/api/urls/sum-1/analytics/summary")).andExpect(status().isOk())
                .andExpect(jsonPath("$.clickCount").value(1))
                .andExpect(jsonPath("$.eventsRecorded").value(1))
                .andExpect(jsonPath("$.lastClickedAt").exists());
    }
}
'''
