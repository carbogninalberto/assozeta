package repository

import (
	"context"
	"database/sql"
	"errors"
	"time"

	"github.com/carbogninalberto/assozeta/BE_GO/internal/domain"
)

func (r *InstanceAdmin) WhatsAppActivity(ctx context.Context, tag string) ([]domain.WhatsAppActivity, *time.Time, error) {
	activity := []domain.WhatsAppActivity{}
	err := r.db.SelectContext(ctx, &activity, `
        SELECT CASE WHEN event_type IN ($1,$2) THEN id::text ELSE '' END AS id,
            CASE WHEN event_type IN ($1,$2) THEN 'test' ELSE event_type END AS event,
            CASE WHEN event_type IN ($1,$2) THEN '•••'||right(recipient,3) ELSE '' END AS recipient,
            CASE WHEN error_code IN ('network','invalid_response') AND provider_message_id IS NULL THEN 'unknown' ELSE status END AS status,
            CASE WHEN error_code ~ '^[a-z0-9_]{1,32}$' THEN error_code ELSE '' END AS code, attempts,
            to_char(created_at AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS.US"+00:00"') AS created_at
        FROM communications_whatsappdelivery WHERE event_type IN ($1,$2,'payment','subscription')
        ORDER BY created_at DESC,id DESC LIMIT 20`, tag, tag+":multi")
	if err != nil {
		return nil, nil, err
	}
	var last *time.Time
	err = r.db.QueryRowContext(ctx, `
        SELECT max(receipt.occurred_at) FROM communications_whatsappreceipt receipt
        JOIN communications_whatsappdelivery d ON d.id=receipt.delivery_id
        WHERE d.event_type IN ($1,$2)`, tag, tag+":multi").Scan(&last)
	return activity, last, err
}

// QueueWhatsAppTest commits the revision check, lease and test delivery together.
// Matching retries return the existing state without claiming another lease.
func (r *InstanceAdmin) QueueWhatsAppTest(ctx context.Context, test domain.WhatsAppTest, check func(*domain.InstanceAdminRow, *domain.WhatsAppTest) (*domain.InstanceAdminUpdate, error)) error {
	tx, err := r.db.BeginTxx(ctx, nil)
	if err != nil {
		return err
	}
	defer tx.Rollback()
	var row domain.InstanceAdminRow
	if err = tx.GetContext(ctx, &row, instanceAdminColumns+" FOR UPDATE"); err != nil {
		return err
	}
	existing := new(domain.WhatsAppTest)
	err = tx.GetContext(ctx, existing, `SELECT id,event_type,recipient,body,template_name,template_language,status
        FROM communications_whatsappdelivery WHERE id=$1`, test.ID)
	if errors.Is(err, sql.ErrNoRows) {
		existing = nil
	} else if err != nil {
		return err
	}
	update, err := check(&row, existing)
	if err != nil {
		return err
	}
	if existing == nil {
		if err = applyInstanceAdminUpdate(ctx, tx, row.ID, update); err != nil {
			return err
		}
		_, err = tx.ExecContext(ctx, `INSERT INTO communications_whatsappdelivery
            (id,event_type,recipient,body,template_name,template_language,status,attempts,error_code,error_message,created_at,updated_at,next_attempt_at)
            VALUES($1,$2,$3,$4,$5,$6,'queued',0,'','',now(),now(),now())`, test.ID, test.Event, test.Recipient, test.Body, test.Name, test.Language)
		if err != nil {
			return err
		}
	}
	return tx.Commit()
}
