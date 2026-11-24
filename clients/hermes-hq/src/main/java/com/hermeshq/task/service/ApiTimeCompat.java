package com.hermeshq.task.service;

import java.sql.Timestamp;
import java.time.Instant;
import java.time.LocalDateTime;
import java.time.OffsetDateTime;
import java.time.ZoneId;
import java.time.format.DateTimeFormatter;
import java.util.Date;

/**
 * 接口时间字段统一成 {@code yyyy-MM-dd HH:mm:ss[.SSS]}，去掉 ISO 中间的 {@code T}。
 */
public final class ApiTimeCompat {

    private static final DateTimeFormatter FMT_SEC =
            DateTimeFormatter.ofPattern("yyyy-MM-dd HH:mm:ss");
    private static final DateTimeFormatter FMT_MS =
            DateTimeFormatter.ofPattern("yyyy-MM-dd HH:mm:ss.SSS");

    private ApiTimeCompat() {
    }

    /**
     * @return 格式化后的时间字符串；入参 null 则返回 null
     */
    public static String format(Object value) {
        if (value == null) {
            return null;
        }
        if (value instanceof LocalDateTime) {
            return formatLocalDateTime((LocalDateTime) value);
        }
        if (value instanceof OffsetDateTime) {
            return formatLocalDateTime(((OffsetDateTime) value).toLocalDateTime());
        }
        if (value instanceof Instant) {
            return formatLocalDateTime(LocalDateTime.ofInstant((Instant) value, ZoneId.systemDefault()));
        }
        if (value instanceof Timestamp) {
            return formatLocalDateTime(((Timestamp) value).toLocalDateTime());
        }
        if (value instanceof java.sql.Date) {
            return value.toString() + " 00:00:00";
        }
        if (value instanceof Date) {
            return formatLocalDateTime(LocalDateTime.ofInstant(
                    ((Date) value).toInstant(), ZoneId.systemDefault()));
        }
        return stripIsoT(String.valueOf(value).trim());
    }

    /** null → 空串（树节点等字段用）。 */
    public static String formatOrEmpty(Object value) {
        String s = format(value);
        return s == null ? "" : s;
    }

    private static String formatLocalDateTime(LocalDateTime ldt) {
        if (ldt.getNano() >= 1_000_000) {
            return ldt.format(FMT_MS);
        }
        return ldt.format(FMT_SEC);
    }

    /**
     * 去掉 ISO-8601 日期与时间之间的 {@code T}，并去掉末尾 {@code Z}。
     * 例：{@code 2026-11-18T13:36:20} → {@code 2026-11-18 13:36:20}
     */
    public static String stripIsoT(String raw) {
        if (raw == null || raw.isEmpty() || "null".equalsIgnoreCase(raw)) {
            return raw == null || raw.isEmpty() ? raw : "";
        }
        String s = raw.trim();
        // 典型：yyyy-MM-ddTHH:mm:ss...
        if (s.length() >= 11 && s.charAt(10) == 'T') {
            s = s.substring(0, 10) + " " + s.substring(11);
        } else if (s.indexOf('T') >= 0) {
            s = s.replace('T', ' ');
        }
        if (s.endsWith("Z") || s.endsWith("z")) {
            s = s.substring(0, s.length() - 1).trim();
        }
        // 偏移 +08:00 等：截到秒/毫秒主体，避免前端难解析
        int plus = s.indexOf('+', 11);
        int minus = s.indexOf('-', 11);
        // 只处理时间后的偏移，不误伤日期里的 -
        if (plus > 10) {
            s = s.substring(0, plus).trim();
        } else if (minus > 10 && s.length() > minus + 2 && s.charAt(minus + 1) != '-') {
            // 2026-11-18 13:36:20.123-08:00
            if (minus > 19) {
                s = s.substring(0, minus).trim();
            }
        }
        return s;
    }
}
