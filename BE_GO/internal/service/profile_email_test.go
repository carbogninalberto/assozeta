package service

import (
	"context"
	"encoding/json"
	"errors"
	"regexp"
	"strings"
	"testing"
	"time"

	"github.com/carbogninalberto/assozeta/BE_GO/internal/domain"
	passwordcrypto "github.com/carbogninalberto/assozeta/BE_GO/pkg/crypto"
)

type testEmailStore struct {
	row              domain.ProfileEmailState
	taken            bool
	checkedUnderLock bool
}

func (s *testEmailStore) ReadProfileEmail(context.Context, string) (*domain.ProfileEmailState, error) {
	return &s.row, nil
}
func (s *testEmailStore) UpdateProfileEmail(_ context.Context, id string, _ domain.LoginAuditContext, _ time.Time, mutate domain.ProfileEmailMutation) error {
	if id != s.row.ID {
		return errors.New("wrong actor")
	}
	return mutate(&s.row, func(_ string, lock bool) (bool, error) { s.checkedUnderLock = lock; return !s.taken, nil })
}

type testEmailTransport struct {
	unavailable bool
	targets     []string
	code        string
}

type emailResetFixture struct {
	domain.OAuthAccountsStore
	domain.OAuthResetTokens
	account domain.OAuthResetUser
	stored  string
}

func (s *emailResetFixture) Get(context.Context, string) (*string, error) {
	return &s.stored, nil
}

func (s *emailResetFixture) ResetUser(context.Context, string) (*domain.OAuthResetUser, error) {
	return &s.account, nil
}

func (s *emailResetFixture) SetPassword(_ context.Context, id, hash, generation string) error {
	if id != s.account.ID || generation != s.account.RecoveryGeneration || hash == "" {
		return errors.New("generation was not passed to the locked check")
	}
	// Simulate an email change between the first read and the locked write.
	return domain.ErrCredentialConflict
}

func TestEmailChangeRejectsStaleRecoveryLinks(t *testing.T) {
	account := domain.OAuthResetUser{ID: "00000000-0000-4000-8000-000000000001", RecoveryGeneration: "current"}
	store := &emailResetFixture{account: account}
	hashes := &profilePasswordHashes{}
	service := OAuthAccounts{store: store, resetTokens: store, hashes: hashes}
	body := domain.RequestObject{{Name: "token", Value: "test"}, {Name: "password", Value: "New_password123!"}}
	for _, suffix := range []string{"", "|previous", "|current"} {
		store.stored = account.ID + suffix
		result, err := service.Reset(context.Background(), body, "it")
		if err != nil || result.Status != 400 {
			t.Fatalf("stale recovery link: status=%d err=%v", result.Status, err)
		}
	}
	if len(hashes.encoded) != 1 {
		t.Fatal("only a current generation should reach the locked update")
	}
}

func (s *testEmailTransport) SendAccountMail(_ context.Context, to, _, body string) error {
	if s.unavailable {
		return errors.New("private credentials")
	}
	s.targets = append(s.targets, to)
	s.code = regexp.MustCompile("[0-9]{8}").FindString(body)
	return nil
}

func TestEmailChangeSharedDigest(t *testing.T) {
	secret := "secret"
	state := domain.ProfileEmailState{ID: "00000000-0000-4000-8000-000000000001", Email: "Old@example.test",
		PendingEmail: "new@example.test", Password: "testhash", TwoFA: true, TwoFASecret: &secret}
	service := ProfileEmail{secret: "test-key"}
	if service.digest(&state, "00000123") != "c873e3a536a9a0b37589ed35f1ca29c3c49918a21f39c5f676ce6290962feed5" {
		t.Fatal("Django and Go must accept each other's verification codes")
	}
}

func TestEmailChangeLifecycle(t *testing.T) {
	ctx := context.Background()
	now := time.Now()
	actor := &domain.Account{ID: "collaborator", Active: true}
	identity := domain.ResolvedIdentity{Actor: actor, Effective: actor, ScopeUser: &domain.Account{ID: "owner"}, Collaborator: true}
	store := &testEmailStore{row: domain.ProfileEmailState{ID: actor.ID, Email: "old@example.test", Password: "encoded"}}
	transport := &testEmailTransport{}
	hashes := &profilePasswordHashes{decision: passwordcrypto.LoginPasswordDecision{Match: true}}
	svc := NewProfileEmail(store, hashes, transport, "key", func() time.Time { return now })
	post := func(want int, fields ...string) map[string]any {
		t.Helper()
		var body domain.RequestObject
		for i := 0; i < len(fields); i += 2 {
			body = append(body, domain.RequestField{Name: fields[i], Value: fields[i+1]})
		}
		got, err := svc.Submit(ctx, identity, body, domain.LoginAuditContext{})
		if err != nil || got.Status != want {
			t.Fatalf("%v: status=%d err=%v", fields[1], got.Status, err)
		}
		encoded, _ := json.Marshal(got.Body)
		if strings.Contains(string(encoded), "digest") || strings.Contains(string(encoded), "private credentials") {
			t.Fatal("sensitive status")
		}
		data, _ := got.Body.(map[string]any)
		return data
	}
	request := func(status int) {
		t.Helper()
		post(status, "action", "request", "email", "New+account@Example.Test ", "current_password", "correct")
	}
	post(400, "action", "request", "email", "not valid")
	post(400, "action", "request", "email", "old@EXAMPLE.TEST")
	post(400, "action", "request", "email", "other@example.test", "user_id", "owner")
	identity.Impersonating = true
	if _, err := svc.Status(ctx, identity); err == nil {
		t.Fatal("impersonation accepted")
	}
	if _, err := svc.Submit(ctx, identity, nil, domain.LoginAuditContext{}); err == nil {
		t.Fatal("impersonation accepted")
	}
	identity.Impersonating = false
	request(200)
	if store.row.Email != "old@example.test" || store.row.PendingEmail != "new+account@example.test" || len(transport.code) != 8 {
		t.Fatal("unverified account changed or missing challenge")
	}
	first := transport.code
	post(429, "action", "resend", "current_password", "correct")
	now = now.Add(61 * time.Second)
	post(200, "action", "resend", "current_password", "correct")
	if first != transport.code {
		post(400, "action", "confirm", "code", first)
	}
	code := transport.code
	result := post(200, "action", "confirm", "code", code)
	if !store.checkedUnderLock || result["email"] != "new+account@example.test" || store.row.RecoveryGeneration == nil ||
		store.row.Digest != "" || transport.targets[2] != "old@example.test" || result["notice_sent"] != true {
		t.Fatal("address, notification, or reset invalidation missing")
	}
	post(400, "action", "confirm", "code", code)
	now = now.Add(16 * time.Minute)
	store.row.Email = "old@example.test"
	request(200)
	store.taken = true
	post(409, "action", "confirm", "code", transport.code)
	if store.row.Email != "old@example.test" || store.row.PendingEmail != "" {
		t.Fatal("conflict committed")
	}
	store.taken = false
	now = now.Add(16 * time.Minute)
	request(200)
	now = now.Add(16 * time.Minute)
	post(400, "action", "confirm", "code", transport.code)
	request(200)
	post(200, "action", "cancel")
	post(400, "action", "confirm", "code", transport.code)
	now = now.Add(16 * time.Minute)
	transport.unavailable = true
	request(503)
	if store.row.Digest != "" || store.row.PendingEmail != "" {
		t.Fatal("failed mail left a usable code")
	}
	transport.unavailable = false
	now = now.Add(16 * time.Minute)
	request(200)
	store.row.Password = "password-changed"
	for range 5 {
		post(400, "action", "confirm", "code", transport.code)
	}
	if store.row.Digest != "" {
		t.Fatal("attempt limit failed")
	}
	now = now.Add(16 * time.Minute)
	hashes.decision.Match = false
	for range 5 {
		request(400)
	}
	request(429)
	now = now.Add(16 * time.Minute)
	hashes.decision.Match = true
	store.row.TwoFA = true
	request(400)
}
