-- Q13: split leakage/coverage check. Every fold has exactly one test subject under LOSO, all folds present,
-- every subject tested once. Covers the invariants constraints cannot (fold < n_folds, full coverage).
SELECT s.split_id, s.strategy, s.n_folds,
       count(DISTINCT sa.fold) AS folds_present,
       count(DISTINCT sa.subject_id) FILTER (WHERE sa.partition = 'test') AS subjects_tested,
       count(DISTINCT sa.subject_id) AS subjects_assigned,
       bool_and(sa.fold < s.n_folds) AS folds_in_range
FROM splits s JOIN split_assignments sa ON sa.split_id = s.split_id
WHERE s.split_id = %(split_id)s
GROUP BY s.split_id, s.strategy, s.n_folds
