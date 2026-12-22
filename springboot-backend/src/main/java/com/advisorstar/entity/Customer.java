package com.advisorstar.entity;

import java.time.LocalDate;
import java.time.Period;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.GeneratedValue;
import jakarta.persistence.GenerationType;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import jakarta.persistence.Transient;

import lombok.AllArgsConstructor;
import lombok.Getter;
import lombok.NoArgsConstructor;
import lombok.Setter;

@Entity
@Table(name = "customers")
@Getter
@Setter
@NoArgsConstructor
@AllArgsConstructor
public class Customer {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    private String name;

    @Column(name = "date_of_birth")
    private LocalDate dateOfBirth;

    private String gender;

    private String city;

    @Column(length = 10)
    private String pincode;

    @Column(name = "customer_type", length = 20)
    private String customerType;

    private String ped;

    @Column(name = "surgery_history")
    private String surgeryHistory;

    @Column(name = "existing_insurance", nullable = false)
    private Boolean existingInsurance = Boolean.FALSE;

    @Column(name = "existing_sum_insured")
    private Long existingSumInsured;

    @Column(name = "annual_premium_budget")
    private Long annualPremiumBudget;

    @Transient
    public Integer getAge() {
        if (dateOfBirth == null) {
            return null;
        }
        int years = Period.between(dateOfBirth, LocalDate.now()).getYears();
        return Math.max(0, years);
    }
}
