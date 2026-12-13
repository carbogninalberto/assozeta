package service

import (
	"context"
	"errors"
	"math/big"
	"strconv"
	"strings"
	"unicode/utf8"

	"github.com/carbogninalberto/assozeta/BE_GO/internal/config"
	"github.com/carbogninalberto/assozeta/BE_GO/internal/domain"
	"github.com/carbogninalberto/assozeta/BE_GO/internal/dto"
	"github.com/carbogninalberto/assozeta/BE_GO/internal/whatsapp"
	"github.com/google/uuid"
)

const (
	waStale           = "Configurazione cambiata. Ricarica e riprova."
	waTemplateChanged = "Modello cambiato o non approvato. Aggiorna i modelli e ripeti l’anteprima."
	waBadValues       = "Compila ogni variabile con un testo su una riga, senza tabulazioni o spazi ripetuti."
	waLimited         = "Operazione già richiesta. Attendi 20 secondi prima di riprovare."
)

func whatsappProblem(err error) error {
	var failure *whatsapp.ProviderError
	if errors.As(err, &failure) {
		switch failure.Code {
		case "190", "401":
			return instanceAdminError("Token non valido o scaduto. Generane uno nuovo in Meta e salvalo.", 502)
		case "10", "200", "403", "131005":
			return instanceAdminError("Verifica i permessi di gestione WhatsApp e l’accesso al WABA.", 502)
		case "not_found":
			return instanceAdminError(waTemplateChanged, 409)
		case "100", "404":
			return instanceAdminError("Verifica ID account, nome, lingua e contenuto del modello in Meta.", 502)
		case "429":
			return instanceAdminError("Meta limita le richieste. Attendi prima di riprovare.", 429)
		}
	}
	return instanceAdminError("Risposta Meta non confermata. Controlla lo stato in Meta prima di riprovare.", 502)
}

func waProjection(cfg config.WhatsAppSettings, raw whatsapp.Object) (whatsapp.Template, error) {
	t := whatsapp.TemplateInfo(raw)
	for _, secret := range []string{cfg.AccessToken, cfg.AppSecret, cfg.VerifyToken} {
		if secret != "" && (strings.Contains(t.Name, secret) || strings.Contains(t.Language, secret) || strings.Contains(t.Body, secret) || strings.Contains(t.Status, secret)) {
			return whatsapp.Template{}, whatsappProblem(nil)
		}
	}
	return t, nil
}

func waParameters(t whatsapp.Template, data domain.RequestObject, key string) ([]any, error) {
	var params []any
	if values, found := data.Lookup(key); found {
		var ok bool
		if params, ok = values.([]any); !ok {
			return nil, instanceAdminError(waBadValues, 400)
		}
	}
	if len(params) != t.ParameterCount {
		return nil, instanceAdminError(waBadValues, 400)
	}
	size := utf8.RuneCountInString(t.Body)
	for i, v := range params {
		text, _ := v.(string)
		if !whatsapp.ValidParameter(text) {
			return nil, instanceAdminError(waBadValues, 400)
		}
		size += utf8.RuneCountInString(text) - len("{{"+strconv.Itoa(i+1)+"}}")
	}
	if size > 1024 {
		return nil, instanceAdminError("Il messaggio completo supera 1024 caratteri.", 400)
	}
	return params, nil
}

func waValue(data domain.RequestObject, key string) string {
	value, _ := data.Lookup(key)
	text, _ := value.(string)
	return text
}

func (s *InstanceOutbound) registerWhatsApp(ctx context.Context, provider *whatsapp.CloudAPI, data domain.RequestObject) (map[string]any, error) {
	body := whatsapp.Object{"type": "BODY", "text": waValue(data, "body")}
	definition := whatsapp.Object{"name": waValue(data, "name"), "language": waValue(data, "language"), "category": "UTILITY", "components": []any{body}, "status": "APPROVED"}
	info := whatsapp.TemplateInfo(definition)
	delete(definition, "status")
	if !info.Supported {
		return nil, instanceAdminError(info.Reason, 400)
	}
	values, err := waParameters(info, data, "examples")
	if err != nil {
		return nil, err
	}
	if len(values) > 0 {
		body["example"] = whatsapp.Object{"body_text": []any{values}}
	}
	claimed, err := s.claim(ctx, "whatsapp_register", 20)
	if err != nil {
		return nil, err
	}
	if !claimed {
		return nil, instanceAdminError(waLimited, 429)
	}
	result, err := provider.RegisterTemplate(ctx, definition)
	if err != nil {
		return nil, whatsappProblem(err)
	}
	status, _ := result["status"].(string)
	if status != "PENDING" && status != "APPROVED" && status != "REJECTED" {
		return nil, whatsappProblem(nil)
	}
	return map[string]any{"status": status}, nil
}

func (s *InstanceOutbound) sendWhatsAppTest(ctx context.Context, provider *whatsapp.CloudAPI, cfg config.WhatsAppSettings, revision *big.Int, data domain.RequestObject) (map[string]any, error) {
	if !cfg.DeliveryEnabled() {
		return nil, instanceAdminError("Abilita e salva WhatsApp per inviare una prova. Puoi lasciare gli eventi disattivati.", 400)
	}
	recipient := dto.MessageRecipientAddress(domain.MessageRecipient{Phone: waValue(data, "recipient")}, "whatsapp")
	if recipient == "" {
		return nil, instanceAdminError("Inserisci un numero di prova con prefisso internazionale, ad esempio +39.", 400)
	}
	requestID, err := uuid.Parse(waValue(data, "request_id"))
	if err != nil {
		return nil, instanceAdminError("Identificativo della prova non valido.", 400)
	}
	tag := "test:" + cfg.PhoneID + ":" + cfg.AccountID
	id := uuid.NewSHA1(uuid.NameSpaceURL, []byte("assozeta-whatsapp-"+tag+":"+requestID.String())).String()
	raw, err := provider.GetTemplate(ctx, waValue(data, "name"), waValue(data, "language"))
	if err != nil {
		return nil, whatsappProblem(err)
	}
	info, err := waProjection(cfg, raw)
	if err != nil {
		return nil, err
	}
	if !info.Supported || waValue(data, "body") != info.Body {
		return nil, instanceAdminError(waTemplateChanged, 409)
	}
	params, err := waParameters(info, data, "parameters")
	if err != nil {
		return nil, err
	}
	test := domain.WhatsAppTest{ID: id, Event: tag, Recipient: recipient, Name: info.Name, Language: info.Language, Status: "queued"}
	if len(params) == 1 {
		test.Body, _ = params[0].(string)
	} else if len(params) > 1 {
		test.Event += ":multi"
		test.Body = string(dto.PythonJSONDumpsCompact(params))
	}
	err = s.admin.store.QueueWhatsAppTest(ctx, test, func(row *domain.InstanceAdminRow, existing *domain.WhatsAppTest) (*domain.InstanceAdminUpdate, error) {
		current, err := s.admin.effective("whatsapp", row, false)
		if err != nil {
			return nil, err
		}
		if !pythonEqual(current.revision, revision) {
			return nil, instanceAdminError(waStale, 409)
		}
		if existing != nil {
			test.Status = existing.Status
			if *existing != test {
				return nil, instanceAdminError("Identificativo della prova già utilizzato.", 409)
			}
			return nil, nil
		}
		raw, err := s.lease("whatsapp_send", 20)(row.DiagnosticResults)
		if err != nil {
			return nil, err
		}
		if raw == nil {
			return nil, instanceAdminError(waLimited, 429)
		}
		return &domain.InstanceAdminUpdate{DiagnosticResults: raw}, nil
	})
	if err != nil {
		return nil, err
	}
	return map[string]any{"id": id, "status": test.Status}, nil
}

func (s *InstanceOutbound) WhatsAppActivity(ctx context.Context) (map[string]any, error) {
	row, err := s.admin.row(ctx)
	if err != nil {
		return nil, err
	}
	current, err := s.admin.effective("whatsapp", row, false)
	if err != nil {
		return nil, err
	}
	cfg := s.admin.whatsAppConfig(current)
	recent, last, err := s.admin.store.WhatsAppActivity(ctx, "test:"+cfg.PhoneID+":"+cfg.AccountID)
	if err != nil {
		return nil, err
	}
	var stamp any
	if last != nil {
		stamp = pythonISOFormat(last.UTC())
	}
	return map[string]any{"deliveries": recent, "last_receipt_at": stamp}, nil
}

func (s *InstanceOutbound) WhatsAppOperation(ctx context.Context, body any) (map[string]any, error) {
	data, ok := body.(domain.RequestObject)
	if !ok {
		return nil, instanceAdminError("Richiesta non valida.", 400)
	}
	revision, err := requestRevision(body)
	if err != nil {
		return nil, err
	}
	row, err := s.admin.row(ctx)
	if err != nil {
		return nil, err
	}
	current, err := s.admin.effective("whatsapp", row, true)
	if errors.Is(err, errInstanceAdminCredential) {
		return nil, instanceAdminError("Una credenziale salvata non è leggibile. Inseriscila di nuovo.", 400)
	}
	if err != nil {
		return nil, err
	}
	if !pythonEqual(current.revision, revision) {
		return nil, instanceAdminError(waStale, 409)
	}
	cfg := s.admin.whatsAppConfig(current)
	if cfg.AccountID == "" || cfg.AccessToken == "" {
		return nil, instanceAdminError("Salva ID account WhatsApp Business e token di accesso.", 400)
	}
	provider := whatsapp.NewCloudAPI(cfg)
	action := waValue(data, "action")
	if action == "list" {
		raw, err := provider.ReviewTemplates(ctx)
		if err != nil {
			return nil, whatsappProblem(err)
		}
		items := make([]whatsapp.Template, 0, len(raw))
		for _, item := range raw {
			t, err := waProjection(cfg, item)
			if err != nil {
				return nil, err
			}
			items = append(items, t)
		}
		return map[string]any{"templates": items}, nil
	}
	if confirmed, _ := data.Lookup("confirmed"); confirmed != true {
		return nil, instanceAdminError("Conferma esplicitamente l’operazione.", 400)
	}
	switch action {
	case "register":
		return s.registerWhatsApp(ctx, provider, data)
	case "send":
		return s.sendWhatsAppTest(ctx, provider, cfg, revision, data)
	}
	return nil, instanceAdminError("Operazione non valida.", 400)
}
