package com.advisorstar.controller;

import java.util.Map;

import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.web.bind.annotation.*;

import com.advisorstar.dto.ChatRequest;
import com.advisorstar.service.AIService;

@RestController
@RequestMapping("/api")
@CrossOrigin(origins = "*")
public class ChatController {

    @Autowired
    private AIService aiService;

    @PostMapping("/chat")
    public Map<String, Object> askQuestion(@RequestBody ChatRequest request) {
        return aiService.askAI(request);
    }
}
