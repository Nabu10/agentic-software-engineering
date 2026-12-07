package com.niebex.urlshortener.repository;

import com.niebex.urlshortener.model.ClickEvent;
import org.springframework.data.jpa.repository.JpaRepository;
import java.util.List;

public interface ClickEventRepository extends JpaRepository<ClickEvent, Long> {
    List<ClickEvent> findByShortCodeOrderByClickedAtDesc(String shortCode);
    long countByShortCode(String shortCode);
}
