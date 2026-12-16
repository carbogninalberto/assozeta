package service

import (
	"context"
	"errors"
	"regexp"
	"slices"
	"strconv"
	"strings"
	"time"
	"unicode/utf8"

	"github.com/carbogninalberto/assozeta/BE_GO/internal/config"
	"github.com/carbogninalberto/assozeta/BE_GO/internal/domain"
	"github.com/carbogninalberto/assozeta/BE_GO/internal/dto"
	"github.com/carbogninalberto/assozeta/BE_GO/internal/whatsapp"
)

const (
	composerDisabled    = "WhatsApp Business non è attivo per questa associazione. Puoi usare WhatsApp manualmente."
	composerUnavailable = "Impossibile aggiornare i modelli Meta. Verifica la connessione e i permessi o usa WhatsApp manualmente."
	composerMissing     = "Traduzione non disponibile. Aggiorna i modelli Meta o scegli l’apertura manuale."
	composerMismatch    = "Il testo fisso deve coincidere con il modello approvato da Meta."
	composerParameters  = "Controlla i parametri. Usa testo su una riga, senza tabulazioni o più di quattro spazi consecutivi."
)

var (
	ErrWhatsAppPending = errors.New("Hai già inviato questo messaggio. Attendi la conferma di WhatsApp prima di ripetere l’invio.")
	ErrStalePreview    = errors.New("Il modello o il mittente è cambiato. Crea una nuova anteprima.")
	composerPosition   = regexp.MustCompile(`\{\{[1-9][0-9]?\}\}`)
	composerVariable   = regexp.MustCompile(`\{\{[ \t]*([a-z_]+)[ \t]*\}\}`)
)

type ComposerCatalog struct {
	Templates []domain.MessageTranslation `json:"templates"`
	Reason    string                      `json:"reason"`
	sender    string
}

func (s *MessageTemplates) SetWhatsApp(settings func(context.Context) (config.WhatsAppSettings, error)) {
	s.whatsAppSettings = settings
}

func composerInvalid(detail string) error {
	return dto.InvalidMessageTemplate("whatsapp_template", detail)
}

// Return only usable translations. The instance sender and credentials are
// private, and only the primary association can use the instance account.
func (s *MessageTemplates) WhatsAppCatalog(ctx context.Context, identity domain.ResolvedIdentity, recipientID, group string) (ComposerCatalog, error) {
	out := ComposerCatalog{Templates: []domain.MessageTranslation{}, Reason: composerDisabled}
	tx, association, _, err := s.begin(ctx, identity, false)
	if err != nil {
		return out, err
	}
	defer tx.Rollback()
	if recipientID != "" {
		if _, err = tx.Recipient(ctx, association, recipientID, supplierGroup(group)); err != nil {
			return out, err
		}
	}
	primary, err := tx.WhatsAppPrimary(ctx, association)
	if err != nil {
		return out, err
	}
	if err = tx.Commit(); err != nil {
		return out, err
	}
	if !primary || s.whatsAppSettings == nil {
		return out, nil
	}
	cfg, err := s.whatsAppSettings(ctx)
	if err != nil {
		out.Reason = composerUnavailable
		return out, nil
	}
	if !cfg.DeliveryEnabled() || cfg.PhoneID == "" || cfg.AccountID == "" || cfg.AccessToken == "" {
		return out, nil
	}
	check, cancel := context.WithTimeout(ctx, 12*time.Second)
	defer cancel()
	raw, err := whatsapp.NewCloudAPI(cfg).ListTemplates(check)
	if err != nil {
		out.Reason = composerUnavailable
		return out, nil
	}
	out.Reason = composerMissing
	out.sender = cfg.PhoneID + ":" + cfg.AccountID
	for _, item := range raw {
		info := whatsapp.TemplateInfo(item)
		if !info.Supported || info.Status != "APPROVED" {
			continue
		}
		if slices.ContainsFunc([]string{cfg.AccessToken, cfg.AppSecret, cfg.VerifyToken}, func(secret string) bool {
			return secret != "" && (strings.Contains(info.Name, secret) || strings.Contains(info.Language, secret) || strings.Contains(info.Body, secret))
		}) {
			continue
		}
		out.Reason = ""
		out.Templates = append(out.Templates, domain.MessageTranslation{Name: info.Name, Language: info.Language, Body: info.Body, ParameterCount: info.ParameterCount})
	}
	return out, nil
}

func (s *MessageTemplates) translation(ctx context.Context, identity domain.ResolvedIdentity, key string) (domain.MessageTranslation, string, error) {
	var zero domain.MessageTranslation
	if key == "" {
		return zero, "", nil
	}
	catalog, err := s.WhatsAppCatalog(ctx, identity, "", "")
	if err != nil {
		return zero, "", err
	}
	for _, row := range catalog.Templates {
		if row.Name+"/"+row.Language == key {
			return row, catalog.sender, nil
		}
	}
	if catalog.Reason != "" {
		return zero, "", composerInvalid(catalog.Reason)
	}
	return zero, "", composerInvalid(composerMissing)
}

func composeWhatsApp(info domain.MessageTranslation, parameters []string) (string, error) {
	if len(parameters) != info.ParameterCount {
		return "", composerInvalid(composerParameters)
	}
	for _, value := range parameters {
		if !whatsapp.ValidParameter(value) {
			return "", composerInvalid(composerParameters)
		}
	}
	n := 0
	body := composerPosition.ReplaceAllStringFunc(info.Body, func(_ string) string {
		n++
		if n > len(parameters) {
			return ""
		}
		return parameters[n-1]
	})
	if n != len(parameters) {
		return "", composerInvalid(composerMismatch)
	}
	if utf8.RuneCountInString(body) > 1024 {
		return "", composerInvalid("Il testo completo del modello Meta supera i 1024 caratteri.")
	}
	return body, nil
}

// A single position wraps a local message. Multiple positions map one local
// variable each and preserve every literal part of the approved translation.
func renderTranslation(info domain.MessageTranslation, localBody string, values map[string]string, rendered string) (string, *domain.MessageTranslationPreview, error) {
	params := []string{}
	if info.ParameterCount == 1 {
		params = append(params, rendered)
	} else {
		shape := composerVariable.ReplaceAllStringFunc(localBody, func(token string) string {
			params = append(params, values[composerVariable.FindStringSubmatch(token)[1]])
			return "{{" + strconv.Itoa(len(params)) + "}}"
		})
		if shape != info.Body || len(params) != info.ParameterCount {
			return "", nil, composerInvalid(composerMismatch)
		}
	}
	body, err := composeWhatsApp(info, params)
	return body, &domain.MessageTranslationPreview{MessageTranslation: info, Parameters: params}, err
}

func sampleTranslation(row domain.MessageTemplate, info domain.MessageTranslation) (dto.MessageText, error) {
	sample, err := dto.SampleMessageTemplate(row)
	if err != nil || row.WhatsAppTemplate == "" {
		return sample, err
	}
	sample.Body, _, err = renderTranslation(info, row.Body, dto.SampleMessageValues(), sample.Body)
	return sample, err
}

func composerVersion(at time.Time) string {
	return at.UTC().Format("2006-01-02T15:04:05.000000-07:00")
}

func composerEdits(data domain.RequestObject) ([]string, error) {
	raw, _ := data.Lookup("parameters")
	items, ok := raw.([]any)
	if !ok || len(items) > 10 {
		return nil, composerInvalid(composerParameters)
	}
	edits := make([]string, len(items))
	for i, item := range items {
		value, ok := item.(string)
		if !ok {
			return nil, composerInvalid(composerParameters)
		}
		edits[i] = value
	}
	return edits, nil
}

// Fetch the latest approved text before taking mutation locks. Replays use
// their saved outcome even when the provider can no longer be contacted.
func (s *MessageTemplates) currentTranslation(ctx context.Context, identity domain.ResolvedIdentity, id string, data domain.RequestObject) (domain.MessageTranslation, string, error) {
	var zero domain.MessageTranslation
	action, _ := data.Lookup("action")
	if _, present := data.Lookup("parameters"); action != "send" || !present {
		return zero, "", nil
	}
	tx, association, _, err := s.begin(ctx, identity, false)
	if err != nil {
		return zero, "", err
	}
	defer tx.Rollback()
	key, err := tx.OutgoingTranslation(ctx, association, identity.Actor.ID, id)
	if err != nil {
		return zero, "", err
	}
	if err = tx.Commit(); err != nil {
		return zero, "", err
	}
	translation, sender, err := s.translation(ctx, identity, key)
	var invalid *dto.MessageTemplateError
	if errors.As(err, &invalid) {
		return zero, "", ErrStalePreview
	}
	return translation, sender, err
}
