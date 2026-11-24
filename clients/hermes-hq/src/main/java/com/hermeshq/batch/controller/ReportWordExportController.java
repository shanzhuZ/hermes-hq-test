package com.hermeshq.batch.controller;

import com.hermeshq.batch.service.ReportWordExportService;
import com.hermeshq.batch.service.ReportWordExportService.ZipExportResult;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.net.URLEncoder;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * 历史成报批量导出 Word（ZIP：每人一个 docx）。
 * 契约对齐 hermes-xa {@code POST /api/report/export/word}。
 */
@RestController
@RequestMapping("/api/report/export")
public class ReportWordExportController {

    @Autowired
    private ReportWordExportService reportWordExportService;

    /**
     * 批量导出成报 Word。
     * <p>
     * Body：{@code { "taskIds":["..."], "batchIds":["..."] }}，二者至少一个非空；
     * 成功返回 {@code application/zip}；无可导出成报或参数错误返回 JSON 400。
     */
    @PostMapping("/word")
    public ResponseEntity<?> exportWord(@RequestBody(required = false) Object req) {
        try {
            List<String> taskIds = extractStringList(req, "taskIds", "task_ids");
            List<String> batchIds = extractStringList(req, "batchIds", "batch_ids");
            // 兼容只传单个 batchId
            if (batchIds.isEmpty() && req instanceof Map) {
                Object one = ((Map<?, ?>) req).get("batchId");
                if (one == null) {
                    one = ((Map<?, ?>) req).get("batch_id");
                }
                if (one != null) {
                    String s = String.valueOf(one).trim();
                    if (!s.isEmpty()) {
                        batchIds.add(s);
                    }
                }
            }
            if (taskIds.isEmpty() && batchIds.isEmpty()) {
                return badRequest("taskIds 与 batchIds 不能同时为空");
            }

            ZipExportResult result = reportWordExportService.buildWordZip(taskIds, batchIds);
            String zipName = result.getFileName();
            String encoded;
            try {
                encoded = URLEncoder.encode(zipName, "UTF-8").replace("+", "%20");
            } catch (Exception e) {
                encoded = "reports.zip";
            }

            HttpHeaders headers = new HttpHeaders();
            headers.setContentType(MediaType.parseMediaType("application/zip"));
            headers.set(HttpHeaders.CONTENT_DISPOSITION,
                    "attachment; filename=\"" + zipName + "\"; filename*=UTF-8''" + encoded);
            headers.setContentLength(result.getZipBytes().length);
            // 便于前端展示导出统计（可选读响应头）
            headers.set("X-Export-Count", String.valueOf(result.getExportedCount()));
            headers.set("X-Skip-Count", String.valueOf(result.getSkippedCount()));
            headers.set("Access-Control-Expose-Headers",
                    "Content-Disposition, X-Export-Count, X-Skip-Count");

            return new ResponseEntity<byte[]>(result.getZipBytes(), headers, HttpStatus.OK);
        } catch (IllegalArgumentException e) {
            return badRequest(e.getMessage());
        } catch (Exception e) {
            Map<String, Object> err = new LinkedHashMap<String, Object>();
            err.put("error", "word_export_failed");
            err.put("detail", e.getMessage());
            return ResponseEntity.status(HttpStatus.INTERNAL_SERVER_ERROR).body(err);
        }
    }

    private ResponseEntity<Map<String, Object>> badRequest(String message) {
        Map<String, Object> err = new LinkedHashMap<String, Object>();
        err.put("error", "bad_request");
        err.put("message", message == null ? "" : message);
        return ResponseEntity.status(HttpStatus.BAD_REQUEST)
                .contentType(MediaType.APPLICATION_JSON)
                .body(err);
    }

    private static List<String> extractStringList(Object req, String key1, String key2) {
        List<String> out = new ArrayList<String>();
        if (!(req instanceof Map)) {
            return out;
        }
        Map<?, ?> map = (Map<?, ?>) req;
        Object ids = map.get(key1);
        if (ids == null) {
            ids = map.get(key2);
        }
        if (ids instanceof List) {
            for (Object o : (List<?>) ids) {
                if (o == null) {
                    continue;
                }
                String s = String.valueOf(o).trim();
                if (!s.isEmpty() && !out.contains(s)) {
                    out.add(s);
                }
            }
        } else if (ids instanceof String) {
            String s = ((String) ids).trim();
            if (!s.isEmpty()) {
                out.add(s);
            }
        }
        return out;
    }
}
