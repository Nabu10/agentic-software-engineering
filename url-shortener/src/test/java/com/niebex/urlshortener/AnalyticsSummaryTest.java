package com.niebex.urlshortener;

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
                        .content("{\"originalUrl\":\"https://example.com/summary\",\"customCode\":\"sum-1\"}"))
                .andExpect(status().isCreated()).andReturn();
        mockMvc.perform(get("/sum-1")).andExpect(status().isFound());
        mockMvc.perform(get("/api/urls/sum-1/analytics/summary")).andExpect(status().isOk())
                .andExpect(jsonPath("$.clickCount").value(1))
                .andExpect(jsonPath("$.eventsRecorded").value(1))
                .andExpect(jsonPath("$.lastClickedAt").exists());
    }
}
