package com.advisorstar.controller;

import java.util.List;
import java.util.Set;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestHeader;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.server.ResponseStatusException;

import lombok.RequiredArgsConstructor;

import com.advisorstar.dto.CustomerResponse;
import com.advisorstar.service.CustomerService;

@RestController
@RequestMapping("/internal/customers")
@RequiredArgsConstructor
public class InternalCustomerController {

    private static final Set<String> ALLOWED_ROLES = Set.of("advisor", "senior_advisor", "underwriter", "admin");

    private final CustomerService service;

    @Value("${internal.api.key:}")
    private String internalApiKey;

    private void authorize(String apiKeyHeader, String roleHeader) {
        if (internalApiKey != null && !internalApiKey.isBlank()) {
            if (apiKeyHeader == null || !internalApiKey.equals(apiKeyHeader)) {
                throw new ResponseStatusException(HttpStatus.UNAUTHORIZED, "Invalid or missing X-Internal-Api-Key");
            }
        }
        String role = (roleHeader == null || roleHeader.isBlank()) ? "advisor" : roleHeader.trim().toLowerCase();
        if (!ALLOWED_ROLES.contains(role)) {
            throw new ResponseStatusException(HttpStatus.FORBIDDEN, "Role not authorized: " + role);
        }
    }

    @GetMapping("/{id}")
    public CustomerResponse getById(
            @PathVariable Long id,
            @RequestHeader(value = "X-Internal-Api-Key", required = false) String apiKey,
            @RequestHeader(value = "X-Advisor-Role", required = false) String role) {
        authorize(apiKey, role);
        return service.getCustomer(id);
    }

    @GetMapping("/search")
    public List<CustomerResponse> search(
            @RequestParam String name,
            @RequestHeader(value = "X-Internal-Api-Key", required = false) String apiKey,
            @RequestHeader(value = "X-Advisor-Role", required = false) String role) {
        authorize(apiKey, role);
        return service.searchByName(name);
    }
}
