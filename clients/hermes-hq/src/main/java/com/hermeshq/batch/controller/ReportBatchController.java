package com.hermeshq.batch.controller;

import com.hermeshq.batch.service.ReportBatchExcelService;
import com.hermeshq.batch.service.ReportBatchStartService;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.multipart.MultipartFile;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * Excel 批量公开资料核查。入参/出参对齐 hermes-xa，前端无需改动。
 * <p>
 * 接口1 解析 Excel → 前端表格确认；接口2 提交最终人员 → 循环下发；
 * 接口3 按 taskId 数组查状态（轮询）。
 */
@RestController
@RequestMapping("/api/report/batch")
public class ReportBatchController {

    @Autowired
    private ReportBatchExcelService reportBatchExcelService;

    @Autowired
    private ReportBatchStartService reportBatchStartService;

    /**
     * 接口1：上传 Excel，解析人员表返回前端渲染。
     * <p>
     * {@code multipart/form-data}，字段名 {@code file}。
     */
    @PostMapping(value = "/parse", consumes = MediaType.MULTIPART_FORM_DATA_VALUE)
    public ResponseEntity<Map<String, Object>> parseExcel(@RequestParam("file") MultipartFile file) {
        try {
            Map<String, Object> body = reportBatchExcelService.parseExcel(file);
            return ResponseEntity.ok(body);
        } catch (IllegalArgumentException e) {
            return badRequest(e.getMessage());
        } catch (Exception e) {
            Map<String, Object> err = new LinkedHashMap<String, Object>();
            err.put("error", "excel_parse_failed");
            err.put("detail", e.getMessage());
            return ResponseEntity.status(HttpStatus.INTERNAL_SERVER_ERROR).body(err);
        }
    }

    /**
     * 接口2：提交前端确认后的人员列表，循环创建公开资料核查任务。
     * <p>
     * Body 示例（与解析接口 persons 结构一致，可删改后回传）：
     * <pre>
     * {
     *   "fileName": "guest_list.xlsx",
     *   "persons": [{
     *     "rowId":"1",
     *     "selected":true,
     *     "headers":["姓名","职位","联系电话"],
     *     "fields":{"姓名":"...","职位":"...","联系电话":"..."},
     *     "name":"..."
     *   }]
     * }
     * </pre>
     */
    @PostMapping("/start")
    public ResponseEntity<Map<String, Object>> startBatch(@RequestBody Object req) {
        try {
            String fileName = extractFileName(req);
            String userId = extractUserId(req);
            List<Map<String, Object>> persons = extractPersons(req);
            Map<String, Object> body = reportBatchStartService.startBatch(fileName, persons, userId);
            return ResponseEntity.status(HttpStatus.ACCEPTED).body(body);
        } catch (IllegalArgumentException e) {
            return badRequest(e.getMessage());
        } catch (Exception e) {
            Map<String, Object> err = new LinkedHashMap<String, Object>();
            err.put("error", "batch_start_failed");
            err.put("detail", e.getMessage());
            return ResponseEntity.status(HttpStatus.INTERNAL_SERVER_ERROR).body(err);
        }
    }

    /**
     * 接口3：按 taskId 数组批量查任务状态，供前端轮询。
     * <p>
     * Body 示例：{@code { "batchId":"...", "taskIds": ["uuid-1", "uuid-2"] }}，也可直接传字符串数组。
     * {@code allstatus=true}（及 {@code allDone=true}）时可停止轮询。
     */
    @PostMapping("/status")
    public ResponseEntity<Map<String, Object>> batchStatus(@RequestBody Object req) {
        try {
            String batchId = extractBatchId(req);
            List<String> taskIds = extractTaskIds(req);
            Map<String, Object> body = reportBatchExcelService.queryTaskStatuses(taskIds, batchId);
            return ResponseEntity.ok(body);
        } catch (IllegalArgumentException e) {
            return badRequest(e.getMessage());
        } catch (Exception e) {
            Map<String, Object> err = new LinkedHashMap<String, Object>();
            err.put("error", "batch_status_failed");
            err.put("detail", e.getMessage());
            return ResponseEntity.status(HttpStatus.INTERNAL_SERVER_ERROR).body(err);
        }
    }

    private String extractFileName(Object req) {
        if (!(req instanceof Map)) {
            return "";
        }
        Map<?, ?> map = (Map<?, ?>) req;
        Object v = map.get("fileName");
        if (v == null) {
            v = map.get("file_name");
        }
        if (v == null) {
            v = map.get("excelName");
        }
        return v == null ? "" : String.valueOf(v).trim();
    }

    private String extractUserId(Object req) {
        if (!(req instanceof Map)) {
            return "";
        }
        Map<?, ?> map = (Map<?, ?>) req;
        Object v = map.get("userId");
        if (v == null) {
            v = map.get("user_id");
        }
        return v == null ? "" : String.valueOf(v).trim();
    }

    private String extractBatchId(Object req) {
        if (!(req instanceof Map)) {
            return "";
        }
        Map<?, ?> map = (Map<?, ?>) req;
        Object v = map.get("batchId");
        if (v == null) {
            v = map.get("batch_id");
        }
        return v == null ? "" : String.valueOf(v).trim();
    }

    private List<String> extractTaskIds(Object req) {
        if (req == null) {
            throw new IllegalArgumentException("请求体不能为空");
        }
        if (req instanceof List) {
            return castStringList((List<?>) req);
        }
        if (req instanceof Map) {
            Map<?, ?> map = (Map<?, ?>) req;
            Object ids = map.get("taskIds");
            if (ids == null) {
                ids = map.get("task_ids");
            }
            if (ids == null) {
                ids = map.get("ids");
            }
            if (ids instanceof List) {
                return castStringList((List<?>) ids);
            }
            if (ids instanceof String) {
                List<String> one = new ArrayList<String>();
                one.add((String) ids);
                return one;
            }
            throw new IllegalArgumentException("请求体需包含 taskIds 数组");
        }
        throw new IllegalArgumentException("请求体格式不正确");
    }

    private List<String> castStringList(List<?> raw) {
        List<String> out = new ArrayList<String>();
        if (raw == null) {
            return out;
        }
        for (Object o : raw) {
            if (o == null) {
                continue;
            }
            String s = String.valueOf(o).trim();
            if (!s.isEmpty()) {
                out.add(s);
            }
        }
        return out;
    }

    private List<Map<String, Object>> extractPersons(Object req) {
        if (req == null) {
            throw new IllegalArgumentException("请求体不能为空");
        }
        if (req instanceof List) {
            return castPersonList((List<?>) req);
        }
        if (req instanceof Map) {
            Map<?, ?> map = (Map<?, ?>) req;
            Object persons = map.get("persons");
            if (persons == null) {
                persons = map.get("list");
            }
            if (persons == null) {
                persons = map.get("rows");
            }
            if (persons instanceof List) {
                return castPersonList((List<?>) persons);
            }
            throw new IllegalArgumentException("请求体需包含 persons 数组");
        }
        throw new IllegalArgumentException("请求体格式不正确");
    }

    private List<Map<String, Object>> castPersonList(List<?> raw) {
        List<Map<String, Object>> out = new ArrayList<Map<String, Object>>();
        for (Object o : raw) {
            if (o instanceof Map) {
                Map<?, ?> m = (Map<?, ?>) o;
                Map<String, Object> row = new LinkedHashMap<String, Object>();
                for (Map.Entry<?, ?> e : m.entrySet()) {
                    if (e.getKey() != null) {
                        row.put(String.valueOf(e.getKey()), e.getValue());
                    }
                }
                out.add(row);
            }
        }
        return out;
    }

    private ResponseEntity<Map<String, Object>> badRequest(String msg) {
        Map<String, Object> err = new LinkedHashMap<String, Object>();
        err.put("error", msg == null ? "bad_request" : msg);
        return ResponseEntity.badRequest().body(err);
    }
}
