package whatsapp

import (
	"slices"
	"strings"
	"testing"

	"github.com/carbogninalberto/assozeta/BE_GO/internal/config"
)

func TestWhatsAppTemplateCompatibility(t *testing.T) {
	for _, test := range []struct {
		body string
		n    int
	}{
		{"Promemoria", 0}, {"Avviso: {{1}}", 1}, {"Ciao {{1}}, il {{2}} alle {{3}}.", 3},
		{"Ciao {{cliente}}", -1}, {"Ciao {{01}}", -1}, {"Ciao {{2}}", -1},
		{"Ciao {{1}} / {{1}}", -1}, {"{{1}} {{2}} {{3}} {{4}} {{5}} {{6}} {{7}} {{8}} {{9}} {{10}} {{11}}", -1},
		{strings.Repeat("è", 1025), -1},
	} {
		raw := Object{"name": "avviso", "language": "it_IT", "status": "APPROVED",
			"components": []any{Object{"type": "BODY", "text": test.body}}}
		info := TemplateInfo(raw)
		if info.Supported != (test.n >= 0) || info.Supported != (info.Reason == "") || (info.Supported && info.ParameterCount != test.n) {
			t.Fatalf("unexpected translation %#v", info)
		}
		raw["status"] = "PENDING"
		if TemplateInfo(raw).Supported {
			t.Fatal("pending translation usable")
		}
		raw["status"] = "APPROVED"
		raw["components"] = append(raw["components"].([]any), Object{"type": "BUTTONS"})
		if TemplateInfo(raw).Supported {
			t.Fatal("additional component usable")
		}
	}
}

func TestWhatsAppBoundSenderAndPositionalValues(t *testing.T) {
	api := NewCloudAPI(config.WhatsAppSettings{PhoneID: "123", AccountID: "456"})
	const payload = `["È ora","18:30"]`
	for _, event := range []string{"test:123:456:multi", "composer:123:456:multi"} {
		values, err := api.deliveryParameters(event, payload)
		if err != nil || !slices.Equal(values, []string{"È ora", "18:30"}) {
			t.Fatal(event, values, err)
		}
		for _, invalid := range []string{`[]`, `["uno"]`, `["due",null]`, `["a","b\n"]`, `["a","b     c"]`} {
			if _, err := api.deliveryParameters(event, invalid); err == nil {
				t.Fatalf("accepted %s", invalid)
			}
		}
	}
	for _, event := range []string{"test:123:456", "composer:123:456", "payment"} {
		if values, err := api.deliveryParameters(event, payload); err != nil || values != nil {
			t.Fatal("ordinary notification body interpreted as parameters", event)
		}
	}
	for _, event := range []string{"test:123:789", "composer:987:456:multi"} {
		if _, err := api.deliveryParameters(event, payload); err == nil {
			t.Fatal("changed sender", event)
		}
	}
}
