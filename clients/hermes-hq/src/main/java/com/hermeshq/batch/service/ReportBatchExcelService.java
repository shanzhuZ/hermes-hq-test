package com.hermeshq.batch.service;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.hermeshq.batch.mapper.ReportBatchExcelMapper;
import com.hermeshq.task.mapper.XwTaskMapper;
import org.apache.poi.ss.usermodel.Cell;
import org.apache.poi.ss.usermodel.CellType;
import org.apache.poi.ss.usermodel.DataFormatter;
import org.apache.poi.ss.usermodel.Row;
import org.apache.poi.ss.usermodel.Sheet;
import org.apache.poi.ss.usermodel.Workbook;
import org.apache.poi.ss.usermodel.WorkbookFactory;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Service;
import org.springframework.web.multipart.MultipartFile;

import java.io.InputStream;
import java.util.ArrayList;
import java.util.Collections;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;

/**
 * 批量公开资料核查：Excel 解析 + 按 taskId 数组查状态（入参/出参对齐 hermes-xa）。
 */
@Service
public class ReportBatchExcelService {

    private static final Logger log = LoggerFactory.getLogger(ReportBatchExcelService.class);

    private static final ObjectMapper JSON = new ObjectMapper();

    private static final DataFormatter FORMATTER = new DataFormatter();

    /** 与批量下发上限一致 */
    public static final int MAX_STATUS_QUERY_SIZE = 50;

    @Autowired
    private XwTaskMapper xwTaskMapper;

    @Autowired
    private ReportBatchExcelMapper reportBatchExcelMapper;

    /** 标准英文字段 → 中文表头 */
    private static final Map<String, String> FIELD_TO_HEADER;

    /** 中文/英文表头别名 → 标准英文字段 */
    private static final Map<String, String> HEADER_TO_FIELD;

    static {
        Map<String, String> fieldToHeader = new LinkedHashMap<String, String>();
        fieldToHeader.put("name", "姓名");
        fieldToHeader.put("position", "职位");
        fieldToHeader.put("org", "所属机构");
        fieldToHeader.put("country", "国家/地区");
        fieldToHeader.put("field", "研究领域");
        fieldToHeader.put("phone", "联系电话");
        fieldToHeader.put("socialPlatform", "社交平台");
        fieldToHeader.put("socialUrl", "账号链接");
        fieldToHeader.put("linkedin", "LinkedIn");
        fieldToHeader.put("twitter", "Twitter");
        fieldToHeader.put("facebook", "Facebook");
        fieldToHeader.put("instagram", "Instagram");
        fieldToHeader.put("otherUrl", "其他个人主页");
        FIELD_TO_HEADER = Collections.unmodifiableMap(fieldToHeader);

        Map<String, String> headerToField = new LinkedHashMap<String, String>();
        putAliases(headerToField, "name",
                "姓名", "name", "人名", "人物", "full name", "fullname", "guest", "socialName");
        putAliases(headerToField, "position",
                "职位", "职务", "position", "title", "job", "job title", "岗位", "socialJob");
        putAliases(headerToField, "org",
                "所属机构", "机构", "单位", "公司", "组织", "org", "organization",
                "affiliation", "institution", "employer");
        putAliases(headerToField, "country",
                "国家/地区", "国家", "地区", "国籍", "country", "region", "location", "country/region");
        putAliases(headerToField, "field",
                "研究领域", "领域", "研究方向", "专业", "field", "research", "research field", "expertise");
        putAliases(headerToField, "phone",
                "联系电话", "电话", "手机", "phone", "mobile", "tel", "contact");
        putAliases(headerToField, "socialPlatform",
                "社交平台", "平台", "socialPlatform", "platform");
        putAliases(headerToField, "socialUrl",
                "账号链接", "社交链接", "主页链接", "socialUrl", "账号", "链接");
        putAliases(headerToField, "linkedin", "linkedin", "领英", "linkedin url");
        putAliases(headerToField, "twitter", "twitter", "x", "推特", "twitter/x", "twitter url");
        putAliases(headerToField, "facebook", "facebook", "fb", "脸书", "facebook url");
        putAliases(headerToField, "instagram", "instagram", "ins", "ig", "instagram url");
        putAliases(headerToField, "otherUrl",
                "其他个人主页", "其他主页", "个人主页", "主页", "homepage", "website",
                "other", "other url", "profile");
        HEADER_TO_FIELD = Collections.unmodifiableMap(headerToField);
    }

    private static void putAliases(Map<String, String> map, String field, String... aliases) {
        for (String alias : aliases) {
            map.put(normalizeHeader(alias), field);
        }
    }

    /**
     * 解析上传的 Excel（.xlsx / .xls），返回人员列表（保留原始表头顺序）。
     */
    public Map<String, Object> parseExcel(MultipartFile file) throws Exception {
        if (file == null || file.isEmpty()) {
            throw new IllegalArgumentException("请上传 Excel 文件");
        }
        String original = file.getOriginalFilename() == null ? "" : file.getOriginalFilename();
        String lower = original.toLowerCase(Locale.ROOT);
        if (!(lower.endsWith(".xlsx") || lower.endsWith(".xls"))) {
            throw new IllegalArgumentException("仅支持 .xlsx / .xls 文件");
        }
        if (file.getSize() > 50L * 1024L * 1024L) {
            throw new IllegalArgumentException("文件过大，单文件须 ≤50MB");
        }

        InputStream in = file.getInputStream();
        Workbook wb = null;
        try {
            wb = WorkbookFactory.create(in);
            Sheet sheet = wb.getNumberOfSheets() > 0 ? wb.getSheetAt(0) : null;
            if (sheet == null) {
                throw new IllegalArgumentException("Excel 无可用工作表");
            }
            Row headerRow = sheet.getRow(sheet.getFirstRowNum());
            if (headerRow == null) {
                throw new IllegalArgumentException("Excel 首行为空，无法识别表头");
            }

            List<String> headers = readHeaders(headerRow);
            if (headers.isEmpty()) {
                throw new IllegalArgumentException("Excel 首行为空，无法识别表头");
            }
            boolean hasName = false;
            for (String h : headers) {
                if ("name".equals(HEADER_TO_FIELD.get(normalizeHeader(h)))) {
                    hasName = true;
                    break;
                }
            }
            if (!hasName) {
                throw new IllegalArgumentException("未识别到「姓名」列，请检查表头");
            }

            List<Map<String, Object>> persons = new ArrayList<Map<String, Object>>();
            int firstData = sheet.getFirstRowNum() + 1;
            int last = sheet.getLastRowNum();
            int rowId = 1;
            for (int r = firstData; r <= last; r++) {
                Row row = sheet.getRow(r);
                if (row == null || isRowBlank(row, headers.size())) {
                    continue;
                }
                Map<String, Object> person = buildPerson(row, headers, rowId);
                String name = str(person.get("name"));
                if (name.isEmpty()) {
                    continue;
                }
                persons.add(person);
                rowId++;
            }
            if (persons.isEmpty()) {
                throw new IllegalArgumentException("未解析到有效人员（姓名为空的行已忽略）");
            }

            Map<String, Object> out = new LinkedHashMap<String, Object>();
            out.put("fileName", original);
            out.put("total", Integer.valueOf(persons.size()));
            out.put("headers", headers);
            out.put("persons", persons);
            out.put("message", "文件解析完成，已识别出 " + persons.size() + " 名目标人物，请确认人员信息是否正确。");
            return out;
        } finally {
            if (wb != null) {
                try {
                    wb.close();
                } catch (Exception ignore) {
                    // ignore
                }
            }
            try {
                in.close();
            } catch (Exception ignore) {
                // ignore
            }
        }
    }

    /**
     * 按「表头：值」拼装公开资料核查 message（与 xa 前端单任务格式对齐）。
     */
    public String buildReportMessage(Map<String, Object> person) {
        LinkedHashMap<String, String> pairs = extractHeaderValuePairs(person);
        StringBuilder sb = new StringBuilder();
        sb.append("account-intelligence-report, 公开资料核查");
        for (Map.Entry<String, String> e : pairs.entrySet()) {
            sb.append("，").append(e.getKey()).append("：").append(e.getValue() == null ? "" : e.getValue());
        }
        sb.append("，请核查该任务公开资料");
        return sb.toString();
    }

    /**
     * 按 taskId 数组批量查询任务状态，供前端轮询。
     * 本库 status=done 对外映射为 completed，与 xa 前端契约一致。
     */
    public Map<String, Object> queryTaskStatuses(List<String> taskIds, String batchId) {
        List<String> ids = normalizeTaskIds(taskIds);
        if (ids.isEmpty()) {
            throw new IllegalArgumentException("taskIds 不能为空");
        }
        if (ids.size() > MAX_STATUS_QUERY_SIZE) {
            throw new IllegalArgumentException("单次最多查询 " + MAX_STATUS_QUERY_SIZE
                    + " 个任务，当前 " + ids.size() + " 个");
        }

        List<Map<String, Object>> rows = xwTaskMapper.selectTasksByIds(ids);
        Map<String, Map<String, Object>> byId = new HashMap<String, Map<String, Object>>();
        if (rows != null) {
            for (Map<String, Object> row : rows) {
                if (row == null) {
                    continue;
                }
                String tid = str(row.get("task_id"));
                if (!tid.isEmpty()) {
                    byId.put(tid, row);
                }
            }
        }

        int pending = 0;
        int running = 0;
        int completed = 0;
        int failed = 0;
        int cancelled = 0;
        int notFound = 0;
        int other = 0;
        boolean allDone = true;

        List<Map<String, Object>> tasks = new ArrayList<Map<String, Object>>();
        for (String tid : ids) {
            Map<String, Object> item = new LinkedHashMap<String, Object>();
            item.put("taskId", tid);
            Map<String, Object> row = byId.get(tid);
            if (row == null) {
                notFound++;
                item.put("status", "not_found");
                item.put("found", Boolean.FALSE);
                tasks.add(item);
                continue;
            }
            String rawStatus = str(row.get("status")).toLowerCase(Locale.ROOT);
            String status = mapStatusForFrontend(rawStatus);
            item.put("found", Boolean.TRUE);
            item.put("status", status);
            item.put("taskType", mapTaskTypeForFrontend(str(row.get("skill_name"))));
            item.put("sessionId", row.get("session_id"));
            item.put("currentPhase", row.get("current_phase"));
            item.put("errorMessage", row.get("error_message"));
            item.put("startedAt", com.hermeshq.task.service.ApiTimeCompat.format(row.get("started_at")));
            item.put("finishedAt", com.hermeshq.task.service.ApiTimeCompat.format(row.get("finished_at")));
            item.put("updatedAt", com.hermeshq.task.service.ApiTimeCompat.format(row.get("updated_at")));
            item.put("treeUrl", "/api/tasks/" + tid + "/tree");
            item.put("pollTaskUrl", "/api/tasks/" + tid);
            item.put("thoughtsStreamUrl", "/api/tasks/" + tid + "/thoughts/stream");
            item.put("finalAnswerUrl", "/api/tasks/" + tid + "/final-answer");
            item.put("done", Boolean.valueOf(isTerminalStatus(status)));

            if ("pending".equals(status)) {
                pending++;
            } else if ("running".equals(status)) {
                running++;
            } else if ("completed".equals(status)) {
                completed++;
            } else if ("failed".equals(status)) {
                failed++;
            } else if ("cancelled".equals(status)) {
                cancelled++;
            } else {
                other++;
            }
            if (!isTerminalStatus(status)) {
                allDone = false;
            }
            tasks.add(item);
        }

        Map<String, Object> out = new LinkedHashMap<String, Object>();
        out.put("total", Integer.valueOf(ids.size()));
        out.put("pending", Integer.valueOf(pending));
        out.put("running", Integer.valueOf(running));
        out.put("completed", Integer.valueOf(completed));
        out.put("failed", Integer.valueOf(failed));
        out.put("cancelled", Integer.valueOf(cancelled));
        out.put("notFound", Integer.valueOf(notFound));
        if (other > 0) {
            out.put("other", Integer.valueOf(other));
        }
        out.put("allDone", Boolean.valueOf(allDone));
        out.put("allstatus", Boolean.valueOf(allDone));
        out.put("tasks", tasks);

        String resolvedBatchId = str(batchId);
        if (resolvedBatchId.isEmpty() && !ids.isEmpty()) {
            try {
                resolvedBatchId = str(reportBatchExcelMapper.selectBatchIdByTaskId(ids.get(0)));
            } catch (Exception e) {
                // 表未建或无明细时忽略
            }
        }
        if (!resolvedBatchId.isEmpty()) {
            out.put("batchId", resolvedBatchId);
        } else if (batchId != null && !str(batchId).isEmpty()) {
            out.put("batchId", str(batchId));
        }
        if (allDone && !resolvedBatchId.isEmpty()) {
            String written = tryFinishBatch(resolvedBatchId);
            if (written != null) {
                out.put("batchStatus", written);
            } else {
                out.put("batchStatus", resolveBatchStatus(completed, failed, cancelled, notFound, ids.size()));
            }
        } else if (!allDone) {
            out.put("allstatus", Boolean.FALSE);
        }
        return out;
    }

    /**
     * 检查批次内全部有 taskId 的人员是否已终态；是则回写批次主表。
     *
     * @return 写入的批次 status；未写回返回 null
     */
    public String tryFinishBatch(String batchId) {
        String bid = str(batchId);
        if (bid.isEmpty()) {
            return null;
        }
        List<Map<String, Object>> persons;
        try {
            persons = reportBatchExcelMapper.selectPersonsByBatchId(bid);
        } catch (Exception e) {
            log.debug("tryFinishBatch 查人员失败 batchId={}: {}", bid, e.toString());
            return null;
        }
        if (persons == null || persons.isEmpty()) {
            return null;
        }

        List<String> ids = new ArrayList<String>();
        for (Map<String, Object> p : persons) {
            if (p == null) {
                continue;
            }
            String tid = str(p.get("task_id"));
            if (!tid.isEmpty() && !ids.contains(tid)) {
                ids.add(tid);
            }
        }
        if (ids.isEmpty()) {
            return null;
        }

        List<Map<String, Object>> rows;
        try {
            rows = xwTaskMapper.selectTasksByIds(ids);
        } catch (Exception e) {
            log.debug("tryFinishBatch 查任务失败 batchId={}: {}", bid, e.toString());
            return null;
        }
        Map<String, Map<String, Object>> byId = new HashMap<String, Map<String, Object>>();
        if (rows != null) {
            for (Map<String, Object> row : rows) {
                if (row == null) {
                    continue;
                }
                String tid = str(row.get("task_id"));
                if (!tid.isEmpty()) {
                    byId.put(tid, row);
                }
            }
        }

        int completed = 0;
        int failed = 0;
        int cancelled = 0;
        int notFound = 0;
        for (String tid : ids) {
            Map<String, Object> row = byId.get(tid);
            if (row == null) {
                notFound++;
                continue;
            }
            String status = mapStatusForFrontend(str(row.get("status")).toLowerCase(Locale.ROOT));
            if (!isTerminalStatus(status)) {
                return null;
            }
            if ("completed".equals(status)) {
                completed++;
            } else if ("failed".equals(status)) {
                failed++;
            } else if ("cancelled".equals(status)) {
                cancelled++;
            } else {
                failed++;
            }
        }

        String batchStatus = resolveBatchStatus(completed, failed, cancelled, notFound, ids.size());
        try {
            reportBatchExcelMapper.updateBatchFinished(bid, batchStatus);
            log.info("Excel 批次已终态回写 batchId={} status={} completed={} failed={} cancelled={} notFound={}",
                    bid, batchStatus, Integer.valueOf(completed), Integer.valueOf(failed),
                    Integer.valueOf(cancelled), Integer.valueOf(notFound));
            return batchStatus;
        } catch (Exception e) {
            log.warn("Excel 批次回写失败 batchId={}: {}", bid, e.toString());
            return null;
        }
    }

    private static String resolveBatchStatus(int completed, int failed, int cancelled, int notFound, int total) {
        int terminalBad = failed + cancelled + notFound;
        if (completed > 0 && terminalBad == 0) {
            return "completed";
        }
        if (completed == 0 && terminalBad > 0) {
            return "failed";
        }
        if (completed > 0 && terminalBad > 0) {
            return "partial";
        }
        return total > 0 ? "completed" : "failed";
    }

    private static List<String> normalizeTaskIds(List<String> taskIds) {
        List<String> ids = new ArrayList<String>();
        if (taskIds == null) {
            return ids;
        }
        for (String raw : taskIds) {
            if (raw == null) {
                continue;
            }
            String tid = raw.trim();
            if (tid.isEmpty()) {
                continue;
            }
            if (!ids.contains(tid)) {
                ids.add(tid);
            }
        }
        return ids;
    }

    /** 本库 done → 前端 completed；其余原样。 */
    private static String mapStatusForFrontend(String rawStatus) {
        if ("done".equals(rawStatus)) {
            return "completed";
        }
        return rawStatus;
    }

    /** person-public-profile → report，对齐 xa task_type。 */
    private static String mapTaskTypeForFrontend(String skillName) {
        if ("person-public-profile".equals(skillName)) {
            return "report";
        }
        return skillName;
    }

    private static boolean isTerminalStatus(String status) {
        return "completed".equals(status)
                || "failed".equals(status)
                || "cancelled".equals(status);
    }

    /**
     * 拼装与前端单任务一致的 payload（formData + selectedDirection + question）。
     */
    public String buildPayloadJson(Map<String, Object> person, String message) {
        LinkedHashMap<String, String> pairs = extractHeaderValuePairs(person);

        Map<String, Object> formData = new LinkedHashMap<String, Object>();
        formData.put("socialPlatform", firstPair(pairs, "社交平台", "平台"));
        formData.put("socialUrl", firstPair(pairs, "账号链接", "社交链接", "主页链接"));
        formData.put("socialName", firstPair(pairs, "姓名"));
        formData.put("socialJob", firstPair(pairs, "职位", "职务"));
        formData.put("fields", pairs);
        for (Map.Entry<String, String> e : pairs.entrySet()) {
            formData.put(e.getKey(), e.getValue());
        }

        Map<String, Object> selectedDirection = new LinkedHashMap<String, Object>();
        selectedDirection.put("name", "报告生产智能体");
        selectedDirection.put("description", "多维度生成调研报告,支持导出需求。");
        selectedDirection.put("enName", "Report Generator");
        selectedDirection.put("color", "linear-gradient(135deg, #a371f7, #58a6ff)");
        selectedDirection.put("icon", "💡");

        Map<String, Object> payload = new LinkedHashMap<String, Object>();
        payload.put("formData", formData);
        payload.put("selectedDirection", selectedDirection);
        payload.put("question", message);
        try {
            return JSON.writeValueAsString(payload);
        } catch (Exception e) {
            return String.valueOf(payload);
        }
    }

    @SuppressWarnings("unchecked")
    public LinkedHashMap<String, String> extractHeaderValuePairs(Map<String, Object> person) {
        LinkedHashMap<String, String> pairs = new LinkedHashMap<String, String>();
        if (person == null) {
            return pairs;
        }

        Object fieldsObj = person.get("fields");
        if (fieldsObj instanceof Map) {
            Map<?, ?> fields = (Map<?, ?>) fieldsObj;
            List<String> order = null;
            Object headersObj = person.get("headers");
            if (headersObj instanceof List) {
                order = (List<String>) headersObj;
            }
            if (order != null && !order.isEmpty()) {
                for (String h : order) {
                    if (h == null || h.trim().isEmpty()) {
                        continue;
                    }
                    Object v = fields.containsKey(h) ? fields.get(h) : null;
                    pairs.put(h.trim(), v == null ? "" : String.valueOf(v).trim());
                }
                for (Map.Entry<?, ?> e : fields.entrySet()) {
                    if (e.getKey() == null) {
                        continue;
                    }
                    String h = String.valueOf(e.getKey()).trim();
                    if (h.isEmpty() || pairs.containsKey(h)) {
                        continue;
                    }
                    pairs.put(h, e.getValue() == null ? "" : String.valueOf(e.getValue()).trim());
                }
                return pairs;
            }
            for (Map.Entry<?, ?> e : fields.entrySet()) {
                if (e.getKey() == null) {
                    continue;
                }
                String h = String.valueOf(e.getKey()).trim();
                if (h.isEmpty()) {
                    continue;
                }
                pairs.put(h, e.getValue() == null ? "" : String.valueOf(e.getValue()).trim());
            }
            if (!pairs.isEmpty()) {
                return pairs;
            }
        }

        Object headersObj = person.get("headers");
        if (headersObj instanceof List) {
            List<String> headers = (List<String>) headersObj;
            for (String h : headers) {
                if (h == null || h.trim().isEmpty()) {
                    continue;
                }
                String key = h.trim();
                Object v = person.get(key);
                if (v == null) {
                    String field = HEADER_TO_FIELD.get(normalizeHeader(key));
                    if (field != null) {
                        v = person.get(field);
                    }
                }
                pairs.put(key, v == null ? "" : String.valueOf(v).trim());
            }
            if (!pairs.isEmpty()) {
                return pairs;
            }
        }

        for (Map.Entry<String, String> e : FIELD_TO_HEADER.entrySet()) {
            if (!person.containsKey(e.getKey())) {
                continue;
            }
            String v = str(person.get(e.getKey()));
            if (v.isEmpty()) {
                continue;
            }
            pairs.put(e.getValue(), v);
        }
        Object extrasObj = person.get("extras");
        if (extrasObj instanceof Map) {
            Map<?, ?> extras = (Map<?, ?>) extrasObj;
            for (Map.Entry<?, ?> e : extras.entrySet()) {
                if (e.getKey() == null) {
                    continue;
                }
                String h = String.valueOf(e.getKey()).trim();
                if (h.isEmpty() || pairs.containsKey(h)) {
                    continue;
                }
                pairs.put(h, e.getValue() == null ? "" : String.valueOf(e.getValue()).trim());
            }
        }
        return pairs;
    }

    private List<String> readHeaders(Row headerRow) {
        List<String> headers = new ArrayList<String>();
        short last = headerRow.getLastCellNum();
        for (int c = 0; c < last; c++) {
            String raw = cellText(headerRow.getCell(c)).trim();
            if (raw.isEmpty()) {
                continue;
            }
            headers.add(raw);
        }
        return headers;
    }

    private Map<String, Object> buildPerson(Row row, List<String> headers, int rowId) {
        Map<String, Object> person = new LinkedHashMap<String, Object>();
        person.put("rowId", String.valueOf(rowId));
        person.put("selected", Boolean.TRUE);
        person.put("headers", new ArrayList<String>(headers));

        LinkedHashMap<String, String> fields = new LinkedHashMap<String, String>();
        for (int c = 0; c < headers.size(); c++) {
            String header = headers.get(c);
            String val = cellText(row.getCell(c)).trim();
            fields.put(header, val);
            String field = HEADER_TO_FIELD.get(normalizeHeader(header));
            if (field != null) {
                person.put(field, val);
            }
        }
        person.put("fields", fields);
        if (!person.containsKey("name") || str(person.get("name")).isEmpty()) {
            person.put("name", firstPair(fields, "姓名"));
        }
        return person;
    }

    private boolean isRowBlank(Row row, int colCount) {
        for (int c = 0; c < colCount; c++) {
            if (!cellText(row.getCell(c)).trim().isEmpty()) {
                return false;
            }
        }
        return true;
    }

    private static String cellText(Cell cell) {
        if (cell == null) {
            return "";
        }
        if (cell.getCellType() == CellType.FORMULA) {
            try {
                return FORMATTER.formatCellValue(cell).trim();
            } catch (Exception e) {
                return "";
            }
        }
        return FORMATTER.formatCellValue(cell).trim();
    }

    private static String str(Object o) {
        return o == null ? "" : String.valueOf(o).trim();
    }

    private static String firstPair(Map<String, String> pairs, String... keys) {
        if (pairs == null || keys == null) {
            return "";
        }
        for (String k : keys) {
            if (pairs.containsKey(k)) {
                String v = pairs.get(k);
                if (v != null && !v.trim().isEmpty()) {
                    return v.trim();
                }
            }
        }
        return "";
    }

    private static String normalizeHeader(String s) {
        if (s == null) {
            return "";
        }
        return s.trim().toLowerCase(Locale.ROOT)
                .replace(" ", "")
                .replace("\u3000", "")
                .replace("_", "");
    }
}
