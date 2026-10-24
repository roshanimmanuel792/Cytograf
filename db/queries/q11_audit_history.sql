-- Q11 / W14: state history of one job/run with time since the previous event (LAG).
SELECT audit_event_id, action, details ->> 'from' AS from_status,
       event_time - lag(event_time) OVER (ORDER BY audit_event_id) AS since_previous_event
FROM audit_events WHERE entity_table = %(entity_table)s AND entity_id = %(entity_id)s
ORDER BY audit_event_id
