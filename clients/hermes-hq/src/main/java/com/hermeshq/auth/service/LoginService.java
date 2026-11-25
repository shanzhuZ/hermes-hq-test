package com.hermeshq.auth.service;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.hermeshq.common.Result;
import org.elasticsearch.action.search.SearchRequest;
import org.elasticsearch.action.search.SearchResponse;
import org.elasticsearch.client.RequestOptions;
import org.elasticsearch.client.RestHighLevelClient;
import org.elasticsearch.index.query.BoolQueryBuilder;
import org.elasticsearch.index.query.QueryBuilders;
import org.elasticsearch.search.SearchHit;
import org.elasticsearch.search.SearchHits;
import org.elasticsearch.search.builder.SearchSourceBuilder;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Qualifier;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;

import java.util.HashMap;
import java.util.Map;

/**
 * 登录：按账密查 ES，返回 user_id（对齐 hermes-xa）。
 */
@Service
public class LoginService {

    private static final Logger log = LoggerFactory.getLogger(LoginService.class);

    private static final ObjectMapper JSON = new ObjectMapper();

    @Autowired
    @Qualifier("restHighLevelClient5602")
    private RestHighLevelClient restHighLevelClient5602;

    @Value("${es.login-index:hermes_xa_login_info}")
    private String loginIndex;

    /**
     * 账密登录。
     */
    public Result login(String userName, String passWord) {
        try {
            if (userName == null || userName.trim().isEmpty()) {
                return new Result(400, "用户名不能为空", 0, 0, null);
            }
            if (passWord == null || passWord.trim().isEmpty()) {
                return new Result(400, "密码不能为空", 0, 0, null);
            }

            userName = userName.trim();
            passWord = passWord.trim();

            BoolQueryBuilder queryBuilder = QueryBuilders.boolQuery()
                    .must(QueryBuilders.termQuery("username.keyword", userName))
                    .must(QueryBuilders.termQuery("password.keyword", passWord));

            SearchRequest searchRequest = new SearchRequest(loginIndex);
            SearchSourceBuilder sourceBuilder = new SearchSourceBuilder();
            sourceBuilder.query(queryBuilder);
            sourceBuilder.size(1);
            searchRequest.source(sourceBuilder);

            log.info("login ES DSL => {}", sourceBuilder.toString());

            SearchResponse response = restHighLevelClient5602.search(
                    searchRequest, RequestOptions.DEFAULT);

            SearchHits hits = response.getHits();
            if (hits.getTotalHits() != null && hits.getTotalHits().value > 0
                    && hits.getHits() != null && hits.getHits().length > 0) {
                SearchHit hit = hits.getHits()[0];
                @SuppressWarnings("unchecked")
                Map<String, Object> source = JSON.readValue(hit.getSourceAsString(), Map.class);
                Object userId = source.get("user_id");
                if (userId == null || String.valueOf(userId).trim().isEmpty()) {
                    return new Result(400, "账号未配置user_id", 0, 0, null);
                }

                Map<String, Object> records = new HashMap<String, Object>();
                records.put("user_id", String.valueOf(userId));
                return new Result(200, "登录成功", 1, 1, records);
            }
            return new Result(400, "用户名或密码错误", 0, 0, null);
        } catch (Exception e) {
            log.error("login error", e);
            return new Result(400, "登录异常", 0, 0, null);
        }
    }
}
