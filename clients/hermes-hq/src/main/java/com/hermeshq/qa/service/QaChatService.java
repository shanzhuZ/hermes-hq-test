package com.hermeshq.qa.service;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.hermeshq.gateway.HermesGatewayClient;
import com.hermeshq.gateway.StreamChatListener;
import com.hermeshq.qa.mapper.XwQaTurnMapper;
import com.hermeshq.task.mapper.XwTaskMapper;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Service;
import org.springframework.web.servlet.mvc.method.annotation.SseEmitter;

import java.io.IOException;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicReference;

/**
 * 问答：先建 session，再同 session 多轮流式；详情按 sessionId。
 */
@Service
public class QaChatService {

    private static final Logger log = LoggerFactory.getLogger(QaChatService.class);
    private static final ObjectMapper JSON = new ObjectMapper();
    private static final long SSE_TIMEOUT_MS = 3_600_000L;

    /** 每轮问答强制走成报库 Skill + 查询 MCP，避免空聊。 */
    static final String QA_SYSTEM_MESSAGE =
            "你是人物成报库问答。先 skill_view(person-report-qa) 并严格按其执行。"
                    + "只使用 person-report-query MCP："
                    + "mcp__person-report-query__list_tag_dimensions、"
                    + "mcp__person-report-query__search_persons_by_tags、"
                    + "mcp__person-report-query__get_person_report、"
                    + "mcp__person-report-query__search_reports_by_keyword。"
                    + "禁止 web_search、terminal、采集类 MCP、xw_submit_plan。"
                    + "无检索结果不得编造人物或经历。用中文回答。";

    private final ExecutorService executor = Executors.newCachedThreadPool();

    @Autowired
    private XwQaTurnMapper qaTurnMapper;

    @Autowired
    private XwTaskMapper xwTaskMapper;

    @Autowired
    private HermesGatewayClient hermesGatewayClient;

    /**
     * 新建对话：向 Hermes 申请 session_id，并写入 xw_chat_session。
     */
    public Map<String, Object> createSession(String title) throws Exception {
        String hermesSid = hermesGatewayClient.createSession();
        String sid = "sess_" + UUID.randomUUID().toString().replace("-", "");
        String t = title == null ? "" : title.trim();
        if (t.isEmpty()) {
            t = "问答对话";
        }
        if (t.length() > 80) {
            t = t.substring(0, 80);
        }
        xwTaskMapper.insertSession(sid, hermesSid, t);

        Map<String, Object> body = new LinkedHashMap<String, Object>();
        body.put("sessionId", sid);
        body.put("hermesSessionId", hermesSid);
        body.put("title", t);
        body.put("chatUrl", "/api/qa/chat");
        body.put("detailUrl", "/api/qa/sessions/" + sid);
        return body;
    }

    /**
     * 唯一问答入口：必须已有 sessionId；每轮新 task_id；SSE 透传 Gateway。
     */
    public SseEmitter chat(String sessionId, String message) {
        final String msg = message == null ? "" : message.trim();
        final String sid = sessionId == null ? "" : sessionId.trim();
        if (sid.isEmpty()) {
            throw new IllegalArgumentException("sessionId_required");
        }
        if (msg.isEmpty()) {
            throw new IllegalArgumentException("message_required");
        }

        Map<String, Object> sess = xwTaskMapper.selectSessionById(sid);
        if (sess == null || sess.isEmpty()) {
            throw new IllegalArgumentException("session_not_found");
        }
        final String hermesSid = String.valueOf(sess.get("hermes_session_id"));
        if (hermesSid == null || hermesSid.trim().isEmpty() || "null".equals(hermesSid)) {
            throw new IllegalStateException("hermes_session_missing");
        }

        Map<String, Object> active = qaTurnMapper.selectActiveBySessionId(sid);
        if (active != null && !active.isEmpty()) {
            throw new IllegalStateException("session_has_active_turn");
        }

        final SseEmitter emitter = new SseEmitter(SSE_TIMEOUT_MS);
        final AtomicBoolean aborted = new AtomicBoolean(false);
        emitter.onCompletion(new Runnable() {
            @Override
            public void run() {
                aborted.set(true);
            }
        });
        emitter.onTimeout(new Runnable() {
            @Override
            public void run() {
                aborted.set(true);
            }
        });
        emitter.onError(new java.util.function.Consumer<Throwable>() {
            @Override
            public void accept(Throwable t) {
                aborted.set(true);
            }
        });

        executor.submit(new Runnable() {
            @Override
            public void run() {
                String taskId = "task_" + UUID.randomUUID().toString().replace("-", "");
                AtomicReference<String> partialAnswer = new AtomicReference<String>("");
                try {
                    qaTurnMapper.insertTurn(sid, taskId, msg, "pending");
                    qaTurnMapper.markRunning(taskId);

                    sendNamed(emitter, "meta", mapOf(
                            "sessionId", sid,
                            "hermesSessionId", hermesSid,
                            "taskId", taskId,
                            "status", "running"));

                    final String finalTaskId = taskId;
                    String answer = hermesGatewayClient.streamChat(
                            hermesSid,
                            "qa:" + sid,
                            msg,
                            QA_SYSTEM_MESSAGE,
                            new StreamChatListener() {
                                @Override
                                public void onEvent(String eventName, String dataJson) {
                                    if (aborted.get()) {
                                        return;
                                    }
                                    try {
                                        if ("assistant.delta".equals(eventName)
                                                || "message.delta".equals(eventName)) {
                                            Object payload = parseJson(dataJson);
                                            String delta = extractDeltaText(payload);
                                            if (delta != null && !delta.isEmpty()) {
                                                partialAnswer.set(partialAnswer.get() + delta);
                                                sendNamed(emitter, "delta", mapOf("text", delta));
                                            }
                                        } else if ("tool.started".equals(eventName)
                                                || "tool.completed".equals(eventName)
                                                || "tool.failed".equals(eventName)
                                                || "tool.progress".equals(eventName)) {
                                            sendNamed(emitter, "tool", mapOf(
                                                    "event", eventName,
                                                    "data", parseJson(dataJson)));
                                        } else if ("error".equals(eventName)) {
                                            sendNamed(emitter, "error", mapOf(
                                                    "detail", parseJson(dataJson)));
                                        }
                                    } catch (IOException e) {
                                        aborted.set(true);
                                        log.warn("SSE send failed taskId={}: {}", finalTaskId, e.getMessage());
                                    }
                                }

                                @Override
                                public boolean shouldAbort() {
                                    if (aborted.get()) {
                                        return true;
                                    }
                                    try {
                                        Map<String, Object> row = qaTurnMapper.selectByTaskId(finalTaskId);
                                        if (row == null) {
                                            return false;
                                        }
                                        String st = String.valueOf(row.get("status"));
                                        return "cancelled".equals(st) || "failed".equals(st);
                                    } catch (Exception e) {
                                        return aborted.get();
                                    }
                                }
                            });

                    if (answer == null || answer.isEmpty()) {
                        answer = partialAnswer.get();
                    }

                    Map<String, Object> latest = qaTurnMapper.selectByTaskId(taskId);
                    String st = latest == null ? "" : String.valueOf(latest.get("status"));
                    if ("cancelled".equals(st)) {
                        sendNamed(emitter, "done", mapOf(
                                "sessionId", sid,
                                "taskId", taskId,
                                "status", "cancelled"));
                        emitter.complete();
                        return;
                    }

                    qaTurnMapper.markDone(taskId, answer == null ? "" : answer);
                    sendNamed(emitter, "done", mapOf(
                            "sessionId", sid,
                            "taskId", taskId,
                            "status", "done",
                            "answer", answer == null ? "" : answer));
                    emitter.complete();
                } catch (Exception e) {
                    log.error("qa chat failed sessionId={} taskId={}", sid, taskId, e);
                    try {
                        String partial = partialAnswer.get();
                        qaTurnMapper.markFailed(taskId, partial == null ? "" : partial);
                    } catch (Exception ignore) {
                        // ignore
                    }
                    try {
                        sendNamed(emitter, "error", mapOf(
                                "error", "qa_chat_failed",
                                "detail", e.getMessage(),
                                "sessionId", sid,
                                "taskId", taskId));
                        emitter.complete();
                    } catch (Exception ignore) {
                        emitter.completeWithError(e);
                    }
                }
            }
        });
        return emitter;
    }

    /**
     * 按 sessionId 查详情：会话信息 + 多轮列表。
     */
    public Map<String, Object> getSessionDetail(String sessionId) {
        String sid = sessionId == null ? "" : sessionId.trim();
        if (sid.isEmpty()) {
            return null;
        }
        Map<String, Object> sess = xwTaskMapper.selectSessionById(sid);
        if (sess == null || sess.isEmpty()) {
            return null;
        }
        List<Map<String, Object>> rows = qaTurnMapper.selectBySessionId(sid);
        List<Map<String, Object>> turns = new ArrayList<Map<String, Object>>();
        if (rows != null) {
            for (Map<String, Object> row : rows) {
                turns.add(toTurnItem(row));
            }
        }
        Map<String, Object> body = new LinkedHashMap<String, Object>();
        body.put("sessionId", sid);
        body.put("hermesSessionId", sess.get("hermes_session_id"));
        body.put("title", sess.get("title"));
        body.put("createdAt", com.hermeshq.task.service.ApiTimeCompat.format(sess.get("created_at")));
        body.put("updatedAt", com.hermeshq.task.service.ApiTimeCompat.format(sess.get("updated_at")));
        body.put("total", Integer.valueOf(turns.size()));
        body.put("turns", turns);
        return body;
    }

    private static Map<String, Object> toTurnItem(Map<String, Object> row) {
        Map<String, Object> item = new LinkedHashMap<String, Object>();
        if (row == null) {
            return item;
        }
        item.put("sessionId", row.get("session_id"));
        item.put("taskId", row.get("task_id"));
        item.put("question", row.get("question"));
        item.put("askedAt", com.hermeshq.task.service.ApiTimeCompat.format(row.get("asked_at")));
        item.put("answer", row.get("answer"));
        item.put("finishedAt", com.hermeshq.task.service.ApiTimeCompat.format(row.get("finished_at")));
        item.put("status", row.get("status"));
        return item;
    }

    private static void sendNamed(SseEmitter emitter, String name, Object data) throws IOException {
        emitter.send(SseEmitter.event().name(name).data(data));
    }

    private static Map<String, Object> mapOf(Object... kv) {
        Map<String, Object> m = new LinkedHashMap<String, Object>();
        for (int i = 0; i + 1 < kv.length; i += 2) {
            m.put(String.valueOf(kv[i]), kv[i + 1]);
        }
        return m;
    }

    private static Object parseJson(String raw) {
        if (raw == null || raw.trim().isEmpty()) {
            return null;
        }
        try {
            return JSON.readValue(raw, Object.class);
        } catch (Exception e) {
            return raw;
        }
    }

    @SuppressWarnings("unchecked")
    private static String extractDeltaText(Object payload) {
        if (!(payload instanceof Map)) {
            return null;
        }
        Map<String, Object> m = (Map<String, Object>) payload;
        Object d = m.get("delta");
        if (d == null) {
            d = m.get("text");
        }
        return d == null ? null : String.valueOf(d);
    }
}
