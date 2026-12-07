package com.niebex.urlshortener.model;

import jakarta.persistence.*;
import java.time.Instant;

@Entity
@Table(name = "click_events")
public class ClickEvent {
    @Id @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;
    @Column(name = "short_code", nullable = false, length = 64)
    private String shortCode;
    @Column(name = "clicked_at", nullable = false)
    private Instant clickedAt = Instant.now();
    @Column(name = "user_agent", length = 512)
    private String userAgent;
    @Column(name = "referer", length = 1024)
    private String referer;

    public ClickEvent() {}
    public ClickEvent(String shortCode, String userAgent, String referer) {
        this.shortCode = shortCode; this.userAgent = userAgent; this.referer = referer;
    }
    public Long getId() { return id; }
    public String getShortCode() { return shortCode; }
    public Instant getClickedAt() { return clickedAt; }
    public String getUserAgent() { return userAgent; }
    public String getReferer() { return referer; }
}
