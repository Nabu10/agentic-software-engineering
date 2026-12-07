package com.niebex.urlshortener.model;

import jakarta.persistence.*;
import java.time.Instant;

@Entity
@Table(name = "short_urls", indexes = @Index(name = "idx_short_code", columnList = "short_code", unique = true))
public class ShortUrl {
    @Id @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @Column(name = "original_url", nullable = false, length = 2048)
    private String originalUrl;

    @Column(name = "short_code", nullable = false, unique = true, length = 64)
    private String shortCode;

    @Column(name = "created_at", nullable = false)
    private Instant createdAt = Instant.now();

    @Column(name = "expires_at")
    private Instant expiresAt;

    @Column(name = "click_count", nullable = false)
    private long clickCount = 0;

    @Column(name = "active", nullable = false)
    private boolean active = true;

    public ShortUrl() {}
    public ShortUrl(String originalUrl, String shortCode, Instant expiresAt) {
        this.originalUrl = originalUrl; this.shortCode = shortCode; this.expiresAt = expiresAt;
    }
    public boolean isExpired() { return expiresAt != null && Instant.now().isAfter(expiresAt); }
    public Long getId() { return id; }
    public String getOriginalUrl() { return originalUrl; }
    public void setOriginalUrl(String v) { originalUrl = v; }
    public String getShortCode() { return shortCode; }
    public void setShortCode(String v) { shortCode = v; }
    public Instant getCreatedAt() { return createdAt; }
    public void setCreatedAt(Instant v) { createdAt = v; }
    public Instant getExpiresAt() { return expiresAt; }
    public void setExpiresAt(Instant v) { expiresAt = v; }
    public long getClickCount() { return clickCount; }
    public void setClickCount(long v) { clickCount = v; }
    public boolean isActive() { return active; }
    public void setActive(boolean v) { active = v; }
}
