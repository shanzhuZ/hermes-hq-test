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
                // 按具体类型注册，避免用 Object 序列化器挂多类型导致写响应失败
                builder.serializerByType(LocalDateTime.class, new LocalDateTimeSer());
                builder.serializerByType(OffsetDateTime.class, new OffsetDateTimeSer());
                builder.serializerByType(Instant.class, new InstantSer());
                builder.serializerByType(Timestamp.class, new TimestampSer());
                builder.serializerByType(Date.class, new DateSer());
                builder.serializerByType(java.sql.Date.class, new SqlDateSer());

                SimpleModule module = new SimpleModule("ApiTimeCompatModule");
                module.addSerializer(LocalDateTime.class, new LocalDateTimeSer());
                module.addSerializer(OffsetDateTime.class, new OffsetDateTimeSer());
                module.addSerializer(Instant.class, new InstantSer());
                module.addSerializer(Timestamp.class, new TimestampSer());
                module.addSerializer(Date.class, new DateSer());
                module.addSerializer(java.sql.Date.class, new SqlDateSer());
                builder.modules(new JavaTimeModule(), module);
                builder.featuresToDisable(
                        com.fasterxml.jackson.databind.SerializationFeature.WRITE_DATES_AS_TIMESTAMPS);
            }
        };
    }

    private static void writeFormatted(Object value, JsonGenerator gen) throws IOException {
        String text = ApiTimeCompat.format(value);
        if (text == null) {
            gen.writeNull();
        } else {
            gen.writeString(text);
        }
    }

    private static final class LocalDateTimeSer extends JsonSerializer<LocalDateTime> {
        @Override
        public void serialize(LocalDateTime value, JsonGenerator gen, SerializerProvider serializers)
                throws IOException {
            writeFormatted(value, gen);
        }
    }

    private static final class OffsetDateTimeSer extends JsonSerializer<OffsetDateTime> {
        @Override
        public void serialize(OffsetDateTime value, JsonGenerator gen, SerializerProvider serializers)
                throws IOException {
            writeFormatted(value, gen);
        }
    }

    private static final class InstantSer extends JsonSerializer<Instant> {
        @Override
        public void serialize(Instant value, JsonGenerator gen, SerializerProvider serializers)
                throws IOException {
            writeFormatted(value, gen);
        }
    }

    private static final class TimestampSer extends JsonSerializer<Timestamp> {
        @Override
        public void serialize(Timestamp value, JsonGenerator gen, SerializerProvider serializers)
                throws IOException {
            writeFormatted(value, gen);
        }
    }

    private static final class DateSer extends JsonSerializer<Date> {
        @Override
        public void serialize(Date value, JsonGenerator gen, SerializerProvider serializers)
                throws IOException {
            writeFormatted(value, gen);
        }
    }

    private static final class SqlDateSer extends JsonSerializer<java.sql.Date> {
        @Override
        public void serialize(java.sql.Date value, JsonGenerator gen, SerializerProvider serializers)
                throws IOException {
            writeFormatted(value, gen);
        }
    }
}
