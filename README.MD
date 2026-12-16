# To Do:

- **CLI:** Unify `work_mode` and `workplace`.
- **ATS integrations:** Add support for additional ATS platforms.
- **Workplace detection:** Improve consistency and coverage. (only specifying us = *remote*?)
- **Salary extraction:** Investigate ways to capture salary information.
- **Duplicates:** De-duplicate postings [same diff location same title]
- **Simplify:** Simplify postings with several locations (keep desired locations only)

---

# Notes & Limitations
---
### Known Assumptions

- **United States without a specified office:** Assumed to be remote, as U.S. requirement but no further details is very likely to indicate this.

- **Apple:** Assumed to be hybrid based on firsthand information from an Apple employee. Apple does not consistently advertise work arrangements.

### Edge Cases
---
#### 1. Expired jobs can return and be classified as new

[Your existing explanation]

**1. Expired jobs can return and be classified as new**

Cleaning deletes jobs older than `MAX_AGE_KEPT_DAYS` (defined in `config.py`) from `jobs_raw`, which is used to build `jobs_clean`. Once deleted, there is no record that the job previously existed.

The job's unique identifier (effectively its primary key) is `(org_name, role_id)`, as defined in `tables.sql`. Once that record is deleted, the job can be saved again if the job board renews, modifies, or updates its posting date.

**Related side effects:**

- **Boards that provide no posted date:** `posted` defaults to the date first seen. If the job remains listed after 360 days, it is deleted and then saved again on the next pull with a fresh date, effectively resetting its retention period. This can repeat indefinitely.
- **Boards that return all listings (e.g., Ashby):** Jobs older than 360 days are still returned, saved, and then deleted during the same cleaning run. They are included in the pull's "new" count, inflating it.

**Why this is intentional:**

This is a deliberate simplicity trade-off:
- It avoids maintaining a separate record of every previously pruned job.
- It allows evergreen postings (e.g., high-turnover or continuously hiring positions) to reappear rather than being permanently excluded.
- It avoids theoretically unbounded storage growth from retaining every deleted job identifier.

If this behavior ever becomes problematic, a separate table could track pruned job IDs and prevent them from being saved again, similar to the former `jobs_pruned` table.