package com.hermeshq.common;

/**
 * 通用响应体（对齐 hermes-xa {@code com.example.aw.entity.Result}）。
 */
public class Result {

    private Integer code;
    private String message;
    private Integer totalCount;
    private Integer totalPage;
    private Object records;

    public Result() {
    }

    public Result(Integer code, String message, Integer totalCount, Integer totalPage, Object records) {
        this.code = code;
        this.message = message;
        this.totalCount = totalCount;
        this.totalPage = totalPage;
        this.records = records;
    }

    public Integer getCode() {
        return code;
    }

    public void setCode(Integer code) {
        this.code = code;
    }

    public String getMessage() {
        return message;
    }

    public void setMessage(String message) {
        this.message = message;
    }

    public Integer getTotalCount() {
        return totalCount;
    }

    public void setTotalCount(Integer totalCount) {
        this.totalCount = totalCount;
    }

    public Integer getTotalPage() {
        return totalPage;
    }

    public void setTotalPage(Integer totalPage) {
        this.totalPage = totalPage;
    }

    public Object getRecords() {
        return records;
    }

    public void setRecords(Object records) {
        this.records = records;
    }
}
