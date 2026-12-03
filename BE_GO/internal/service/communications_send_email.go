package service

import (
	"context"
	"errors"
	"strings"
	"time"

	"github.com/carbogninalberto/assozeta/BE_GO/internal/celery"
	"github.com/carbogninalberto/assozeta/BE_GO/internal/domain"
	"github.com/carbogninalberto/assozeta/BE_GO/internal/dto"
	"github.com/carbogninalberto/assozeta/BE_GO/internal/refusal"
	"github.com/carbogninalberto/assozeta/BE_GO/internal/smtpsend"
	"github.com/google/uuid"
)

// CommunicationSendEmailSettings are core.settings' DEFAULT_FROM_EMAIL and WHITELABEL_NAME.
type CommunicationSendEmailSettings struct{ DefaultFromEmail, WhitelabelName string }

// CommunicationSendEmailSMTP is the smtplib side of send_email: verify_smtp
// (connect, STARTTLS, login; closed without QUIT) and the delivery connection.
type CommunicationSendEmailSMTP interface {
	Verify(context.Context, smtpsend.Server) error
	Send(ctx context.Context, server smtpsend.Server, from string, to []string, message string) error
}

type communicationSendEmailSMTP struct{}

func (communicationSendEmailSMTP) Verify(ctx context.Context, server smtpsend.Server) error {
	return smtpsend.Verify(ctx, server)
}

func (communicationSendEmailSMTP) Send(ctx context.Context, server smtpsend.Server, from string, to []string, message string) error {
	return smtpsend.Deliver(ctx, server, from, to, message)
}

// CommunicationSendEmail ports configuration_send_email.
type CommunicationSendEmail struct {
	store     domain.CommunicationSendEmailStore
	publisher celery.Publisher
	smtp      CommunicationSendEmailSMTP
	settings  CommunicationSendEmailSettings
	now       func() time.Time
	boundary  func() string
	// renderedMessage replaces smtpsend's render when a test sets it, like
	// boundary replaces the random one.
	renderedMessage func(domain.CommunicationConfigurationRecord, dto.SendEmailInput, []string) (string, error)
}

func NewCommunicationSendEmail(store domain.CommunicationSendEmailStore, publisher celery.Publisher, settings CommunicationSendEmailSettings,
	now func() time.Time) *CommunicationSendEmail {
	return &CommunicationSendEmail{store: store, publisher: publisher, smtp: communicationSendEmailSMTP{}, settings: settings, now: now,
		boundary: smtpsend.NewBoundary}
}

// SendEmailResult is the view's {'msg': msg, 'result': result}.
type SendEmailResult struct {
	Msg    string `json:"msg"`
	Result bool   `json:"result"`
}

// step runs fn in its own transaction (each Django create and save autocommits).
func (s *CommunicationSendEmail) step(ctx context.Context, fn func(domain.CommunicationSendEmailTransaction) error) error {
	tx, err := s.store.BeginCommunicationSendEmail(ctx)
	if err != nil {
		return err
	}
	defer tx.Rollback()
	if err = fn(tx); err != nil {
		return err
	}
	return tx.Commit()
}

func (s *CommunicationSendEmail) stamp() time.Time { return s.now().UTC().Truncate(time.Microsecond) }

// Send follows the view: request.user.sport_association, the optional stored
// message, EmailSerializer, the Message and its MessageTransactions, then
// CommunicationConfiguration.send_email(subject, body, recipient_list).
func (s *CommunicationSendEmail) Send(ctx context.Context, identity domain.ResolvedIdentity, body any, form bool,
	audit domain.LoginAuditContext) (SendEmailResult, error) {
	owner, err := emailLogsOwner(identity)
	if err != nil {
		return SendEmailResult{}, err
	}
	var association string
	var stored *domain.SendEmailMessage
	var data domain.RequestObject
	switch typed := body.(type) {
	case nil:
		data = domain.RequestObject{}
	case domain.RequestObject:
		data = typed
	}
	err = s.step(ctx, func(tx domain.CommunicationSendEmailTransaction) error {
		var err error
		if association, err = tx.Association(ctx, owner, false); err != nil {
			return err
		}
		if body != nil && data == nil {
			return domain.ErrSendEmailServerError // `'message_id' in data` / data['message_id'] on a non-dict
		}
		id, present := data.Lookup("message_id")
		if !present || !dto.PythonTruthy(id) {
			return nil
		}
		key, ok := dto.PersonaUUIDValue(id)
		if !ok {
			return domain.ErrSendEmailServerError
		}
		if stored, err = tx.StoredMessage(ctx, key, association); err != nil {
			return err
		}
		if stored == nil {
			return domain.ErrSendEmailMessageNotFound
		}
		if form {
			return domain.ErrSendEmailServerError // the QueryDict is immutable
		}
		return nil
	})
	if err != nil {
		return SendEmailResult{}, err
	}
	if stored != nil {
		// data['message'] = message.message; data['subject'] = message.subject
		replaced := domain.RequestObject{}
		for _, field := range data {
			if field.Name != "message" && field.Name != "subject" {
				replaced = append(replaced, field)
			}
		}
		var subject any
		if stored.Subject != nil {
			subject = *stored.Subject
		}
		data = append(replaced, domain.RequestField{Name: "message", Value: stored.Message}, domain.RequestField{Name: "subject", Value: subject})
	}
	input, err := dto.ValidateSendEmail(data)
	if err != nil {
		return SendEmailResult{}, err
	}
	recipients := strings.Split(input.Email, ",")
	if err = s.refuseUnsupported(ctx, association, input, recipients); err != nil {
		return SendEmailResult{}, err
	}
	auditContext := paymentCategoryAuditContext(identity, audit)
	messageID := ""
	if stored != nil {
		messageID = stored.ID
	} else {
		messageID = uuid.NewString()
		subject := input.Subject
		if err = s.step(ctx, func(tx domain.CommunicationSendEmailTransaction) error {
			return tx.InsertMessage(ctx, domain.SendEmailMessage{ID: messageID, AssociationID: association, Message: input.Message,
				Subject: &subject}, s.stamp(), auditContext)
		}); err != nil {
			return SendEmailResult{}, err
		}
	}
	for _, recipient := range recipients {
		if err = s.step(ctx, func(tx domain.CommunicationSendEmailTransaction) error {
			return tx.InsertMessageTransaction(ctx, uuid.NewString(), messageID, recipient, s.stamp())
		}); err != nil {
			return SendEmailResult{}, err
		}
	}
	var configuration domain.CommunicationConfigurationRecord
	if err = s.step(ctx, func(tx domain.CommunicationSendEmailTransaction) error {
		var err error
		configuration, err = tx.FirstConfiguration(ctx, association, false)
		return err
	}); err != nil {
		if errors.Is(err, domain.ErrCommunicationConfigurationNotFound) {
			return SendEmailResult{}, domain.ErrSendEmailServerError // None.send_email
		}
		return SendEmailResult{}, err
	}
	return s.sendEmail(ctx, configuration, input, recipients, true, auditContext)
}

func sendEmailConfigured(row domain.CommunicationConfigurationRecord) bool {
	return row.Host != nil && *row.Host != "" && row.Port != nil && *row.Port != 0 && row.User != nil && *row.User != "" &&
		row.Password != nil && *row.Password != ""
}

func sendEmailServer(row domain.CommunicationConfigurationRecord) smtpsend.Server {
	return smtpsend.Server{Host: *row.Host, Port: int(*row.Port), User: *row.User, Password: *row.Password, Encryption: row.Encryption,
		Timeout: 10 * time.Second}
}

// DeliverTemplate submits the approved text without passing it through the
// legacy form serializer. The caller owns the durable attempt and its status.
func (s *CommunicationSendEmail) DeliverTemplate(ctx context.Context, association string, row domain.OutgoingMessage,
	audit domain.LoginAuditContext) (bool, error) {
	var configuration domain.CommunicationConfigurationRecord
	if err := s.step(ctx, func(tx domain.CommunicationSendEmailTransaction) error {
		var err error
		configuration, err = tx.FirstConfiguration(ctx, association, false)
		if errors.Is(err, domain.ErrCommunicationConfigurationNotFound) {
			configuration = domain.CommunicationConfigurationRecord{AssociationID: &association, DailyLimit: 1000}
			return nil
		}
		return err
	}); err != nil {
		return false, err
	}
	result, err := s.sendEmail(ctx, configuration, dto.SendEmailInput{Email: row.Recipient, Subject: row.Subject, Message: row.Body},
		[]string{row.Recipient}, false, audit)
	return result.Result, err
}

func (s *CommunicationSendEmail) render(row domain.CommunicationConfigurationRecord, input dto.SendEmailInput, recipients []string) (string, error) {
	if s.renderedMessage != nil {
		return s.renderedMessage(row, input, recipients)
	}
	sender := ""
	if row.SenderName != nil {
		sender = *row.SenderName
	}
	return smtpsend.RenderAny(smtpsend.Message{SenderName: sender, SenderUser: *row.User, To: recipients, Subject: input.Subject,
		Text: input.Message}, s.boundary())
}

// refuseUnsupported reads the configuration before any write. smtpsend renders
// every value a Python str can hold and answers Python's own exceptions with
// ErrRaises (send_email's (False, e) answer), so no SMTP message is refused
// any more; only a failing configuration read stops the request here.
func (s *CommunicationSendEmail) refuseUnsupported(ctx context.Context, association string, input dto.SendEmailInput, recipients []string) error {
	return s.step(ctx, func(tx domain.CommunicationSendEmailTransaction) error {
		row, err := tx.FirstConfiguration(ctx, association, false)
		if errors.Is(err, domain.ErrCommunicationConfigurationNotFound) {
			return nil
		}
		if err != nil || row.DailyBalance >= row.DailyLimit || !sendEmailConfigured(row) {
			return err
		}
		return nil
	})
}

// undisclosedRecipients is the To header of a group send: the recipients stay
// in the SMTP envelope only.
const undisclosedRecipients = "undisclosed-recipients:;"

// sendEmail is CommunicationConfiguration.send_email(subject, body,
// recipient_list, hide_recipients=hide). A hidden group send never puts one
// recipient's address in a message another recipient receives: the SMTP
// delivery carries undisclosedRecipients as To, and the fallback queues one
// send_mail_async per recipient.
func (s *CommunicationSendEmail) sendEmail(ctx context.Context, row domain.CommunicationConfigurationRecord, input dto.SendEmailInput,
	recipients []string, hide bool, audit domain.LoginAuditContext) (SendEmailResult, error) {
	hidden := hide && len(recipients) > 1
	if row.DailyBalance >= row.DailyLimit {
		return SendEmailResult{Msg: "Daily email limit reached", Result: false}, nil
	}
	// The SMTP conversation is not interrupted when the client goes away.
	work := context.WithoutCancel(ctx)
	if sendEmailConfigured(row) {
		server := sendEmailServer(row)
		if err := s.smtp.Verify(work, server); err == nil {
			headerTo := recipients
			if hidden {
				headerTo = []string{undisclosedRecipients}
			}
			message, err := s.render(row, input, headerTo)
			if errors.Is(err, smtpsend.ErrRaises) {
				// as_string() raises inside send_email's try: (False, exception).
				return SendEmailResult{}, errors.Join(domain.ErrSendEmailServerError, err)
			}
			if errors.Is(err, refusal.ErrAppState) {
				// An application-state error is Django's 500 page, not a handoff.
				return SendEmailResult{}, err
			}
			if err != nil {
				// Any other render error is Django's own exception: the 500 page.
				return SendEmailResult{}, err
			}
			if err = s.smtp.Send(work, server, *row.User, recipients, message); err != nil {
				// send_email returns (False, exception); DRF cannot render it.
				return SendEmailResult{}, errors.Join(domain.ErrSendEmailServerError, err)
			}
			return SendEmailResult{Msg: "Ok", Result: true}, s.saveBalance(work, row, audit)
		}
	}
	var denomination *string
	if err := s.step(work, func(tx domain.CommunicationSendEmailTransaction) error {
		var err error
		denomination, err = tx.Denomination(work, *row.AssociationID)
		return err
	}); err != nil {
		return SendEmailResult{}, err
	}
	if denomination == nil {
		return SendEmailResult{}, domain.ErrSendEmailServerError // str.replace(..., None)
	}
	batches := [][]any{make([]any, len(recipients))}
	for i, recipient := range recipients {
		batches[0][i] = recipient
	}
	if hidden {
		batches = make([][]any, len(recipients))
		for i, recipient := range recipients {
			batches[i] = []any{recipient}
		}
	}
	publishCtx, cancel := context.WithTimeout(work, 30*time.Second)
	defer cancel()
	for _, list := range batches {
		if _, err := s.publisher.Publish(publishCtx, celery.Task{Name: "core.tasks.send_mail_async", Kwargs: celery.Dict{
			{Key: "subject", Value: input.Subject}, {Key: "message", Value: input.Message},
			{Key: "from_email", Value: strings.ReplaceAll(s.settings.DefaultFromEmail, s.settings.WhitelabelName, *denomination)},
			{Key: "recipient_list", Value: list}, {Key: "fail_silently", Value: false},
			{Key: "sport_association_id", Value: uuid.MustParse(*row.AssociationID)}, {Key: "reply_to", Value: nil},
			{Key: "skip_association_check", Value: true},
		}}); err != nil {
			return SendEmailResult{}, errors.Join(domain.ErrSendEmailServerError, err)
		}
	}
	return SendEmailResult{Msg: "Ok", Result: true}, nil
}

// saveBalance is daily_email_balance += 1 and save() of the loaded instance:
// every column written, auditlog diffing the stored row (password excluded).
func (s *CommunicationSendEmail) saveBalance(ctx context.Context, loaded domain.CommunicationConfigurationRecord, audit domain.LoginAuditContext) error {
	return s.step(ctx, func(tx domain.CommunicationSendEmailTransaction) error {
		old, err := tx.ConfigurationByID(ctx, loaded.ID)
		if err != nil {
			return err
		}
		row := loaded
		row.DailyBalance++
		if err = tx.UpdateConfiguration(ctx, row); err != nil {
			return err
		}
		changes := map[string][2]string{}
		previous := smtpAuditFields(old)
		for index, field := range smtpAuditFields(row) {
			if before, after := smtpAuditText(previous[index][1]), smtpAuditText(field[1]); before != after {
				changes[field[0].(string)] = [2]string{before, after}
			}
		}
		if row.AssociationID != nil && !(old.AssociationID != nil && *old.AssociationID == *row.AssociationID) {
			changes["sport_association"] = [2]string{smtpAuditText(old.AssociationID), smtpAuditText(row.AssociationID)}
		}
		if len(changes) == 0 {
			return nil
		}
		return tx.AppendConfigurationAudit(ctx, domain.CommunicationConfigurationAudit{ID: row.ID, AssociationID: *row.AssociationID,
			Action: 1, Changes: changes, Context: audit, At: s.stamp()})
	})
}
