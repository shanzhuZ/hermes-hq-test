package com.hermeshq.task.controller;

import com.hermeshq.task.service.DialoguesQueryService;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.server.ResponseStatusException;

import java.util.LinkedHashMap;
import java.util.Map;

/**
 * 对话相关接口（契约对齐 hermes-xa {@code /api/dialogues*}）。
 * <p>
 * 前端若经网关访问，路径常为 {@code /agent/api/dialogues*}，后端映射仍是 {@code /api/dialogues*}。
 */
@RestController
@RequestMapping("/api")
public class DialoguesApiController {

    @Autowired
    private DialoguesQueryService dialoguesQueryService;

    /**
     * 历史对话业务类型枚举（含条数，供前端 Tab）。
     */
    @GetMapping("/dialogues/types")
    public ResponseEntity<?> listDialogueTypes() {
        try {
            return ResponseEntity.ok(dialoguesQueryService.listDialogueTypes());
        } catch (Exception e) {
            return error(HttpStatus.INTERNAL_SERVER_ERROR, "list_dialogue_types_failed", e.getMessage());
        }
    }

    /**
     * 历史对话分页（每个 task 折叠一条）。
     * <p>
     * query: page, pageSize, taskType（collect|expand|verify|report|excel|custom 或 account_*）
     */
    @GetMapping("/dialogues")
    public ResponseEntity<?> listDialogues(
            @RequestParam(value = "page", defaultValue = "1") int page,
            @RequestParam(value = "pageSize", defaultValue = "20") int pageSize,
            @RequestParam(value = "taskType", required = false) String taskType) {
        try {
            return ResponseEntity.ok(dialoguesQueryService.listDialogues(page, pageSize, taskType));
        } catch (ResponseStatusException e) {
            HttpStatus status = e.getStatus();
            String reason = e.getReason() == null ? status.getReasonPhrase() : e.getReason();
            Map<String, Object> err = new LinkedHashMap<String, Object>();
            err.put("error", reason);
            if ("invalid_taskType".equals(reason)) {
                err.put("hint", "支持 collect/expand/verify/report/excel 或 account_*");
            } else if (reason != null && reason.startsWith("excel_batch_list_failed")) {
                err.put("hint", "请确认已执行 sql/028_xw_batch_excel.sql");
            }
            return ResponseEntity.status(status).body(err);
        } catch (Exception e) {
            return error(HttpStatus.INTERNAL_SERVER_ERROR, "list_dialogues_failed", e.getMessage());
        }
    }

    private static ResponseEntity<Map<String, Object>> error(HttpStatus status, String error, String detail) {
        Map<String, Object> body = new LinkedHashMap<String, Object>();
        body.put("error", error);
        body.put("detail", detail);
        return ResponseEntity.status(status).body(body);
    }
}
