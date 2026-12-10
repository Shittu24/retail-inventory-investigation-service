package com.ibrahimshittu.inventory.investigation;

import java.time.OffsetDateTime;
import java.util.List;
import java.util.UUID;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.stereotype.Repository;

@Repository
public class WorkflowRepository {

    private final JdbcClient jdbc;

    public WorkflowRepository(JdbcClient jdbc) {
        this.jdbc = jdbc;
    }

    public void lockInvestigation(UUID id) {
        // Hold this row until the service transaction finishes. Two changes to the
        // same investigation cannot both make decisions from an outdated status.
        boolean exists = jdbc.sql("SELECT id FROM investigations WHERE id = :id FOR UPDATE")
                .param("id", id)
                .query(UUID.class)
                .optional()
                .isPresent();

        if (!exists) {
            throw new InvestigationService.NotFoundException();
        }
    }

    public void assign(UUID id, String assignee) {
        jdbc.sql("UPDATE investigations SET assignee = :assignee WHERE id = :id")
                .param("id", id)
                .param("assignee", assignee)
                .update();
    }

    public void start(UUID id) {
        jdbc.sql("UPDATE investigations SET status = 'IN_PROGRESS' WHERE id = :id")
                .param("id", id)
                .update();
    }

    public void resolve(UUID id, String resolution) {
        jdbc.sql("""
                UPDATE investigations
                SET status = 'RESOLVED', resolution = :resolution, resolved_at = CURRENT_TIMESTAMP
                WHERE id = :id
                """)
                .param("id", id)
                .param("resolution", resolution)
                .update();
    }

    public void addEvent(UUID id, String eventType, String actor, String details) {
        jdbc.sql("""
                INSERT INTO investigation_events (investigation_id, event_type, actor, details)
                VALUES (:id, :eventType, :actor, :details)
                """)
                .param("id", id)
                .param("eventType", eventType)
                .param("actor", actor)
                .param("details", details)
                .update();
    }

    public List<InvestigationEvent> history(UUID id, long afterId, int size) {
        // A cursor avoids repeating earlier events when new events arrive.
        return jdbc.sql("""
                SELECT id, event_type, actor, details, created_at
                FROM investigation_events
                WHERE investigation_id = :id AND id > :afterId
                ORDER BY id
                LIMIT :size
                """)
                .param("id", id)
                .param("afterId", afterId)
                .param("size", size)
                .query((row, rowNumber) -> new InvestigationEvent(
                        row.getLong("id"),
                        row.getString("event_type"),
                        row.getString("actor"),
                        row.getString("details"),
                        row.getObject("created_at", OffsetDateTime.class).toInstant()))
                .list();
    }
}
