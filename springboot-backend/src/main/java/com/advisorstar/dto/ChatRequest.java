package com.advisorstar.dto;

import com.fasterxml.jackson.annotation.JsonProperty;

public class ChatRequest {

    private String question = "";

    @JsonProperty("thread_id")
    private String threadId;

    private Object resume;

    private String mode;

    @JsonProperty("advisor_id")
    private String advisorId;

    @JsonProperty("advisor_role")
    private String advisorRole;

    @JsonProperty("customer_id")
    private Long customerId;

    public String getQuestion() {
        return question;
    }

    public void setQuestion(String question) {
        this.question = question;
    }

    public String getThreadId() {
        return threadId;
    }

    public void setThreadId(String threadId) {
        this.threadId = threadId;
    }

    public Object getResume() {
        return resume;
    }

    public void setResume(Object resume) {
        this.resume = resume;
    }

    public String getMode() {
        return mode;
    }

    public void setMode(String mode) {
        this.mode = mode;
    }

    public String getAdvisorId() {
        return advisorId;
    }

    public void setAdvisorId(String advisorId) {
        this.advisorId = advisorId;
    }

    public String getAdvisorRole() {
        return advisorRole;
    }

    public void setAdvisorRole(String advisorRole) {
        this.advisorRole = advisorRole;
    }

    public Long getCustomerId() {
        return customerId;
    }

    public void setCustomerId(Long customerId) {
        this.customerId = customerId;
    }
}
