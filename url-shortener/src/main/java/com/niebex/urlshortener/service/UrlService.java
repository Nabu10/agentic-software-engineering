package com.niebex.urlshortener.service;

import com.niebex.urlshortener.exception.*;
import com.niebex.urlshortener.model.ClickEvent;
import com.niebex.urlshortener.model.ShortUrl;
import com.niebex.urlshortener.repository.ClickEventRepository;
import com.niebex.urlshortener.repository.ShortUrlRepository;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.net.URI;
import java.security.SecureRandom;
import java.time.Instant;
import java.time.temporal.ChronoUnit;
import org.springframework.beans.factory.annotation.Value;
import java.util.List;
import java.util.Optional;

@Service
public class UrlService {
    private static final String ALPHABET = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789";
    private final ShortUrlRepository urls;
    private final ClickEventRepository clicks;
    private final SecureRandom random = new SecureRandom();

    @Value("${app.url.default-expiry-days:30}")
    private int defaultExpiryDays = 30;

    public UrlService(ShortUrlRepository urls, ClickEventRepository clicks) {
        this.urls = urls; this.clicks = clicks;
    }

    public static boolean isValidUrl(String url) {
        if (url == null || url.isBlank() || url.length() > 2048) return false;
        try {
            URI u = new URI(url);
            String scheme = u.getScheme();
            return ("http".equalsIgnoreCase(scheme) || "https".equalsIgnoreCase(scheme)) && u.getHost() != null;
        } catch (Exception e) { return false; }
    }

    @Transactional
    public ShortUrl create(String originalUrl, String customCode, Instant expiresAt) {
        if (!isValidUrl(originalUrl)) throw new InvalidUrlException("originalUrl must be a valid http(s) URL");
        if (expiresAt != null && expiresAt.isBefore(Instant.now())) throw new InvalidUrlException("expiresAt must be in the future");
        if (expiresAt == null && defaultExpiryDays > 0) expiresAt = Instant.now().plus(defaultExpiryDays, ChronoUnit.DAYS);
        String code;
        if (customCode != null && !customCode.isBlank()) {
            if (!customCode.matches("[A-Za-z0-9_-]{3,64}")) throw new InvalidUrlException("customCode must be 3-64 chars [A-Za-z0-9_-]");
            if (urls.existsByShortCode(customCode)) throw new DuplicateCodeException("short code already exists: " + customCode);
            code = customCode;
        } else {
            do { code = generateCode(7); } while (urls.existsByShortCode(code));
        }
        return urls.save(new ShortUrl(originalUrl, code, expiresAt));
    }

    private String generateCode(int len) {
        StringBuilder sb = new StringBuilder(len);
        for (int i = 0; i < len; i++) sb.append(ALPHABET.charAt(random.nextInt(ALPHABET.length())));
        return sb.toString();
    }

    public ShortUrl get(String code) {
        return urls.findByShortCode(code).filter(ShortUrl::isActive)
                .orElseThrow(() -> new NotFoundException("short URL not found: " + code));
    }

    public List<ShortUrl> list() { return urls.findAll(); }

    /** Resolve for redirect: throws ExpiredUrlException (410) or NotFoundException. Records the click. */
    @Transactional
    public ShortUrl resolveAndRecordClick(String code, String userAgent, String referer) {
        ShortUrl url = get(code);
        if (url.isExpired()) throw new ExpiredUrlException("short URL expired: " + code);
        url.setClickCount(url.getClickCount() + 1);
        urls.save(url);
        clicks.save(new ClickEvent(code, userAgent, referer));
        return url;
    }

    /** Analytics summary: total clicks + most recent click, for the dashboard. */
    public java.util.Map<String, Object> analyticsSummary(String code) {
        ShortUrl u = get(code);
        java.util.List<ClickEvent> events = clicks.findByShortCodeOrderByClickedAtDesc(code);
        return java.util.Map.of("shortCode", code, "clickCount", u.getClickCount(),
                "lastClickedAt", events.isEmpty() ? null : events.get(0).getClickedAt().toString(),
                "eventsRecorded", events.size());
    }

    public List<ClickEvent> analytics(String code) {
        get(code); // 404 if unknown/inactive
        return clicks.findByShortCodeOrderByClickedAtDesc(code);
    }

    /** Deactivate all expired URLs; returns how many were purged. */
    @Transactional
    public long purgeExpired() {
        java.util.List<ShortUrl> expired = urls.findAll().stream()
                .filter(u -> u.isActive() && u.isExpired()).toList();
        expired.forEach(u -> u.setActive(false));
        urls.saveAll(expired);
        return expired.size();
    }

    @Transactional
    public void delete(String code) {
        ShortUrl url = get(code);
        url.setActive(false);
        urls.save(url);
    }
}
