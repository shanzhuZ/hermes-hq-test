package com.hermeshq.config;

import com.fasterxml.jackson.core.JsonGenerator;
import com.fasterxml.jackson.databind.JsonSerializer;
import com.fasterxml.jackson.databind.SerializerProvider;
import com.fasterxml.jackson.databind.module.SimpleModule;
import com.fasterxml.jackson.datatype.jsr310.JavaTimeModule;
import com.hermeshq.task.service.ApiTimeCompat;
import org.springframework.boot.autoconfigure.jackson.Jackson2ObjectMapperBuilderCustomizer;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.http.converter.json.Jackson2ObjectMapperBuilder;

import java.io.IOException;
import java.sql.Timestamp;
import java.time.Instant;
import java.time.LocalDateTime;
import java.time.OffsetDateTime;
import java.util.Date;

/**
 * JSON 序列化时间统一去掉中间 {@code T}（与 {@link ApiTimeCompat} 一致）。
 */
@Configuration
public class JacksonTimeConfig {

    @Bean
    public Jackson2ObjectMapperBuilderCustomizer apiTimeCustomizer() {
        return new Jackson2ObjectMapperBuilderCustomizer() {
            @Override
            public void customize(Jackson2ObjectMapperBuilder builder) {
                TimeSerializer ser = new TimeSerializer();
                // serializerByType 优先于 JavaTimeModule 默认 ISO（带 T）
                builder.serializerByType(LocalDateTime.class, ser);
                builder.serializerByType(OffsetDateTime.class, ser);
                builder.serializerByType(Instant.class, ser);
                builder.serializerByType(Timestamp.class, ser);
                builder.serializerByType(Date.class, ser);
                builder.serializerByType(java.sql.Date.class, ser);

                SimpleModule module = new SimpleModule("ApiTimeCompatModule");
                module.addSerializer(LocalDateTime.class, ser);
                module.addSerializer(OffsetDateTime.class, ser);
                module.addSerializer(Instant.class, ser);
                module.addSerializer(Timestamp.class, ser);
                module.addSerializer(Date.class, ser);
                builder.modules(new JavaTimeModule(), module);
                builder.featuresToDisable(
                        com.fasterxml.jackson.databind.SerializationFeature.WRITE_DATES_AS_TIMESTAMPS);
            }
        };
    }

    private static final class TimeSerializer extends JsonSerializer<Object> {
        @Override
        public void serialize(Object value, JsonGenerator gen, SerializerProvider serializers)
                throws IOException {
            String text = ApiTimeCompat.format(value);
            if (text == null) {
                gen.writeNull();
            } else {
                gen.writeString(text);
            }
        }
    }
}
