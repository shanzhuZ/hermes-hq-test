package com.hermeshq.task.util;

import java.util.Map;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * 从创建任务入参 / 用户消息中解析调研目标人名。
 */
public final class PersonNameUtil {

    private static final Pattern[] PATTERNS = new Pattern[]{
            // 人物公开资料核查：Satya Nadella（萨提亚·纳德拉）。 / …，职位：…
            Pattern.compile(
                    "人物公开资料核查[：:]\\s*([^。\\n，,]{1,80}?)(?:（[^）]*）)?\\s*(?:[。．]|已知|请严格|，|,|$)"),
            // 请对 Jensen Huang（黄仁勋…）做人物公开资料核查
            Pattern.compile(
                    "请对\\s*([^（(\\n]{1,80}?)\\s*(?:（|\\()"),
            // 姓名：张三
            Pattern.compile("姓名[：:]\\s*([^，,\\n；;]{1,80})"),
            // 目标人物：xxx / 核查对象：xxx
            Pattern.compile("(?:目标人物|核查对象|调研对象)[：:]\\s*([^，,\\n；;]{1,80})"),
    };

    private PersonNameUtil() {
    }

    /**
     * 优先级：显式 personName → payload.name → 消息正则。
     */
    public static String resolve(String explicit, String message, Object payload) {
        String n = clean(explicit);
        if (!n.isEmpty()) {
            return n;
        }
        n = clean(fromPayload(payload));
        if (!n.isEmpty()) {
            return n;
        }
        return clean(fromMessage(message));
    }

    public static String fromMessage(String message) {
        if (message == null || message.trim().isEmpty()) {
            return "";
        }
        String text = message.trim();
        for (Pattern p : PATTERNS) {
            Matcher m = p.matcher(text);
            if (m.find()) {
                String g = clean(m.group(1));
                if (!g.isEmpty()) {
                    return g;
                }
            }
        }
        return "";
    }

    public static String listQuestion(String skillName, String personName, String userMessage, int previewLen) {
        String name = clean(personName);
        if (!name.isEmpty() && skillName != null && skillName.contains("person-public-profile")) {
            return preview("人物公开资料核查：" + name, previewLen);
        }
        return preview(userMessage == null ? "" : userMessage, previewLen);
    }

    private static String fromPayload(Object payload) {
        if (!(payload instanceof Map)) {
            return "";
        }
        Map<?, ?> map = (Map<?, ?>) payload;
        Object v = map.get("personName");
        if (v == null) {
            v = map.get("person_name");
        }
        if (v == null) {
            v = map.get("name");
        }
        if (v == null) {
            v = map.get("姓名");
        }
        return v == null ? "" : String.valueOf(v);
    }

    private static String clean(String raw) {
        if (raw == null) {
            return "";
        }
        String s = raw.trim()
                .replaceAll("[\\r\\n]+", " ")
                .replaceAll("\\s{2,}", " ");
        // 去掉尾部「做人物…」残留
        s = s.replaceAll("(?:做人物公开资料核查|公开资料核查成报|人物公开资料核查).*$", "").trim();
        if (s.length() > 128) {
            s = s.substring(0, 128).trim();
        }
        // 过长像整句提示词，放弃
        if (s.length() > 64 && (s.contains("http") || s.contains("请严格"))) {
            return "";
        }
        return s;
    }

    private static String preview(String text, int max) {
        if (text == null) {
            return "";
        }
        String s = text.trim().replaceAll("\\s+", " ");
        if (max > 0 && s.length() > max) {
            return s.substring(0, max) + "…";
        }
        return s;
    }
}
