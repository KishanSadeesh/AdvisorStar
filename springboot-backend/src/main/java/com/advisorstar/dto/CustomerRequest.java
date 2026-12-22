package com.advisorstar.dto;

import java.time.LocalDate;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Past;
import jakarta.validation.constraints.Pattern;
import jakarta.validation.constraints.Positive;

import lombok.AllArgsConstructor;
import lombok.Getter;
import lombok.NoArgsConstructor;
import lombok.Setter;

@Getter
@Setter
@NoArgsConstructor
@AllArgsConstructor
public class CustomerRequest {

    @NotBlank(message = "Name is required")
    private String name;

    @NotNull(message = "Date of birth is required")
    @Past(message = "Date of birth must be in the past")
    private LocalDate dateOfBirth;

    private String gender;

    @NotBlank(message = "City is required")
    private String city;

    @NotBlank(message = "Pincode is required")
    @Pattern(regexp = "^\\d{6}$", message = "Pincode must be a 6-digit number")
    private String pincode;

    @NotBlank(message = "Customer type is required")
    @Pattern(regexp = "(?i)^(individual|family)$", message = "Customer type must be 'individual' or 'family'")
    private String customerType;

    private String ped;

    private String surgeryHistory;

    private Boolean existingInsurance = Boolean.FALSE;

    @Positive(message = "Existing sum insured must be greater than zero")
    private Long existingSumInsured;

    @NotNull(message = "Annual premium budget is required")
    @Positive(message = "Annual premium budget must be greater than zero")
    private Long annualPremiumBudget;
}
