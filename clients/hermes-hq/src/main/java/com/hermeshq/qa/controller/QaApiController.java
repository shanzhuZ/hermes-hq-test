package com.hermeshq.qa.controller;

import com.hermeshq.qa.service.QaChatService;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.servlet.mvc.method.annotation.SseEmitter;

import java.util.LinkedHashMap;
import java.util.Map;

/**
 * 问答 API：
 * <ul>
 *   <li>新建对话 → 向 Hermes 申请 session</li>
 *   <li>唯一问答入口 → 同 session 多轮流式</li>
 *   <li>详情 → 按 sessionId 查多轮</li>
 * </ul>
 */
@RestController
@RequestMapping("/api/qa")
public class QaApiController {

    @Autowired
    private QaChatService qaChatService;

    /**
     * 新建对话：向 Hermes 申请 session，并落业务 session。
     * <p>
     * 前端点击「新加对话」时调用；可选 body.title。
     */
    @PostMapping("/sessions")
    public ResponseEntity<Map<String, Object>> createSession(@RequestBody(required = false) Map<String, Object> req) {
        String title = firstNonBlank(req, "title", "name");
        try {
            return ResponseEntity.status(HttpStatus.CREATED).body(qaChatService.createSession(title));
        } catch (Exception e) {
            Map<String, Object> err = new LinkedHashMap<String, Object>();
            err.put("error", "create_session_failed");
            err.put("detail", e.getMessage());
            return ResponseEntity.status(HttpStatus.INTERNAL_SERVER_ERROR).body(err);
        }
    }

    /**
     * 唯一问答接口：同 session 多轮，SSE 流式返回。
     * <p>
     * body: sessionId（必填）, message（必填）
     * <p>
     * SSE：meta / delta / tool / error / done
     */
    @PostMapping(value = "/chat", produces = MediaType.TEXT_EVENT_STREAM_VALUE)
    public Object chat(@RequestBody Map<String, Object> req) {
        String message = firstNonBlank(req, "message", "input", "question");
        String sessionId = firstNonBlank(req, "sessionId", "session_id");
        if (sessionId.isEmpty()) {
            Map<String, Object> err = new LinkedHashMap<String, Object>();
            err.put("error", "sessionId_required");
            err.put("hint", "请先 POST /api/qa/sessions 新建对话");
            return ResponseEntity.badRequest().body(err);
        }
        if (message.isEmpty()) {
            Map<String, Object> err = new LinkedHashMap<String, Object>();
            err.put("error", "message_required");
            return ResponseEntity.badRequest().body(err);
        }
        try {
            SseEmitter emitter = qaChatService.chat(sessionId, message);
            return emitter;
        } catch (IllegalArgumentException e) {
            Map<String, Object> err = new LinkedHashMap<String, Object>();
            err.put("error", e.getMessage());
            return ResponseEntity.badRequest().body(err);
        } catch (IllegalStateException e) {
            Map<String, Object> err = new LinkedHashMap<String, Object>();
            err.put("error", e.getMessage());
            return ResponseEntity.status(HttpStatus.CONFLICT).body(err);
        } catch (Exception e) {
            Map<String, Object> err = new LinkedHashMap<String, Object>();
            err.put("error", "qa_chat_failed");
            err.put("detail", e.getMessage());
            return ResponseEntity.status(HttpStatus.INTERNAL_SERVER_ERROR).body(err);
        }
    }

    /**
     * 会话详情（按 sessionId）：会话信息 + 多轮问答列表。
     */
    @GetMapping("/sessions/{sessionId}")
    public ResponseEntity<Map<String, Object>> getSessionDetail(@PathVariable String sessionId) {
        try {
            Map<String, Object> body = qaChatService.getSessionDetail(sessionId);
            if (body == null) {
                Map<String, Object> err = new LinkedHashMap<String, Object>();
                err.put("error", "session_not_found");
                return ResponseEntity.status(HttpStatus.NOT_FOUND).body(err);
            }
            return ResponseEntity.ok(body);
        } catch (Exception e) {
            Map<String, Object> err = new LinkedHashMap<String, Object>();
            err.put("error", "session_detail_failed");
            err.put("detail", e.getMessage());
            return ResponseEntity.status(HttpStatus.INTERNAL_SERVER_ERROR).body(err);
        }
    }

    private static String firstNonBlank(Map<String, Object> req, String... keys) {
        if (req == null) {
            return "";
        }
        for (String key : keys) {
            Object v = req.get(key);
            if (v == null) {
                continue;
            }
            String s = String.valueOf(v).trim();
            if (!s.isEmpty() && !"null".equalsIgnoreCase(s)) {
                return s;
            }
        }
        return "";
    }
}
