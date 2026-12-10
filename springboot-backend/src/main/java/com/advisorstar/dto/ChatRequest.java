package com.advisorstar.dto;

import com.fasterxml.jackson.annotation.JsonProperty;

public class ChatRequest {

    private String question = "";

    @JsonProperty("thread_id")
    private String threadId;

    private Object resume;

    private String mode;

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
}
