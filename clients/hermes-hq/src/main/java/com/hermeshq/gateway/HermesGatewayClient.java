package com.hermeshq.gateway;

import com.hermeshq.task.mapper.XwTaskMapper;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;

import java.io.BufferedReader;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.Map;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * 调用 Hermes Gateway：建会话、chat/stream。
 * <p>
 * 采集任务：异步 drain，并轮询 xw_chat_task 终态断开；
 * 问答：同步透传 SSE 事件给 {@link StreamChatListener}。
 */
@Component
public class HermesGatewayClient {

    private static final Logger log = LoggerFactory.getLogger(HermesGatewayClient.class);

    @Value("${hermes.gateway.base-url:http://127.0.0.1:8642}")
    private String baseUrl;

    @Value("${hermes.gateway.api-key:}")
    private String apiKey;

    @Value("${hermes.gateway.connect-timeout-ms:30000}")
    private int connectTimeoutMs;

    @Value("${hermes.gateway.read-timeout-ms:3600000}")
    private int readTimeoutMs;

    private final ExecutorService executor = Executors.newCachedThreadPool();

    @Autowired
    private XwTaskMapper xwTaskMapper;

    /** 向 Gateway 申请 Hermes session id。 */
    public String createSession() throws Exception {
        HttpURLConnection conn = (HttpURLConnection) new URL(trimSlash(baseUrl) + "/api/sessions").openConnection();
        conn.setRequestMethod("POST");
        conn.setDoOutput(true);
        conn.setConnectTimeout(connectTimeoutMs);
        conn.setReadTimeout(connectTimeoutMs);
        conn.setRequestProperty("Authorization", "Bearer " + apiKey);
        conn.setRequestProperty("Content-Type", "application/json; charset=utf-8");
        byte[] body = "{}".getBytes(StandardCharsets.UTF_8);
        OutputStream out = conn.getOutputStream();
        out.write(body);
        out.flush();
        out.close();

        int code = conn.getResponseCode();
        String resp = readAll(code < 300 ? conn.getInputStream() : conn.getErrorStream());
        if (code < 200 || code >= 300) {
            throw new RuntimeException("创建 session 失败: " + resp);
        }
        Matcher m = Pattern.compile("\"(?:id|session_id)\"\\s*:\\s*\"([^\"]+)\"").matcher(resp);
        if (!m.find()) {
            throw new RuntimeException("无法解析 session_id: " + resp);
        }
        return m.group(1);
    }

    /**
     * 异步发起 chat/stream；业务进度由 xw-ingest Hook 写 MySQL（采集任务用）。
     */
    public void submitChatAsync(final String hermesSessionId, final String taskId, final String userMessage) {
        executor.submit(new Runnable() {
            @Override
            public void run() {
                HttpURLConnection conn = null;
                try {
                    conn = openStreamChat(hermesSessionId, "task:" + taskId, userMessage);
                    int code = conn.getResponseCode();
                    if (code < 200 || code >= 300) {
                        String err = readAll(conn.getErrorStream());
                        xwTaskMapper.markTaskFailed(taskId,
                                truncateErr("chat/stream 失败, httpCode=" + code + " " + err));
                        return;
                    }
                    drainStreamForCollectTask(conn, taskId);
                } catch (Exception e) {
                    log.error("消费 Gateway SSE 失败 taskId={}", taskId, e);
                    try {
                        xwTaskMapper.markTaskFailed(taskId, truncateErr(e.getMessage()));
                    } catch (Exception ignore) {
                        // ignore
                    }
                    if (conn != null) {
                        try {
                            conn.disconnect();
                        } catch (Exception ignore) {
                            // ignore
                        }
                    }
                }
            }
        });
    }

    /**
     * 同步消费 chat/stream，把 SSE 事件回调给 listener（问答透传）。
     *
     * @return 从 assistant.delta / assistant.completed 拼出的完整回答文本
     */
    public String streamChat(String hermesSessionId, String sessionKey, String userMessage,
                             StreamChatListener listener) throws Exception {
        return streamChat(hermesSessionId, sessionKey, userMessage, null, listener);
    }

    /**
     * @param systemMessage 可选，写入 Gateway system_message（问答 Skill 约束）
     */
    public String streamChat(String hermesSessionId, String sessionKey, String userMessage,
                             String systemMessage, StreamChatListener listener) throws Exception {
        HttpURLConnection conn = openStreamChat(hermesSessionId, sessionKey, userMessage, systemMessage);
        int code = conn.getResponseCode();
        if (code < 200 || code >= 300) {
            String err = readAll(conn.getErrorStream());
            throw new RuntimeException("chat/stream 失败, httpCode=" + code + " " + err);
        }
        return consumeStream(conn, listener);
    }

    private HttpURLConnection openStreamChat(String hermesSessionId, String sessionKey, String userMessage)
            throws Exception {
        return openStreamChat(hermesSessionId, sessionKey, userMessage, null);
    }

    private HttpURLConnection openStreamChat(String hermesSessionId, String sessionKey, String userMessage,
                                            String systemMessage)
            throws Exception {
        StringBuilder json = new StringBuilder();
        json.append("{\"input\":\"").append(escapeJson(userMessage)).append("\"");
        if (systemMessage != null && !systemMessage.trim().isEmpty()) {
            json.append(",\"system_message\":\"").append(escapeJson(systemMessage.trim())).append("\"");
        }
        json.append("}");
        String body = json.toString();
        HttpURLConnection conn = (HttpURLConnection) new URL(
                trimSlash(baseUrl) + "/api/sessions/" + hermesSessionId + "/chat/stream").openConnection();
        conn.setRequestMethod("POST");
        conn.setDoOutput(true);
        conn.setConnectTimeout(connectTimeoutMs);
        conn.setReadTimeout(readTimeoutMs);
        conn.setRequestProperty("Authorization", "Bearer " + apiKey);
        conn.setRequestProperty("Content-Type", "application/json; charset=utf-8");
        conn.setRequestProperty("Accept", "text/event-stream");
        if (sessionKey != null && !sessionKey.isEmpty()) {
            conn.setRequestProperty("X-Hermes-Session-Key", sessionKey);
        }
        byte[] bytes = body.getBytes(StandardCharsets.UTF_8);
        conn.setRequestProperty("Content-Length", String.valueOf(bytes.length));
        OutputStream out = conn.getOutputStream();
        out.write(bytes);
        out.flush();
        out.close();
        return conn;
    }

    /** 采集任务：读流并在 xw_chat_task 终态时断开。 */
    private void drainStreamForCollectTask(HttpURLConnection conn, String taskId) throws Exception {
        consumeStream(conn, new StreamChatListener() {
            private int linesSinceStatusCheck = 0;

            @Override
            public void onEvent(String eventName, String dataJson) {
                linesSinceStatusCheck++;
                if ("tool.completed".equals(eventName) || "tool.failed".equals(eventName)
                        || "tool.started".equals(eventName)
                        || linesSinceStatusCheck >= 40) {
                    linesSinceStatusCheck = 0;
                }
            }

            @Override
            public boolean shouldAbort() {
                try {
                    Map<String, Object> task = xwTaskMapper.selectTaskById(taskId);
                    if (task == null || task.isEmpty()) {
                        return false;
                    }
                    Object st = task.get("status");
                    if (st == null) {
                        return false;
                    }
                    String status = String.valueOf(st);
                    return "failed".equals(status) || "cancelled".equals(status);
                } catch (Exception e) {
                    log.warn("检查任务终态异常 taskId={}: {}", taskId, e.getMessage());
                    return false;
                }
            }
        });
    }

    /**
     * 读 SSE；返回拼好的助手正文。
     */
    private String consumeStream(HttpURLConnection conn, StreamChatListener listener) throws Exception {
        StringBuilder answer = new StringBuilder();
        InputStream in = conn.getInputStream();
        if (in == null) {
            return "";
        }
        BufferedReader reader = new BufferedReader(new InputStreamReader(in, StandardCharsets.UTF_8));
        String eventName = "";
        String line;
        try {
            while ((line = reader.readLine()) != null) {
                if (listener != null && listener.shouldAbort()) {
                    log.info("SSE abort requested, disconnect");
                    break;
                }
                if (line.startsWith("event:")) {
                    eventName = line.substring(6).trim();
                } else if (line.startsWith("data:")) {
                    String data = line.length() > 5 ? line.substring(5).trim() : "";
                    if (eventName.length() > 0) {
                        appendAnswerFromEvent(answer, eventName, data);
                        if (listener != null) {
                            listener.onEvent(eventName, data);
                        }
                        if ("done".equals(eventName)) {
                            break;
                        }
                    }
                    eventName = "";
                } else if (line.isEmpty()) {
                    eventName = "";
                }
            }
        } finally {
            try {
                reader.close();
            } catch (Exception ignore) {
                // ignore
            }
            try {
                conn.disconnect();
            } catch (Exception ignore) {
                // ignore
            }
        }
        return answer.toString();
    }

    /**
     * 从 Gateway 事件抽取正文：优先累计 assistant.delta；若有 assistant.completed.content 则覆盖。
     */
    private static void appendAnswerFromEvent(StringBuilder answer, String eventName, String dataJson) {
        if (dataJson == null || dataJson.isEmpty()) {
            return;
        }
        if ("assistant.delta".equals(eventName) || "message.delta".equals(eventName)) {
            String delta = extractJsonString(dataJson, "delta");
            if (delta == null) {
                delta = extractJsonString(dataJson, "text");
            }
            if (delta != null && !delta.isEmpty()) {
                answer.append(delta);
            }
            return;
        }
        if ("assistant.completed".equals(eventName) || "message.complete".equals(eventName)) {
            String content = extractJsonString(dataJson, "content");
            if (content != null && !content.isEmpty()) {
                answer.setLength(0);
                answer.append(content);
            }
        }
    }

    /** 极简抽取 JSON 字符串字段（避免强依赖完整解析）。 */
    private static String extractJsonString(String json, String key) {
        if (json == null || key == null) {
            return null;
        }
        Pattern p = Pattern.compile("\"" + Pattern.quote(key) + "\"\\s*:\\s*\"((?:\\\\.|[^\"\\\\])*)\"");
        Matcher m = p.matcher(json);
        if (!m.find()) {
            return null;
        }
        return unescapeJson(m.group(1));
    }

    private static String unescapeJson(String s) {
        if (s == null) {
            return "";
        }
        StringBuilder out = new StringBuilder(s.length());
        for (int i = 0; i < s.length(); i++) {
            char c = s.charAt(i);
            if (c == '\\' && i + 1 < s.length()) {
                char n = s.charAt(++i);
                if (n == 'n') {
                    out.append('\n');
                } else if (n == 'r') {
                    out.append('\r');
                } else if (n == 't') {
                    out.append('\t');
                } else if (n == '"' || n == '\\' || n == '/') {
                    out.append(n);
                } else if (n == 'u' && i + 4 < s.length()) {
                    String hex = s.substring(i + 1, i + 5);
                    try {
                        out.append((char) Integer.parseInt(hex, 16));
                        i += 4;
                    } catch (Exception e) {
                        out.append('\\').append(n);
                    }
                } else {
                    out.append('\\').append(n);
                }
            } else {
                out.append(c);
            }
        }
        return out.toString();
    }

    private static String trimSlash(String url) {
        if (url == null) {
            return "";
        }
        return url.endsWith("/") ? url.substring(0, url.length() - 1) : url;
    }

    private static String readAll(InputStream in) throws Exception {
        if (in == null) {
            return "";
        }
        BufferedReader r = new BufferedReader(new InputStreamReader(in, StandardCharsets.UTF_8));
        StringBuilder sb = new StringBuilder();
        String line;
        while ((line = r.readLine()) != null) {
            sb.append(line);
        }
        r.close();
        return sb.toString();
    }

    private static String escapeJson(String s) {
        if (s == null) {
            return "";
        }
        return s.replace("\\", "\\\\").replace("\"", "\\\"").replace("\n", "\\n").replace("\r", "\\r");
    }

    private static String truncateErr(String msg) {
        if (msg == null) {
            return "";
        }
        return msg.length() > 2000 ? msg.substring(0, 2000) : msg;
    }
}
