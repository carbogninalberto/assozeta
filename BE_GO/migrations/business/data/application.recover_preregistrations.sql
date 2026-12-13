WITH creation AS (
    SELECT entry.object_pk, MIN(entry.timestamp) AS submitted_at
    FROM auditlog_logentry entry
    JOIN django_content_type ct ON ct.id = entry.content_type_id
    JOIN application_subscription sub ON sub.subscription_id::text = entry.object_pk
    WHERE ct.app_label = 'application' AND ct.model = 'subscription'
      AND entry.action = 0 AND sub.preregistered_at IS NULL
    GROUP BY entry.object_pk
    HAVING COUNT(*) = 1
       AND MAX(CASE WHEN entry.changes->'start_date'->>1 = sub.start_date::text || ' 00:00:00+00:00' AND entry.changes->'end_date'->>1 = sub.end_date::text || ' 00:00:00+00:00'
                     AND (sub.creation_date AT TIME ZONE 'UTC')::date = sub.start_date AND entry.timestamp < sub.creation_date
                    THEN 1 ELSE 0 END) = 1
)
UPDATE application_subscription AS sub SET preregistered_at = creation.submitted_at
FROM creation WHERE sub.subscription_id::text = creation.object_pk;
