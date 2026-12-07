package com.niebex.urlshortener;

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
                        .content("{\"originalUrl\":\"https://example.com/default-exp\"}"))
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
