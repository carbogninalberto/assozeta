package domain

type WhatsAppTest struct {
	ID        string `db:"id"`
	Event     string `db:"event_type"`
	Recipient string `db:"recipient"`
	Body      string `db:"body"`
	Name      string `db:"template_name"`
	Language  string `db:"template_language"`
	Status    string `db:"status"`
}

// WhatsAppActivity is intentionally limited to operational details.
type WhatsAppActivity struct {
	ID        string `db:"id" json:"id"`
	Event     string `db:"event" json:"event"`
	Recipient string `db:"recipient" json:"recipient"`
	Status    string `db:"status" json:"status"`
	Code      string `db:"code" json:"code"`
	Attempts  int    `db:"attempts" json:"attempts"`
	CreatedAt string `db:"created_at" json:"created_at"`
}
