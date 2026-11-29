package service

import (
	"context"
	"errors"
	"strings"
	"testing"
	"time"

	"github.com/carbogninalberto/assozeta/BE_GO/internal/celery"
	"github.com/carbogninalberto/assozeta/BE_GO/internal/domain"
	"github.com/carbogninalberto/assozeta/BE_GO/internal/dto"
	"github.com/carbogninalberto/assozeta/BE_GO/internal/refusal"
	"github.com/carbogninalberto/assozeta/BE_GO/internal/smtpsend"
)

// The text/plain multipart send_email builds; a subject Python raises on is
// ErrHeader, and raw environment bytes are decoded with surrogateescape and
// sent.
func TestCommunicationSendEmailRenderSubset(t *testing.T) {
	user, name := "mittente@example.test", "Associazione"
	row := domain.CommunicationConfigurationRecord{User: &user, SenderName: &name}
	s := NewCommunicationSendEmail(nil, nil, CommunicationSendEmailSettings{}, time.Now)
	s.boundary = func() string { return "===============0000000000000000001==" }
	message, err := s.render(row, dto.SendEmailInput{Subject: "Avviso", Message: "Ciao"}, []string{"socio@example.test"})
	want := "Content-Type: multipart/mixed; boundary=\"===============0000000000000000001==\"\nMIME-Version: 1.0\n" +
		"From: Associazione <mittente@example.test>\nTo: socio@example.test\nSubject: Avviso\n\n" +
		"--===============0000000000000000001==\nContent-Type: text/plain; charset=\"utf-8\"\nMIME-Version: 1.0\n" +
		"Content-Transfer-Encoding: base64\n\nQ2lhbw==\n\n--===============0000000000000000001==--\n"
	if err != nil || message != want {
		t.Fatalf("render = %q, %v", message, err)
	}
	for name, input := range map[string]struct {
		subject string
		to      []string
		want    error
	}{
		"subject line break":         {"Riga\nseconda", []string{"socio@example.test"}, smtpsend.ErrHeader},
		"subject continuation line":  {"Riga\n seconda", []string{"socio@example.test"}, nil},
		"subject lone surrogate":     {"Riga\xed\xa0\x80", []string{"socio@example.test"}, smtpsend.ErrRaises},
		"subject longer than a line": {strings.Repeat("Riga ", 300000), []string{"socio@example.test"}, nil},
		"quoted recipient":           {"Avviso", []string{`"a b"@example.test`}, nil},
		"ip literal":                 {"Avviso", []string{"socio@[127.0.0.1]"}, nil},
		"invalid text":               {"Avviso\xff", []string{"socio@example.test"}, nil},
	} {
		if _, err := s.render(row, dto.SendEmailInput{Subject: input.subject, Message: "Ciao"}, input.to); !errors.Is(err, input.want) {
			t.Errorf("%s: err = %v, want %v", name, err, input.want)
		}
	}
}

type sendEmailTestSMTP struct{}

func (sendEmailTestSMTP) Verify(context.Context, smtpsend.Server) error { return nil }

func (sendEmailTestSMTP) Send(context.Context, smtpsend.Server, string, []string, string) error {
	return nil
}

// A render that reports an application-state error is the 500 page, never a
// handoff: it is returned as it is, not joined with a not-ported sentinel.
func TestCommunicationSendEmailKeepsAppStateRenderError(t *testing.T) {
	host, user, password := "smtp.example.test", "mittente@example.test", "segreta"
	port := int64(587)
	row := domain.CommunicationConfigurationRecord{Host: &host, Port: &port, User: &user, Password: &password, DailyLimit: 10}
	s := NewCommunicationSendEmail(nil, nil, CommunicationSendEmailSettings{}, time.Now)
	s.smtp = sendEmailTestSMTP{}
	s.renderedMessage = func(domain.CommunicationConfigurationRecord, dto.SendEmailInput, []string) (string, error) {
		return "", refusal.AppState("send email test: unexpected application state")
	}
	_, err := s.sendEmail(context.Background(), row, dto.SendEmailInput{Subject: "Avviso", Message: "Ciao"},
		[]string{"socio@example.test"}, false, domain.LoginAuditContext{})
	if !errors.Is(err, refusal.ErrAppState) {
		t.Fatalf("err = %v, want an application-state error", err)
	}
	if errors.Is(err, refusal.ErrNotPorted) {
		t.Fatalf("err = %v, want no match for %v", err, refusal.ErrNotPorted)
	}
}

// A render that fails any other way is Django's own exception: the 500 page,
// returned as a plain error, with no handoff sentinel.
func TestCommunicationSendEmailPlainRenderError(t *testing.T) {
	host, user, pw := "smtp.example.test", "mittente@example.test", "pw"
	port := int64(587)
	row := domain.CommunicationConfigurationRecord{Host: &host, Port: &port, User: &user, Password: &pw, DailyLimit: 10}
	s := NewCommunicationSendEmail(nil, nil, CommunicationSendEmailSettings{}, time.Now)
	s.smtp = sendEmailTestSMTP{}
	failure := errors.New("render failed")
	s.renderedMessage = func(domain.CommunicationConfigurationRecord, dto.SendEmailInput, []string) (string, error) {
		return "", failure
	}
	_, err := s.sendEmail(context.Background(), row, dto.SendEmailInput{Subject: "Avviso", Message: "Ciao"},
		[]string{"socio@example.test"}, false, domain.LoginAuditContext{})
	if !errors.Is(err, failure) {
		t.Fatalf("err = %v, want the render error", err)
	}
	for _, sentinel := range []error{refusal.ErrNotPorted, refusal.ErrAppState, domain.ErrSendEmailServerError} {
		if errors.Is(err, sentinel) {
			t.Fatalf("err = %v, want no match for %v", err, sentinel)
		}
	}
}

// sendEmailTestTx is the store side of a send: one association with the
// given configuration; writes are accepted and dropped.
type sendEmailTestTx struct {
	domain.CommunicationSendEmailTransaction
	row domain.CommunicationConfigurationRecord
}

func (tx sendEmailTestTx) Association(context.Context, string, bool) (string, error) {
	return *tx.row.AssociationID, nil
}

func (sendEmailTestTx) InsertMessage(context.Context, domain.SendEmailMessage, time.Time, domain.LoginAuditContext) error {
	return nil
}

func (sendEmailTestTx) InsertMessageTransaction(context.Context, string, string, string, time.Time) error {
	return nil
}

func (tx sendEmailTestTx) FirstConfiguration(context.Context, string, bool) (domain.CommunicationConfigurationRecord, error) {
	return tx.row, nil
}

func (tx sendEmailTestTx) ConfigurationByID(context.Context, string) (domain.CommunicationConfigurationRecord, error) {
	return tx.row, nil
}

func (sendEmailTestTx) UpdateConfiguration(context.Context, domain.CommunicationConfigurationRecord) error {
	return nil
}

func (sendEmailTestTx) AppendConfigurationAudit(context.Context, domain.CommunicationConfigurationAudit) error {
	return nil
}

func (sendEmailTestTx) Denomination(context.Context, string) (*string, error) {
	name := "Associazione"
	return &name, nil
}

func (sendEmailTestTx) Commit() error   { return nil }
func (sendEmailTestTx) Rollback() error { return nil }

type sendEmailTestStore struct {
	row domain.CommunicationConfigurationRecord
}

func (s sendEmailTestStore) BeginCommunicationSendEmail(context.Context) (domain.CommunicationSendEmailTransaction, error) {
	return sendEmailTestTx{row: s.row}, nil
}

type sendEmailRecordingSMTP struct {
	envelope [][]string
	messages []string
}

func (*sendEmailRecordingSMTP) Verify(context.Context, smtpsend.Server) error { return nil }

func (r *sendEmailRecordingSMTP) Send(_ context.Context, _ smtpsend.Server, _ string, to []string, message string) error {
	r.envelope = append(r.envelope, append([]string(nil), to...))
	r.messages = append(r.messages, message)
	return nil
}

// sendEmailHeaders is the header block of a rendered message.
func sendEmailHeaders(message string) string {
	header, _, _ := strings.Cut(message, "\n\n")
	return header
}

// A group send never shows one recipient's address to another: over SMTP the
// recipients are only in the envelope, and the fallback queues one message
// per recipient. A single recipient still sees their own address in To.
func TestCommunicationSendEmailHidesOtherRecipients(t *testing.T) {
	association := "a1000000-0000-4000-8000-000000000001"
	host, user, password := "smtp.example.test", "mittente@example.test", "segreta"
	port := int64(587)
	configured := domain.CommunicationConfigurationRecord{ID: "c1", AssociationID: &association, Host: &host, Port: &port, User: &user,
		Password: &password, DailyLimit: 10}
	unconfigured := domain.CommunicationConfigurationRecord{ID: "c1", AssociationID: &association, DailyLimit: 10}
	owner := &domain.Account{ID: "u1", Email: "owner@example.test", Role: domain.RoleAssociation}
	identity := domain.ResolvedIdentity{Actor: owner, Effective: owner, ScopeUser: owner}
	recipients := []string{"uno@example.test", "due@example.test", "tre@example.test"}
	body := func(email string) domain.RequestObject {
		return domain.RequestObject{{Name: "email", Value: email}, {Name: "subject", Value: "Avviso"}, {Name: "message", Value: "Ciao"}}
	}
	group := body(strings.Join(recipients, ","))

	smtp := &sendEmailRecordingSMTP{}
	s := NewCommunicationSendEmail(sendEmailTestStore{row: configured}, &celery.Recorder{}, CommunicationSendEmailSettings{}, time.Now)
	s.smtp = smtp
	if result, err := s.Send(context.Background(), identity, group, false, domain.LoginAuditContext{}); err != nil || !result.Result {
		t.Fatalf("smtp group send = %+v, %v", result, err)
	}
	if len(smtp.messages) != 1 || strings.Join(smtp.envelope[0], ",") != strings.Join(recipients, ",") {
		t.Fatalf("smtp envelope = %v, want one message to %v", smtp.envelope, recipients)
	}
	headers := sendEmailHeaders(smtp.messages[0])
	if !strings.Contains(headers, "\nTo: undisclosed-recipients:;\n") {
		t.Errorf("smtp headers = %q, want an undisclosed-recipients To", headers)
	}
	for _, recipient := range recipients {
		if strings.Contains(headers, recipient) {
			t.Errorf("smtp headers expose %s: %q", recipient, headers)
		}
	}

	smtp = &sendEmailRecordingSMTP{}
	s.smtp = smtp
	if _, err := s.Send(context.Background(), identity, body(recipients[0]), false, domain.LoginAuditContext{}); err != nil {
		t.Fatalf("smtp single send: %v", err)
	}
	if headers := sendEmailHeaders(smtp.messages[0]); !strings.Contains(headers, "\nTo: "+recipients[0]+"\n") {
		t.Errorf("single recipient headers = %q, want To: %s", headers, recipients[0])
	}

	recorder := &celery.Recorder{}
	s = NewCommunicationSendEmail(sendEmailTestStore{row: unconfigured}, recorder, CommunicationSendEmailSettings{}, time.Now)
	if result, err := s.Send(context.Background(), identity, group, false, domain.LoginAuditContext{}); err != nil || !result.Result {
		t.Fatalf("fallback group send = %+v, %v", result, err)
	}
	if len(recorder.Tasks) != len(recipients) {
		t.Fatalf("fallback published %d tasks, want one per recipient", len(recorder.Tasks))
	}
	for i, task := range recorder.Tasks {
		var list any
		for _, kwarg := range task.Kwargs {
			if kwarg.Key == "recipient_list" {
				list = kwarg.Value
			}
		}
		if got, ok := list.([]any); !ok || len(got) != 1 || got[0] != recipients[i] {
			t.Errorf("fallback task %d recipient_list = %v, want [%s]", i, list, recipients[i])
		}
	}
}
