package com.advisorstar.controller;

import java.util.Map;

import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestHeader;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import lombok.RequiredArgsConstructor;

import com.advisorstar.dto.ChatRequest;
import com.advisorstar.service.AIService;

@RestController
@RequestMapping("/api")
@RequiredArgsConstructor
public class ChatController {

    private final AIService aiService;

    @PostMapping("/chat")
    public Map<String, Object> askQuestion(
            @RequestBody ChatRequest request,
            @RequestHeader(value = "X-Advisor-Id", required = false) String advisorId,
            @RequestHeader(value = "X-Advisor-Role", required = false) String advisorRole) {
        return aiService.askAI(request, advisorId, advisorRole);
    }
}
