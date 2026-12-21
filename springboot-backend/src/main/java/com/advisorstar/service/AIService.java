package com.advisorstar.service;

import java.util.HashMap;
import java.util.Map;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.core.ParameterizedTypeReference;
import org.springframework.http.MediaType;
import org.springframework.http.client.SimpleClientHttpRequestFactory;
import org.springframework.stereotype.Service;
import org.springframework.web.client.RestClient;

import com.advisorstar.dto.ChatRequest;

@Service
public class AIService {

    private final RestClient restClient;
    private final String internalApiKey;

    public AIService(
            @Value("${ai.service.url:http://localhost:8000}") String aiServiceUrl,
            @Value("${internal.api.key:}") String internalApiKey) {
        this.internalApiKey = internalApiKey != null ? internalApiKey.trim() : "";

        SimpleClientHttpRequestFactory factory = new SimpleClientHttpRequestFactory();
        factory.setConnectTimeout(5000);
        factory.setReadTimeout(60000);

        this.restClient = RestClient.builder()
                .baseUrl(aiServiceUrl)
                .requestFactory(factory)
                .build();
    }

    public Map<String, Object> askAI(ChatRequest request, String advisorIdHeader, String advisorRoleHeader) {
        Map<String, Object> payload = new HashMap<>();
        payload.put("question", request.getQuestion() != null ? request.getQuestion() : "");
        if (request.getThreadId() != null) {
            payload.put("thread_id", request.getThreadId());
        }
        if (request.getResume() != null) {
            payload.put("resume", request.getResume());
        }
        if (request.getMode() != null) {
            payload.put("mode", request.getMode());
        }
        if (request.getCustomerId() != null) {
            payload.put("customer_id", request.getCustomerId());
        }

        String advisorId = request.getAdvisorId() != null && !request.getAdvisorId().isBlank()
                ? request.getAdvisorId()
                : (advisorIdHeader != null && !advisorIdHeader.isBlank() ? advisorIdHeader : "default-advisor");
        String advisorRole = request.getAdvisorRole() != null && !request.getAdvisorRole().isBlank()
                ? request.getAdvisorRole()
                : (advisorRoleHeader != null && !advisorRoleHeader.isBlank() ? advisorRoleHeader : "advisor");

        payload.put("advisor_id", advisorId);
        payload.put("advisor_role", advisorRole);

        var spec = restClient.post()
                .uri("/api/chat")
                .contentType(MediaType.APPLICATION_JSON)
                .header("X-Advisor-Id", advisorId)
                .header("X-Advisor-Role", advisorRole);

        if (!internalApiKey.isEmpty()) {
            spec = spec.header("X-Internal-Api-Key", internalApiKey);
        }

        return spec.body(payload)
                .retrieve()
                .body(new ParameterizedTypeReference<Map<String, Object>>() {});
    }
}
