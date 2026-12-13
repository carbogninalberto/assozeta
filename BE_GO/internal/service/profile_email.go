package service

import (
	"context"
	"crypto/hmac"
	"crypto/rand"
	"crypto/sha256"
	"encoding/hex"
	"errors"
	"fmt"
	"math/big"
	"regexp"
	"strings"
	"time"
	"unicode/utf8"

	"github.com/carbogninalberto/assozeta/BE_GO/internal/domain"
	"github.com/carbogninalberto/assozeta/BE_GO/internal/smtpsend"
	passwordcrypto "github.com/carbogninalberto/assozeta/BE_GO/pkg/crypto"
	"github.com/google/uuid"
)

type AccountMailer interface {
	SendAccountMail(ctx context.Context, recipient, subject, body string) error
}

// SendAccountMail delivers security messages synchronously through the current
// system SMTP transport so a delivery error can be surfaced to the user.
func (s *InstanceOutbound) SendAccountMail(ctx context.Context, recipient, subject, body string) error {
	ctx, cancel := context.WithTimeout(ctx, probeDeadline)
	defer cancel()
	row, err := s.admin.row(ctx)
	if err != nil {
		return err
	}
	plan, err := s.emailProbePlan(row, big.NewInt(row.EmailRevision))
	if err != nil {
		return err
	}
	if plan.answer != nil {
		return errors.New("system email unavailable")
	}
	from, err := smtpsend.FormatAddr(plan.sender, plan.from)
	if err != nil {
		return err
	}
	now := s.now()
	message, err := smtpsend.RenderDjangoText(smtpsend.DjangoText{
		Subject: subject, Body: body, SenderName: plan.sender, FromEmail: plan.from, To: recipient,
		Date: now, MessageID: smtpsend.MessageID(now, s.localName()),
	})
	if err != nil {
		return err
	}
	backend, err := smtpsend.OpenBackend(ctx, plan.server)
	if err != nil {
		return err
	}
	defer backend.Close()
	return backend.SendDjangoTestMail(from, recipient, message)
}

type ProfileEmail struct {
	store  domain.ProfileEmailStore
	hashes ProfilePasswordHasher
	mailer AccountMailer
	secret string
	now    func() time.Time
}

func NewProfileEmail(store domain.ProfileEmailStore, hashes ProfilePasswordHasher, mailer AccountMailer, secret string, now func() time.Time) *ProfileEmail {
	return &ProfileEmail{store, hashes, mailer, secret, now}
}

const (
	emailExpired   = "Codice scaduto o non più valido. Richiedi un nuovo codice."
	emailConflict  = "Non puoi usare questo indirizzo. Scegline un altro."
	emailMailError = "Invio del codice non riuscito. Controlla la configurazione email o riprova più tardi."
	emailDenied    = "Accedi con il tuo account per modificare l’email."
)

// Shared with BE/application/views/profile_email.py.
var profileAddress = regexp.MustCompile("^[a-z0-9!#$%&'*+/=?^_`{|}~-]+(?:\\.[a-z0-9!#$%&'*+/=?^_`{|}~-]+)*@" +
	"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\\.)+[a-z](?:[a-z0-9-]{0,61}[a-z0-9])?$")
var profileCode = regexp.MustCompile("^[0-9]{8}$")

func (s *ProfileEmail) digest(row *domain.ProfileEmailState, code string) string {
	flag, secret := "0", ""
	if row.TwoFA {
		flag = "1"
	}
	if row.TwoFASecret != nil {
		secret = *row.TwoFASecret
	}
	value := strings.Join([]string{"profile-email:v1", row.ID, row.Email, row.PendingEmail, row.Password, flag, secret, code}, "\x00")
	mac := hmac.New(sha256.New, []byte(s.secret))
	mac.Write([]byte(value))
	return hex.EncodeToString(mac.Sum(nil))
}

func profileEmailActor(identity domain.ResolvedIdentity) bool {
	return identity.Actor != nil && identity.Effective != nil && identity.Actor.ID == identity.Effective.ID &&
		!identity.Impersonating && identity.ImpersonationAssociationID == "" && identity.Actor.Active && !identity.Actor.Deleted
}

func profileEmailStatus(row *domain.ProfileEmailState, now time.Time) map[string]any {
	result := map[string]any{"email": row.Email, "two_fa": row.TwoFA,
		"has_password":  row.Password != "" && !strings.HasPrefix(row.Password, "!"),
		"pending_email": "", "expires_at": nil, "can_resend_at": nil, "expired": false}
	if row.ExpiresAt != nil {
		if row.ExpiresAt.After(now) {
			result["pending_email"] = row.PendingEmail
			result["expires_at"] = row.ExpiresAt.Unix()
		} else {
			result["expired"] = true
		}
	}
	if row.LastSentAt != nil {
		result["can_resend_at"] = row.LastSentAt.Add(time.Minute + time.Second - time.Nanosecond).Unix()
	}
	return result
}

func (s *ProfileEmail) Status(ctx context.Context, identity domain.ResolvedIdentity) (OAuthAnswer, error) {
	if !profileEmailActor(identity) {
		return OAuthAnswer{}, denial(emailDenied)
	}
	row, err := s.store.ReadProfileEmail(ctx, identity.Actor.ID)
	if err != nil {
		return OAuthAnswer{}, err
	}
	return OAuthAnswer{200, profileEmailStatus(row, s.now())}, nil
}

func emailInput(body any) map[string]string {
	object, ok := body.(domain.RequestObject)
	if !ok {
		return nil
	}
	params := make(map[string]string)
	for _, field := range object {
		value, ok := field.Value.(string)
		if !ok {
			return nil
		}
		params[field.Name] = value
	}
	allowed := map[string]map[string]bool{
		"request": {"action": true, "email": true, "current_password": true, "otp": true},
		"resend":  {"action": true, "current_password": true, "otp": true},
		"confirm": {"action": true, "code": true},
		"cancel":  {"action": true},
	}[params["action"]]
	if allowed == nil {
		return nil
	}
	for key := range params {
		if !allowed[key] {
			return nil
		}
	}
	return params
}

func clearEmailCode(row *domain.ProfileEmailState) {
	row.PendingEmail, row.Digest, row.ExpiresAt, row.Attempts = "", "", nil, 0
}

func (s *ProfileEmail) Submit(ctx context.Context, identity domain.ResolvedIdentity, body any, audit domain.LoginAuditContext) (OAuthAnswer, error) {
	if !profileEmailActor(identity) {
		return OAuthAnswer{}, denial(emailDenied)
	}
	params := emailInput(body)
	if params == nil {
		return OAuthAnswer{400, map[string]string{"detail": "Richiesta non valida."}}, nil
	}
	var row *domain.ProfileEmailState
	var prev, code, detail string
	status := 200
	err := s.store.UpdateProfileEmail(ctx, identity.Actor.ID, audit, s.now(), func(state *domain.ProfileEmailState, available domain.EmailAvailable) error {
		row, prev = state, state.Email
		var err error
		switch params["action"] {
		case "cancel":
			clearEmailCode(row)
		case "confirm":
			status, detail, err = s.confirm(row, params["code"], available)
		default:
			status, detail, code, err = s.issue(ctx, row, params, available)
		}
		// Failed checks still commit their rate limits and attempt counts.
		return err
	})
	if err != nil {
		return OAuthAnswer{}, err
	}
	if code != "" {
		err = s.mailer.SendAccountMail(ctx, row.PendingEmail, "Conferma il nuovo indirizzo email",
			"Il codice per cambiare la tua email è "+code+". Scade tra 15 minuti. Se non hai richiesto la modifica, ignora questo messaggio.")
		if err != nil {
			clean, cancel := context.WithTimeout(context.WithoutCancel(ctx), 5*time.Second)
			defer cancel()
			// Serialize cleanup with confirmations, resends and invalid-code
			// attempts. A failed delivery cannot cancel a newer request.
			err = s.store.UpdateProfileEmail(clean, row.ID, audit, s.now(), func(state *domain.ProfileEmailState, _ domain.EmailAvailable) error {
				if row.Digest == state.Digest {
					clearEmailCode(state)
				}
				return nil
			})
			if err != nil {
				return OAuthAnswer{}, err
			}
			clearEmailCode(row)
			status, detail = 503, emailMailError
		}
	}
	result := profileEmailStatus(row, s.now())
	if params["action"] == "confirm" && status == 200 {
		notify, cancel := context.WithTimeout(context.WithoutCancel(ctx), probeDeadline)
		defer cancel()
		result["notice_sent"] = prev != "" && s.mailer.SendAccountMail(notify, prev, "Indirizzo email modificato",
			"La tua email di accesso è stata modificata. Se non hai richiesto la modifica, contatta subito l’assistenza.") == nil
	}
	if detail != "" {
		result["detail"] = detail
	}
	return OAuthAnswer{status, result}, nil
}

func (s *ProfileEmail) issue(ctx context.Context, row *domain.ProfileEmailState, params map[string]string, available domain.EmailAvailable) (int, string, string, error) {
	now := s.now()
	address := row.PendingEmail
	if params["action"] == "resend" {
		if row.ExpiresAt == nil || !row.ExpiresAt.After(now) {
			return 400, emailExpired, "", nil
		}
	} else {
		raw := strings.TrimSpace(params["email"])
		address = strings.ToLower(raw)
		if len(raw) != utf8.RuneCountInString(raw) || len(raw) > 254 || strings.IndexByte(raw, '@') > 64 || !profileAddress.MatchString(address) {
			return 400, "Inserisci un indirizzo email valido.", "", nil
		}
		if strings.EqualFold(address, strings.TrimSpace(row.Email)) {
			return 400, "Inserisci un indirizzo diverso da quello attuale.", "", nil
		}
	}
	if row.LastSentAt != nil && now.Before(row.LastSentAt.Add(time.Minute)) {
		return 429, "Attendi un minuto prima di richiedere un altro codice.", "", nil
	}
	if row.WindowStartedAt == nil || !now.Before(row.WindowStartedAt.Add(15*time.Minute)) {
		row.WindowStartedAt, row.RequestCount = &now, 0
	}
	if row.RequestCount >= 5 {
		return 429, "Troppi tentativi. Riprova tra 15 minuti.", "", nil
	}
	row.RequestCount++
	password := params["current_password"]
	match := false
	if password != "" && utf8.RuneCountInString(password) <= 1024 {
		decision, err := s.hashes.CheckDjangoPassword(ctx, passwordcrypto.LoginPasswordValue{Text: password, String: true}, row.Password)
		if err != nil {
			return 0, "", "", err
		}
		match = decision.Match
	}
	if !match {
		return 400, "Password attuale non corretta.", "", nil
	}
	if err := NewSecondFactor(s.now).Check(ctx, row.TwoFA, row.TwoFASecret, params["otp"], true); err != nil {
		return 400, "Codice di autenticazione non valido.", "", nil
	}
	ok, err := available(address, false)
	if err != nil {
		return 0, "", "", err
	}
	if !ok {
		return 409, emailConflict, "", nil
	}
	random, err := rand.Int(rand.Reader, big.NewInt(100000000))
	if err != nil {
		return 0, "", "", err
	}
	code := fmt.Sprintf("%08d", random)
	expires := now.Add(15 * time.Minute)
	row.PendingEmail, row.ExpiresAt, row.LastSentAt, row.Attempts = address, &expires, &now, 0
	row.Digest = s.digest(row, code)
	return 200, "", code, nil
}

func (s *ProfileEmail) confirm(row *domain.ProfileEmailState, code string, available domain.EmailAvailable) (int, string, error) {
	if row.ExpiresAt == nil || !row.ExpiresAt.After(s.now()) || row.Digest == "" {
		return 400, emailExpired, nil
	}
	if !profileCode.MatchString(code) || !hmac.Equal([]byte(row.Digest), []byte(s.digest(row, code))) {
		row.Attempts++
		if row.Attempts >= 5 {
			clearEmailCode(row)
			return 400, emailExpired, nil
		}
		return 400, "Codice di verifica non valido.", nil
	}
	ok, err := available(row.PendingEmail, true)
	if err != nil {
		return 0, "", err
	}
	if !ok {
		clearEmailCode(row)
		return 409, emailConflict, nil
	}
	row.Email = row.PendingEmail
	generation := uuid.NewString()
	row.RecoveryGeneration = &generation
	clearEmailCode(row)
	return 200, "", nil
}
