package com.niebex.urlshortener.controller;

import com.niebex.urlshortener.model.ClickEvent;
import com.niebex.urlshortener.model.ShortUrl;
import com.niebex.urlshortener.service.UrlService;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.validation.Valid;
import jakarta.validation.constraints.NotBlank;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.servlet.support.ServletUriComponentsBuilder;

import java.net.URI;
import java.time.Instant;
import java.util.List;
import java.util.Map;

@RestController
public class UrlController {
    private final UrlService service;
    public UrlController(UrlService service) { this.service = service; }

    public record CreateRequest(@NotBlank String originalUrl, String customCode, Instant expiresAt) {}
    public record UrlResponse(String shortCode, String originalUrl, String shortUrl, Instant createdAt,
                              Instant expiresAt, long clickCount, boolean active) {
        static UrlResponse of(ShortUrl u, String base) {
            return new UrlResponse(u.getShortCode(), u.getOriginalUrl(), base + "/" + u.getShortCode(),
                    u.getCreatedAt(), u.getExpiresAt(), u.getClickCount(), u.isActive());
        }
    }

    private String baseUrl(HttpServletRequest req) {
        return ServletUriComponentsBuilder.fromRequestUri(req).replacePath("").build().toUriString();
    }

    @PostMapping("/api/urls")
    public ResponseEntity<UrlResponse> create(@Valid @RequestBody CreateRequest req, HttpServletRequest http) {
        ShortUrl u = service.create(req.originalUrl(), req.customCode(), req.expiresAt());
        return ResponseEntity.status(HttpStatus.CREATED).body(UrlResponse.of(u, baseUrl(http)));
    }

    @GetMapping("/api/urls")
    public List<UrlResponse> list(HttpServletRequest http) {
        String base = baseUrl(http);
        return service.list().stream().map(u -> UrlResponse.of(u, base)).toList();
    }

    @GetMapping("/api/urls/{code}")
    public UrlResponse get(@PathVariable String code, HttpServletRequest http) {
        return UrlResponse.of(service.get(code), baseUrl(http));
    }

    @GetMapping("/api/urls/{code}/analytics")
    public Map<String, Object> analytics(@PathVariable String code) {
        ShortUrl u = service.get(code);
        List<ClickEvent> events = service.analytics(code);
        return Map.of("shortCode", code, "clickCount", u.getClickCount(),
                "events", events.stream().map(e -> Map.of(
                        "clickedAt", e.getClickedAt().toString(),
                        "userAgent", e.getUserAgent() == null ? "" : e.getUserAgent(),
                        "referer", e.getReferer() == null ? "" : e.getReferer())).toList());
    }

    @DeleteMapping("/api/urls/expired")
    public java.util.Map<String, Object> purgeExpired() {
        return java.util.Map.of("purged", service.purgeExpired());
    }

    @GetMapping("/api/urls/{code}/analytics/summary")
    public java.util.Map<String, Object> analyticsSummary(@PathVariable String code) {
        return service.analyticsSummary(code);
    }

    @DeleteMapping("/api/urls/{code}")
    @ResponseStatus(HttpStatus.NO_CONTENT)
    public void delete(@PathVariable String code) { service.delete(code); }

    /** Redirect: 302 to original URL, 410 if expired, 404 if unknown/inactive. */
    @GetMapping("/{code}")
    public ResponseEntity<Void> redirect(@PathVariable String code, HttpServletRequest http) {
        ShortUrl u = service.resolveAndRecordClick(code,
                http.getHeader("User-Agent"), http.getHeader("Referer"));
        return ResponseEntity.status(HttpStatus.FOUND).location(URI.create(u.getOriginalUrl())).build();
    }
}
