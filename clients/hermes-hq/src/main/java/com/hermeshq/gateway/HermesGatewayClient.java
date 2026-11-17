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
 * 读 SSE 时轮询 xw_chat_task.status，cancelled/failed 则断开连接。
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
     * 异步发起 chat/stream；业务进度由 xw-ingest Hook 写 MySQL。
     */
    public void submitChatAsync(final String hermesSessionId, final String taskId, final String userMessage) {
        executor.submit(new Runnable() {
            @Override
            public void run() {
                HttpURLConnection conn = null;
                try {
                    conn = openStreamChat(hermesSessionId, taskId, userMessage);
                    int code = conn.getResponseCode();
                    if (code < 200 || code >= 300) {
                        String err = readAll(conn.getErrorStream());
                        xwTaskMapper.markTaskFailed(taskId,
                                truncateErr("chat/stream 失败, httpCode=" + code + " " + err));
                        return;
                    }
                    drainStream(conn, taskId);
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

    private HttpURLConnection openStreamChat(String hermesSessionId, String taskId, String userMessage)
            throws Exception {
        String body = "{\"input\":\"" + escapeJson(userMessage) + "\"}";
        HttpURLConnection conn = (HttpURLConnection) new URL(
                trimSlash(baseUrl) + "/api/sessions/" + hermesSessionId + "/chat/stream").openConnection();
        conn.setRequestMethod("POST");
        conn.setDoOutput(true);
        conn.setConnectTimeout(connectTimeoutMs);
        conn.setReadTimeout(readTimeoutMs);
        conn.setRequestProperty("Authorization", "Bearer " + apiKey);
        conn.setRequestProperty("Content-Type", "application/json; charset=utf-8");
        conn.setRequestProperty("Accept", "text/event-stream");
        conn.setRequestProperty("X-Hermes-Session-Key", "task:" + taskId);
        byte[] bytes = body.getBytes(StandardCharsets.UTF_8);
        conn.setRequestProperty("Content-Length", String.valueOf(bytes.length));
        OutputStream out = conn.getOutputStream();
        out.write(bytes);
        out.flush();
        out.close();
        return conn;
    }

    private void drainStream(HttpURLConnection conn, String taskId) throws Exception {
        InputStream in = conn.getInputStream();
        if (in == null) {
            return;
        }
        BufferedReader reader = new BufferedReader(new InputStreamReader(in, StandardCharsets.UTF_8));
        String eventName = "";
        String line;
        int linesSinceStatusCheck = 0;
        try {
            while ((line = reader.readLine()) != null) {
                linesSinceStatusCheck++;
                if (line.startsWith("event:")) {
                    eventName = line.substring(6).trim();
                } else if (line.startsWith("data:") && eventName.length() > 0) {
                    if ("tool.completed".equals(eventName) || "tool.failed".equals(eventName)
                            || "tool.started".equals(eventName)
                            || linesSinceStatusCheck >= 40) {
                        linesSinceStatusCheck = 0;
                        if (abortIfTerminal(conn, taskId)) {
                            break;
                        }
                    }
                    if ("done".equals(eventName)) {
                        break;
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
    }

    /** cancelled / failed 时断开 SSE。 */
    private boolean abortIfTerminal(HttpURLConnection conn, String taskId) {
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
            if (!"failed".equals(status) && !"cancelled".equals(status)) {
                return false;
            }
            try {
                conn.disconnect();
            } catch (Exception ignore) {
                // ignore
            }
            log.info("任务已 {}，断开 Gateway SSE taskId={}", status, taskId);
            return true;
        } catch (Exception e) {
            log.warn("检查任务终态异常 taskId={}: {}", taskId, e.getMessage());
            return false;
        }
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
