package whatsapp

import (
	"encoding/json"
	"regexp"
	"strconv"
	"strings"
	"unicode/utf8"
)

// Template is the small, shared projection used by administration and by
// the composer. Never forward the provider response or its sample values.
type Template struct {
	Name           string `json:"name"`
	Language       string `json:"language"`
	Body           string `json:"body"`
	ParameterCount int    `json:"parameter_count"`
	Status         string `json:"status"`
	Supported      bool   `json:"supported"`
	Reason         string `json:"reason"`
}

var (
	templateName     = regexp.MustCompile(`^[a-z0-9_]{1,512}$`)
	templateLanguage = regexp.MustCompile(`^[A-Za-z0-9_]{1,35}$`)
	templateVariable = regexp.MustCompile(`\{\{[0-9]+\}\}`)
	badParameter     = regexp.MustCompile(`[\x00-\x1f]| {5}`)
)

func ValidParameter(value string) bool {
	return utf8.ValidString(value) && strings.TrimSpace(value) != "" && utf8.RuneCountInString(value) <= 1024 && !badParameter.MatchString(value)
}

func TemplateInfo(raw Object) Template {
	var info Template
	info.Name, _ = raw["name"].(string)
	info.Language, _ = raw["language"].(string)
	info.Status, _ = raw["status"].(string)
	parts, _ := raw["components"].([]any)
	for _, item := range parts {
		if p, ok := item.(Object); ok && p["type"] == "BODY" {
			if text, ok := p["text"].(string); ok {
				info.Body = text
				break
			}
		}
	}
	markers := templateVariable.FindAllString(info.Body, -1)
	info.ParameterCount = len(markers)
	ordered := len(markers) <= 10
	for i, marker := range markers {
		if marker != "{{"+strconv.Itoa(i+1)+"}}" {
			ordered = false
			break
		}
	}
	switch {
	case info.Status != "APPROVED":
		info.Reason = "In attesa di approvazione o non disponibile su Meta."
	case !templateName.MatchString(info.Name) || !templateLanguage.MatchString(info.Language):
		info.Reason = "Nome o lingua del modello non validi."
	case len(parts) != 1 || strings.TrimSpace(info.Body) == "" || utf8.RuneCountInString(info.Body) > 1024:
		info.Reason = "Usa un modello con il solo corpo testuale (massimo 1024 caratteri)."
	case !ordered || !utf8.ValidString(info.Body) || strings.ContainsAny(templateVariable.ReplaceAllString(info.Body, ""), "{}\x00"):
		info.Reason = "Usa al massimo 10 variabili numerate in ordine da {{1}}."
	default:
		info.Supported = true
	}
	return info
}

// Explicit sends are bound to the sender the operator previewed. Decode a
// positional list only for tagged rows, never for arbitrary notification text.
func (p *CloudAPI) deliveryParameters(event, body string) ([]string, error) {
	kind, _, ok := strings.Cut(event, ":")
	if !ok || (kind != "composer" && kind != "test") {
		return nil, nil
	}
	expected := kind + ":" + p.config.PhoneID + ":" + p.config.AccountID
	if event == expected {
		return nil, nil
	}
	if event != expected+":multi" {
		return nil, &ProviderError{"sender_changed", "Il mittente è cambiato. Crea una nuova anteprima.", false}
	}
	var params []string
	invalid := &ProviderError{"invalid_parameters", "Parametri del modello non validi.", false}
	if json.Unmarshal([]byte(body), &params) != nil || len(params) < 2 || len(params) > 10 {
		return nil, invalid
	}
	for _, v := range params {
		if !ValidParameter(v) {
			return nil, invalid
		}
	}
	return params, nil
}
