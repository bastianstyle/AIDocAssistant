# Production Incident Runbook

## Database & Vector Index Errors
- Error `ERR-4092`: Occurs during `pgvector` HNSW index rebuilds when `maintenance_work_mem` is insufficient. Resolution: increase `maintenance_work_mem` to at least `512MB` for the migration session and re-run indexing.
- Error `ERR-5018`: Connection pool exhausted on PostgreSQL primary. Resolution: verify active idle transactions and confirm `pool_size` matches worker concurrency.

## API Rate Limiting
Public endpoints enforce 120 requests per minute per client IP. Responses with HTTP status `429` indicate rate limit exhaustion with a `Retry-After` header.
