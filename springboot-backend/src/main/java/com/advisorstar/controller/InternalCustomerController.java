package com.advisorstar.controller;

import java.util.List;

import org.springframework.web.bind.annotation.*;

import lombok.RequiredArgsConstructor;

import com.advisorstar.entity.Customer;
import com.advisorstar.service.CustomerService;

@RestController
@RequestMapping("/internal/customers")
@CrossOrigin(origins = "*")
@RequiredArgsConstructor
public class InternalCustomerController {

    private final CustomerService service;

    @GetMapping("/search")
    public List<Customer> search(@RequestParam String name) {
        return service.searchByName(name);
    }
}
