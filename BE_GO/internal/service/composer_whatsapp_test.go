package service

import (
	"context"
	"encoding/json"
	"errors"
	"io"
	"net/http"
	"net/http/httptest"
	"slices"
	"strings"
	"testing"
	"time"

	"github.com/carbogninalberto/assozeta/BE_GO/internal/config"
	"github.com/carbogninalberto/assozeta/BE_GO/internal/domain"
)

func TestComposerWhatsAppRender(t *testing.T) {
	const local = "Ciao {{customer_name}}, ti aspettiamo il {{date}} alle {{time}}."
	values := map[string]string{"customer_name": "Giulia Rossi", "date": "15/09/2026", "time": "17:00"}
	const text = "Ciao Giulia Rossi, ti aspettiamo il 15/09/2026 alle 17:00."
	for _, tc := range []struct {
		approved, copy, want string
		parameters           []string
	}{
		{"Avviso.", "Avviso.", "Avviso.", []string{}},
		{"Avviso. {{1}} A presto!", local, "Avviso. " + text + " A presto!", []string{text}},
		{"Ciao {{1}}, ti aspettiamo il {{2}} alle {{3}}.", local, text, []string{"Giulia Rossi", "15/09/2026", "17:00"}},
	} {
		info := domain.MessageTranslation{Body: tc.approved, ParameterCount: len(tc.parameters)}
		body, preview, err := renderTranslation(info, tc.copy, values, text)
		if err != nil || body != tc.want || !slices.Equal(preview.Parameters, tc.parameters) || preview.Parameters == nil {
			t.Fatalf("body=%q preview=%+v err=%v", body, preview, err)
		}
		if len(tc.parameters) != 1 {
			if _, _, err := renderTranslation(info, tc.copy+"!", values, text); err == nil {
				t.Error("allowed change to fixed copy")
			}
		}
	}
	info := domain.MessageTranslation{Body: "{{1}} {{2}}", ParameterCount: 2}
	for _, invalid := range [][]string{{"one"}, {"one", ""}, {"one", "line\nbreak"}, {"one", strings.Repeat("è", 1024)}} {
		if _, err := composeWhatsApp(info, invalid); err == nil {
			t.Error("accepted invalid parameters")
		}
	}
	if body, err := composeWhatsApp(info, []string{"{{2}} $1", "🕕"}); err != nil || body != "{{2}} $1 🕕" {
		t.Fatal("recursively interpreted edited text")
	}
}

type composerStore struct {
	outgoingTestStore
	primary  bool
	template domain.MessageTemplate
	queued   []domain.OutgoingMessage
	pending  *domain.MessageDeliveryStatus
}
type composerTx struct {
	*outgoingTestTx
	composer *composerStore
}

func (s *composerStore) BeginMessageTemplates(context.Context) (domain.MessageTemplateTransaction, error) {
	return &composerTx{&outgoingTestTx{store: &s.outgoingTestStore}, s}, nil
}
func (t *composerTx) WhatsAppPrimary(context.Context, string) (bool, error) {
	return t.composer.primary, nil
}
func (t *composerTx) OutgoingTranslation(context.Context, string, string, string) (string, error) {
	if t.store.row.Status == "preview" {
		return "invito/it", nil
	}
	return "", nil
}
func (t *composerTx) LockMessageTemplate(context.Context, string, string) (domain.MessageTemplate, error) {
	return t.composer.template, nil
}
func (t *composerTx) QueueWhatsApp(_ context.Context, row domain.OutgoingMessage, _ time.Time) error {
	t.composer.queued = append(t.composer.queued, row)
	return nil
}
func (t *composerTx) LatestWhatsApp(_ context.Context, _, _, _, _, body string) (*domain.MessageDeliveryStatus, error) {
	if t.composer.pending != nil && t.composer.pending.Body == body {
		return t.composer.pending, nil
	}
	return nil, nil
}

func TestComposerWhatsAppConfirmation(t *testing.T) {
	ctx := context.Background()
	account := &domain.Account{ID: "actor", Role: domain.RoleAssociation, Active: true}
	identity := domain.ResolvedIdentity{Actor: account, Effective: account, ScopeUser: account}
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Method != "GET" || r.URL.Path != "/v23.0/67890/message_templates" {
			t.Error("unexpected provider call")
		}
		io.WriteString(w, `{"data":[
			{"name":"invito","status":"APPROVED","language":"it","components":[{"type":"BODY","text":"Ciao {{1}}, alle {{2}}."}]},
			{"name":"echo","status":"APPROVED","language":"it","components":[{"type":"BODY","text":"fake-secret"}]},
			{"name":"review","status":"PENDING","language":"it","components":[{"type":"BODY","text":"draft"}]}
		]}`)
	}))
	defer server.Close()
	cfg := config.WhatsAppSettings{BaseURL: server.URL, APIVersion: "v23.0", PhoneID: "12345", AccountID: "67890", AccessToken: "fake-secret"}
	now := time.Now()
	store := &composerStore{template: domain.MessageTemplate{ID: "tmpl", Channel: "whatsapp", WhatsAppTemplate: "invito/it", UpdatedAt: now, Enabled: true}}
	svc := NewMessageTemplates(store, nil, time.Now)
	calls := 0
	svc.SetWhatsApp(func(context.Context) (config.WhatsAppSettings, error) { calls++; return cfg, nil })
	catalog, err := svc.WhatsAppCatalog(ctx, identity, "", "")
	if err != nil || len(catalog.Templates) != 0 || calls != 0 {
		t.Fatal("non-primary association accessed provider")
	}
	store.primary = true
	catalog, err = svc.WhatsAppCatalog(ctx, identity, "", "")
	if err != nil || len(catalog.Templates) != 1 {
		t.Fatalf("catalog: %+v %v", catalog, err)
	}
	encoded, _ := json.Marshal(catalog)
	if strings.Contains(string(encoded), cfg.PhoneID) || strings.Contains(string(encoded), cfg.AccessToken) {
		t.Error("private configuration leaked")
	}
	store.row = domain.OutgoingMessage{ID: "preview", TemplateID: store.template.ID, Channel: "whatsapp", Status: "preview", Recipient: "+393331234567", Body: "Ciao Giulia Rossi, alle 17:00.",
		Snapshot: domain.MessageSnapshot{Version: composerVersion(now), Sender: catalog.sender, WhatsApp: &domain.MessageTranslationPreview{MessageTranslation: catalog.Templates[0], Parameters: []string{"Giulia Rossi", "17:00"}}}}
	data := domain.RequestObject{{Name: "action", Value: "send"}, {Name: "body", Value: "Text changed"}, {Name: "parameters", Value: []any{"Giulia Rossi", "18:30"}}}
	act := func() (OutgoingMessageResult, error) {
		return svc.Action(ctx, identity, "preview", "", data, domain.LoginAuditContext{})
	}
	if _, err := act(); err == nil {
		t.Fatal("accepted different fixed text")
	}
	data[1].Value = "Ciao Giulia Rossi, alle 18:30."
	cfg.PhoneID = "55555"
	if _, err := act(); !errors.Is(err, ErrStalePreview) {
		t.Fatalf("changed sender: %v", err)
	}
	cfg.PhoneID = "12345"
	store.template.UpdatedAt = now.Add(time.Hour)
	if _, err := act(); !errors.Is(err, ErrStalePreview) {
		t.Fatalf("changed template: %v", err)
	}
	store.template.UpdatedAt = now
	store.pending = &domain.MessageDeliveryStatus{Body: data[1].Value.(string), Status: "unknown"}
	if _, err := act(); !errors.Is(err, ErrWhatsAppPending) {
		t.Fatal("duplicate unsettled message")
	}
	store.pending = nil
	if len(store.queued) != 0 {
		t.Fatal("queued stale message")
	}
	result, err := act()
	if err != nil || result.Status != "queued" || result.CanOpenWhatsApp || !result.CanSend || len(store.queued) != 1 || store.queued[0].Snapshot.WhatsApp.Parameters[1] != "18:30" {
		t.Fatalf("queued: %+v %v", result, err)
	}
	count := calls
	for _, status := range []string{"queued", "unknown", "sent", "delivered", "read"} {
		store.row.Status = status
		if result, err := act(); err != nil || result.Status != status || len(store.queued) != 1 || count != calls {
			t.Fatalf("replayed: %+v %v", result, err)
		}
	}
	data[2].Value = []any{"Giulia Rossi", "19:00"}
	if _, err := act(); !errors.Is(err, ErrOutgoingMessageUsed) {
		t.Fatal("accepted replay with changed values")
	}
}
