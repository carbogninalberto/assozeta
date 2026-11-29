package handoff

// asyncCommit turns synchronous_commit off until the end of the current
// transaction, so its COMMIT does not wait for a WAL flush.
const asyncCommit = "set_config('synchronous_commit','off',true)"

// HeartbeatSQL is one assozeta_handoff_heartbeat call, run as its own implicit
// transaction, that commits without waiting for the WAL flush. Every Go consumer
// heartbeats once a second, so these commits were most of the idle fsyncs.
//
// This is crash-safe because a heartbeat only records liveness (heartbeat_at,
// heartbeat_seq, and the consumer registration it upserts): it reads, but never
// changes, the ownership row. A Postgres crash can lose at most the last few
// beats, which makes a consumer look staler, never fresher, and the next beat
// re-registers it. Any synchronous commit that acts on what it saw, such as a
// freeze acknowledgement or the updater's transfer, flushes the WAL up to and
// including the beat. Callers must not run it inside a transaction that does
// anything else: the setting would cover that transaction's commit too.
//
// role is a SQL literal or placeholder, for example "'durable'" or "$2".
func HeartbeatSQL(columns, role string) string {
	return "SELECT " + columns + " FROM public.assozeta_handoff_heartbeat($1,'go'," + role + "), " + asyncCommit
}
