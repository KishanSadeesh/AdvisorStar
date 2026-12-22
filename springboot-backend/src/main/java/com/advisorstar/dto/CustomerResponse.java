package com.advisorstar.dto;

import java.time.LocalDate;

import com.advisorstar.entity.Customer;

import lombok.AllArgsConstructor;
import lombok.Builder;
import lombok.Getter;
import lombok.NoArgsConstructor;
import lombok.Setter;

@Getter
@Setter
@NoArgsConstructor
@AllArgsConstructor
@Builder
public class CustomerResponse {

    private Long id;
    private String name;
    private LocalDate dateOfBirth;
    private Integer age;
    private String gender;
    private String city;
    private String pincode;
    private String customerType;
    private String ped;
    private String surgeryHistory;
    private Boolean existingInsurance;
    private Long existingSumInsured;
    private Long annualPremiumBudget;

    public static CustomerResponse fromEntity(Customer customer) {
        return CustomerResponse.builder()
                .id(customer.getId())
                .name(customer.getName())
                .dateOfBirth(customer.getDateOfBirth())
                .age(customer.getAge())
                .gender(customer.getGender())
                .city(customer.getCity())
                .pincode(customer.getPincode())
                .customerType(customer.getCustomerType())
                .ped(customer.getPed())
                .surgeryHistory(customer.getSurgeryHistory())
                .existingInsurance(Boolean.TRUE.equals(customer.getExistingInsurance()))
                .existingSumInsured(customer.getExistingSumInsured())
                .annualPremiumBudget(customer.getAnnualPremiumBudget())
                .build();
    }
}
