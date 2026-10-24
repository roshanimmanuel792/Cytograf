-- Q12 / W14: audit transitions per table and target state (rows written only by the audit trigger).
SELECT entity_table, action, count(*) AS n FROM audit_events GROUP BY entity_table, action ORDER BY 1, 2
