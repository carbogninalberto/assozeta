package service

import (
	"context"
	"encoding/json"
	"errors"
	"io"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
	"time"

	"github.com/carbogninalberto/assozeta/BE_GO/internal/config"
	"github.com/carbogninalberto/assozeta/BE_GO/internal/domain"
	"github.com/carbogninalberto/assozeta/BE_GO/internal/dto"
	"github.com/carbogninalberto/assozeta/BE_GO/internal/whatsapp"
)

type whatsAppTestStore struct {
	whatsAppSettingsStore
	delivery *domain.WhatsAppTest
}

func (s *whatsAppTestStore) ClaimLease(_ context.Context, apply func(json.RawMessage) (json.RawMessage, error)) (bool, error) {
	updated, err := apply(s.row.DiagnosticResults)
	if updated != nil {
		s.row.DiagnosticResults = updated
	}
	return updated != nil, err
}

func (s *whatsAppTestStore) QueueWhatsAppTest(_ context.Context, candidate domain.WhatsAppTest, check func(*domain.InstanceAdminRow, *domain.WhatsAppTest) (*domain.InstanceAdminUpdate, error)) error {
	var existing *domain.WhatsAppTest
	if s.delivery != nil && s.delivery.ID == candidate.ID {
		existing = s.delivery
	}
	update, err := check(s.row, existing)
	if update != nil {
		s.row.DiagnosticResults = update.DiagnosticResults
		s.delivery = &candidate
	}
	return err
}

func TestWhatsAppOperations(t *testing.T) {
	// No sends may occur during listing, registration or enqueue.
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path != "/v23.0/456/message_templates" || r.Header.Get("Authorization") != "Bearer fixture-access" {
			t.Errorf("unexpected WhatsApp request %s", r.URL.Path)
			w.WriteHeader(400)
			return
		}
		if r.Method == "POST" {
			body, _ := io.ReadAll(r.Body)
			if !strings.Contains(string(body), `"category":"UTILITY"`) || !strings.Contains(string(body), `"example":{"body_text":[["Eva","18:30"]]}`) {
				t.Error("invalid UTILITY template definition")
			}
			io.WriteString(w, `{"status":"PENDING","id":"fixture-access"}`)
			return
		}
		if query := r.URL.Query(); query.Get("status") == "" && query.Get("after") == "" {
			io.WriteString(w, `{"data":[{"name":"pending","language":"it","status":"PENDING"}],"paging":{"next":"unused","cursors":{"after":"next"}}}`)
			return
		}
		io.WriteString(w, `{"data":[{"name":"reminder","language":"it","status":"APPROVED","components":[{"type":"BODY","text":"Ciao {{1}}, alle {{2}}."}]}]}`)
	}))
	defer server.Close()
	store := &whatsAppTestStore{whatsAppSettingsStore: whatsAppSettingsStore{row: &domain.InstanceAdminRow{
		SelfHosted: true, IntegrationSettings: json.RawMessage("{}"), DiagnosticResults: json.RawMessage("{}"),
	}}}
	env := InstanceAdminEnvironment{WhatsApp: config.WhatsAppSettings{PhoneID: "123", AccountID: "456", AccessToken: "fixture-access",
		APIVersion: "v23.0", BaseURL: server.URL, Routes: "{}"}}
	admin := NewInstanceAdmin(store, nil, env, time.Now)
	service := NewInstanceOutbound(admin, store, nil, nil, time.Now)
	call := func(body string, expected int) map[string]any {
		t.Helper()
		value, err := dto.ParsePythonJSONBytes([]byte(body))
		if err != nil {
			t.Fatal(err)
		}
		reply, err := service.WhatsAppOperation(context.Background(), value)
		var failure *InstanceAdminResponse
		if expected == 200 {
			if err != nil {
				t.Fatal(err)
			}
		} else if !errors.As(err, &failure) || failure.Status != expected {
			t.Fatalf("wanted %d, got %v", expected, err)
		}
		return reply
	}
	call(`{"revision":1,"action":"list"}`, 409)
	options := call(`{"revision":0,"action":"list"}`, 200)["templates"].([]whatsapp.Template)
	if len(options) != 2 || options[0].Supported || !options[1].Supported || options[1].ParameterCount != 2 {
		t.Fatal(options)
	}
	const fields = `"revision":0,"name":"reminder","language":"it","body":"Ciao {{1}}, alle {{2}}."`
	const register = `{` + fields + `,"action":"register","examples":["Eva","18:30"],"confirmed":true}`
	call(strings.Replace(register, "true", "false", 1), 400)
	if reply := call(register, 200); len(reply) != 1 || reply["status"] != "PENDING" {
		t.Fatal("registration must return review status only")
	}
	call(register, 429)
	const send = `{` + fields + `,"action":"send","parameters":["Èva","18:30"],"confirmed":true,"recipient":"0039 333 1234567","request_id":"18d24e57-50ba-4dc3-aa2f-0042cba30a6f"}`
	call(strings.Replace(send, "Ciao", "Modifica", 1), 409)
	call(strings.Replace(send, "18:30", `18\n30`, 1), 400)
	if store.delivery != nil {
		t.Fatal("queued before confirmation")
	}
	result := call(send, 200)
	if d := store.delivery; d == nil || result["status"] != "queued" || d.Event != "test:123:456:multi" || d.Body != `["\u00c8va","18:30"]` || d.Recipient != "+393331234567" {
		t.Fatalf("incorrect delivery %+v", d)
	}
	store.delivery.Status = "delivered"
	if replay := call(send, 200); replay["status"] != "delivered" || result["id"] != replay["id"] {
		t.Fatal("replay did not return original delivery")
	}
	call(strings.Replace(send, "1234567", "7654321", 1), 409)
	call(strings.Replace(send, "18d24e57", "18d24e58", 1), 429)
}
