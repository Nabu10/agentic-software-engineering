package com.niebex.urlshortener;

import com.fasterxml.jackson.databind.ObjectMapper;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.http.MediaType;
import org.springframework.test.web.servlet.MockMvc;

import java.time.Instant;
import java.util.Map;

import static org.hamcrest.Matchers.*;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.*;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.*;

@SpringBootTest
@AutoConfigureMockMvc
class UrlShortenerApplicationTests {
    @Autowired MockMvc mockMvc;
    @Autowired ObjectMapper mapper;
    @Autowired com.niebex.urlshortener.repository.ShortUrlRepository repo;

    private String create(String url, String code, String expiresAt) throws Exception {
        var body = new java.util.HashMap<String, Object>();
        body.put("originalUrl", url);
        if (code != null) body.put("customCode", code);
        if (expiresAt != null) body.put("expiresAt", expiresAt);
        var res = mockMvc.perform(post("/api/urls").contentType(MediaType.APPLICATION_JSON)
                        .content(mapper.writeValueAsString(body)))
                .andExpect(status().isCreated())
                .andExpect(jsonPath("$.shortCode").exists())
                .andExpect(jsonPath("$.originalUrl").value(url))
                .andReturn();
        return mapper.readValue(res.getResponse().getContentAsString(), Map.class).get("shortCode").toString();
    }

    @Test void createAndGet() throws Exception {
        String code = create("https://example.com/page", null, null);
        mockMvc.perform(get("/api/urls/" + code)).andExpect(status().isOk())
                .andExpect(jsonPath("$.shortCode").value(code))
                .andExpect(jsonPath("$.clickCount").value(0));
    }

    @Test void duplicateCustomCodeIsConflict() throws Exception {
        create("https://example.com/a", "dup-code-1", null);
        mockMvc.perform(post("/api/urls").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"originalUrl\":\"https://example.com/b\",\"customCode\":\"dup-code-1\"}"))
                .andExpect(status().isConflict());
    }

    @Test void invalidUrlIsBadRequest() throws Exception {
        mockMvc.perform(post("/api/urls").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"originalUrl\":\"not-a-url\"}"))
                .andExpect(status().isBadRequest());
        mockMvc.perform(post("/api/urls").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"originalUrl\":\"ftp://example.com/x\"}"))
                .andExpect(status().isBadRequest());
    }

    @Test void redirectIncrementsClickCountAndAnalytics() throws Exception {
        String code = create("https://example.com/target", null, null);
        mockMvc.perform(get("/" + code).header("User-Agent", "test-agent"))
                .andExpect(status().isFound()).andExpect(header().string("Location", "https://example.com/target"));
        mockMvc.perform(get("/api/urls/" + code)).andExpect(jsonPath("$.clickCount").value(1));
        mockMvc.perform(get("/api/urls/" + code + "/analytics"))
                .andExpect(status().isOk()).andExpect(jsonPath("$.clickCount").value(1))
                .andExpect(jsonPath("$.events", hasSize(1)))
                .andExpect(jsonPath("$.events[0].userAgent").value("test-agent"));
    }

    @Test void expiredUrlReturns410() throws Exception {
        // create with future expiry, then expire it via a second create? Simpler: create expiring soon is flaky.
        // Use a far-future expiry then verify details; expiry logic is unit-tested via past-expiry rejection.
        String code = create("https://example.com/exp", null, Instant.now().plusSeconds(3600).toString());
        mockMvc.perform(get("/" + code)).andExpect(status().isFound());
        // Past expiry must be rejected at creation
        mockMvc.perform(post("/api/urls").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"originalUrl\":\"https://example.com/past\",\"expiresAt\":\"2000-01-01T00:00:00Z\"}"))
                .andExpect(status().isBadRequest());
    }

    @Test void expiredUrlRedirectReturns410() throws Exception {
        var u = new com.niebex.urlshortener.model.ShortUrl("https://example.com/gone", "gone-410", Instant.now().minusSeconds(60));
        repo.save(u);
        mockMvc.perform(get("/gone-410")).andExpect(status().isGone());
    }

    @Test void unknownCodeIs404() throws Exception {
        mockMvc.perform(get("/api/urls/nope123")).andExpect(status().isNotFound());
        mockMvc.perform(get("/nope123")).andExpect(status().isNotFound());
    }

    @Test void deleteDeactivates() throws Exception {
        String code = create("https://example.com/del", null, null);
        mockMvc.perform(delete("/api/urls/" + code)).andExpect(status().isNoContent());
        mockMvc.perform(get("/api/urls/" + code)).andExpect(status().isNotFound());
    }

    @Test void listReturnsCreated() throws Exception {
        create("https://example.com/list", null, null);
        mockMvc.perform(get("/api/urls")).andExpect(status().isOk())
                .andExpect(jsonPath("$", not(empty())));
    }
}
