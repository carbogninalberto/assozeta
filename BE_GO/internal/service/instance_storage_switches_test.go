package service

import (
	"context"
	"encoding/json"
	"reflect"
	"strings"
	"testing"
	"time"

	"github.com/carbogninalberto/assozeta/BE_GO/internal/domain"
	"github.com/carbogninalberto/assozeta/BE_GO/internal/dto"
	"github.com/carbogninalberto/assozeta/BE_GO/internal/updaterrunner"
)

const (
	storageSwitchID = "d1000000-0000-4000-8000-000000000001"
	storageSwitchOp = `{"operation": {"id": "storage-job", "kind": "storage_switch", "status": "queued"}, "storage": {"effective": "garage", "target": "garage"}}`
)

func storageSwitchRequest(requestID, target, password string) domain.RequestObject {
	return domain.RequestObject{
		{Name: "request_id", Value: requestID},
		{Name: "target", Value: target},
		{Name: "password", Value: password},
	}
}

func TestInstanceStorageSwitchOnlyAcceptsThePrivateContract(t *testing.T) {
	runner := &goTasksRunner{}
	actions := newGoTasksActions(runner, &goTasksStore{})
	valid := storageSwitchRequest(storageSwitchID, "garage", "right")
	cases := []any{
		domain.RequestObject{},
		append(append(domain.RequestObject(nil), valid...), domain.RequestField{Name: "extra", Value: true}),
		domain.RequestObject{valid[1], valid[2]},
		storageSwitchRequest("not-a-uuid", "garage", "right"),
		storageSwitchRequest(storageSwitchID, "minIO", "right"),
		storageSwitchRequest(storageSwitchID, "other", "right"),
		[]any{valid},
	}
	for _, body := range cases {
		reply, err := actions.StorageSwitch(context.Background(), BackupActionsRequest{Actor: "owner"}, body)
		if err != nil {
			t.Fatal(err)
		}
		want := domain.RequestObject{{Name: "error", Value: backupActionsBadRequest}}
		if reply.Status != 400 || !reflect.DeepEqual(reply.Body, want) {
			t.Fatalf("%#v: got %d %#v", body, reply.Status, reply.Body)
		}
	}
	if len(runner.calls) != 0 {
		t.Fatalf("runner called %d times", len(runner.calls))
	}
}

func TestInstanceStorageSwitchConfirmsThePasswordBeforeTheRunner(t *testing.T) {
	runner := &goTasksRunner{}
	actions := newGoTasksActions(runner, &goTasksStore{})
	reply, err := actions.StorageSwitch(context.Background(), BackupActionsRequest{Actor: "owner"},
		storageSwitchRequest(storageSwitchID, "garage", "wrong"))
	if err != nil {
		t.Fatal(err)
	}
	want := domain.RequestObject{{Name: "error", Value: "Password non corretta."}}
	if reply.Status != 400 || !reflect.DeepEqual(reply.Body, want) || len(runner.calls) != 0 {
		t.Fatalf("got %d %#v with %d runner calls", reply.Status, reply.Body, len(runner.calls))
	}
}

func TestInstanceStorageSwitchRelaysTheCanonicalRequest(t *testing.T) {
	runner := &goTasksRunner{reply: &updaterrunner.Reply{Status: 202, Body: []byte(storageSwitchOp)}}
	actions := newGoTasksActions(runner, &goTasksStore{})
	reply, err := actions.StorageSwitch(context.Background(), BackupActionsRequest{Actor: "owner"},
		storageSwitchRequest(strings.ToUpper(storageSwitchID), "minio", "right"))
	if err != nil {
		t.Fatal(err)
	}
	if reply.Status != 202 {
		t.Fatalf("status %d", reply.Status)
	}
	if len(runner.calls) != 1 {
		t.Fatalf("runner called %d times", len(runner.calls))
	}
	call := runner.calls[0]
	if call.method != "POST" || call.path != "/storage-switches" || call.timeout != 30*time.Second {
		t.Fatalf("got %s %s %s", call.method, call.path, call.timeout)
	}
	want := `{"request_id": "` + storageSwitchID + `", "actor_id": "owner", "target": "minio"}`
	if string(call.payload) != want {
		t.Fatalf("payload %s, want %s", call.payload, want)
	}
	if strings.Contains(string(call.payload), "password") {
		t.Fatal("password reached the runner")
	}
	value := reply.Body.(domain.RequestObject)
	storage, _ := value.Lookup("storage")
	if !reflect.DeepEqual(storage, domain.RequestObject{
		{Name: "effective", Value: "garage"}, {Name: "target", Value: "garage"},
	}) {
		t.Fatalf("storage %#v", storage)
	}
}

func TestInstanceStorageSwitchReturnsRunnerRefusalUnchanged(t *testing.T) {
	body := `{"error": "Trasferimento non completato.", "code": "storage_copy_failed", "storage": {"effective": "minio", "target": "garage"}, "active": {"id": "storage-job", "storage": {"target": "garage", "status": "failed"}}}`
	runner := &goTasksRunner{reply: &updaterrunner.Reply{Status: 409, Body: []byte(body)}}
	actions := newGoTasksActions(runner, &goTasksStore{})
	reply, err := actions.StorageSwitch(context.Background(), BackupActionsRequest{Actor: "owner"},
		storageSwitchRequest(storageSwitchID, "minio", "right"))
	if err != nil {
		t.Fatal(err)
	}
	if reply.Status != 409 {
		t.Fatalf("status %d", reply.Status)
	}
	got := dto.PythonJSONDumpsCompact(reply.Body)
	var want, normalized any
	if err := json.Unmarshal([]byte(body), &want); err != nil {
		t.Fatal(err)
	}
	if err := json.Unmarshal([]byte(got), &normalized); err != nil {
		t.Fatal(err)
	}
	if !reflect.DeepEqual(normalized, want) {
		t.Fatalf("body %s, want %s", got, body)
	}
}

func TestInstanceUpdatesStatusKeepsStorageInRunnerData(t *testing.T) {
	body := `{"protocol":1,"available":true,"storage":{"effective":"minio","target":null,"status":"idle"},"active":{"id":"active-job","storage":{"effective":"minio","target":"garage"}},"history":[{"id":"old-job","storage":{"effective":"garage","target":"minio"}}]}`
	runner := &surrogateRunner{reply: &updaterrunner.Reply{Status: 200, Body: []byte(body)}}
	admin := &InstanceAdmin{env: InstanceAdminEnvironment{DeploymentMode: "production"}, runner: runner}
	value, err := admin.UpdatesStatus(context.Background())
	if err != nil {
		t.Fatal(err)
	}
	raw, ok := value.(json.RawMessage)
	if !ok {
		t.Fatalf("value %T", value)
	}
	var got, want any
	if err := json.Unmarshal(raw, &got); err != nil {
		t.Fatal(err)
	}
	if err := json.Unmarshal([]byte(body), &want); err != nil {
		t.Fatal(err)
	}
	if !reflect.DeepEqual(got, want) {
		t.Fatalf("status %s, want %s", raw, body)
	}
}
