package com.advisorstar.service;

import java.util.List;

import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.web.server.ResponseStatusException;

import lombok.RequiredArgsConstructor;

import com.advisorstar.dto.CustomerRequest;
import com.advisorstar.dto.CustomerResponse;
import com.advisorstar.entity.Customer;
import com.advisorstar.repository.CustomerRepository;

@Service
@RequiredArgsConstructor
public class CustomerService {

    private final CustomerRepository repository;

    public List<CustomerResponse> getAllCustomers() {
        return repository.findAll().stream()
                .map(CustomerResponse::fromEntity)
                .toList();
    }

    public CustomerResponse getCustomer(Long id) {
        return CustomerResponse.fromEntity(findEntityById(id));
    }

    public CustomerResponse create(CustomerRequest request) {
        Customer customer = new Customer();
        applyRequest(customer, request);
        return CustomerResponse.fromEntity(repository.save(customer));
    }

    public CustomerResponse update(Long id, CustomerRequest request) {
        Customer customer = findEntityById(id);
        applyRequest(customer, request);
        return CustomerResponse.fromEntity(repository.save(customer));
    }

    public List<CustomerResponse> searchByName(String name) {
        return repository.findByNameContainingIgnoreCase(name).stream()
                .map(CustomerResponse::fromEntity)
                .toList();
    }

    private Customer findEntityById(Long id) {
        return repository.findById(id)
                .orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "Customer not found: " + id));
    }

    private void applyRequest(Customer customer, CustomerRequest request) {
        customer.setName(request.getName().trim());
        customer.setDateOfBirth(request.getDateOfBirth());
        customer.setGender(normalizeOptional(request.getGender()));
        customer.setCity(request.getCity().trim());
        customer.setPincode(request.getPincode().trim());
        customer.setCustomerType(request.getCustomerType().trim().toLowerCase());
        String ped = normalizeOptional(request.getPed());
        customer.setPed(ped != null ? ped : "None");
        customer.setSurgeryHistory(normalizeOptional(request.getSurgeryHistory()));
        boolean hasExisting = Boolean.TRUE.equals(request.getExistingInsurance());
        customer.setExistingInsurance(hasExisting);
        customer.setExistingSumInsured(hasExisting ? request.getExistingSumInsured() : null);
        customer.setAnnualPremiumBudget(request.getAnnualPremiumBudget());
    }

    private String normalizeOptional(String value) {
        if (value == null) {
            return null;
        }
        String trimmed = value.trim();
        return trimmed.isEmpty() ? null : trimmed;
    }
}
