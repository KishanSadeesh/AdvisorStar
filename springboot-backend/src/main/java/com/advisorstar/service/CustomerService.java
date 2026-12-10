package com.advisorstar.service;

import java.util.List;

import org.springframework.stereotype.Service;

import lombok.RequiredArgsConstructor;

import com.advisorstar.entity.Customer;
import com.advisorstar.repository.CustomerRepository;

@Service
@RequiredArgsConstructor
public class CustomerService {

    private final CustomerRepository repository;

    public List<Customer> getAllCustomers() {
        return repository.findAll();
    }

    public Customer getCustomer(Long id) {
        return repository.findById(id).orElseThrow();
    }

    public Customer save(Customer customer) {
        return repository.save(customer);
    }

    public List<Customer> searchByName(String name) {
        return repository.findByNameContainingIgnoreCase(name);
    }
}
