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

    public AIService(@Value("${ai.service.url:http://localhost:8000}") String aiServiceUrl) {
        SimpleClientHttpRequestFactory factory = new SimpleClientHttpRequestFactory();
        factory.setConnectTimeout(5000);
        factory.setReadTimeout(60000);

        this.restClient = RestClient.builder()
                .baseUrl(aiServiceUrl)
                .requestFactory(factory)
                .build();
    }

    public Map<String, Object> askAI(ChatRequest request) {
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

        return restClient.post()
                .uri("/api/chat")
                .contentType(MediaType.APPLICATION_JSON)
                .body(payload)
                .retrieve()
                .body(new ParameterizedTypeReference<Map<String, Object>>() {});
    }
}
