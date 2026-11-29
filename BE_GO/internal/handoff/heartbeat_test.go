package handoff

import "testing"

func TestHeartbeatSQLCommitsAsynchronouslyInItsOwnStatement(t *testing.T) {
	got := HeartbeatSQL("runtime,operation_id", "$2")
	want := "SELECT runtime,operation_id FROM public.assozeta_handoff_heartbeat($1,'go',$2), set_config('synchronous_commit','off',true)"
	if got != want {
		t.Fatalf("heartbeat SQL = %q", got)
	}
}
