package repository

import (
	"context"
	"database/sql"
	"errors"
	"time"

	"github.com/carbogninalberto/assozeta/BE_GO/internal/domain"
	"github.com/jmoiron/sqlx"
)

type ProfileEmail struct{ db *sqlx.DB }

func NewProfileEmail(db *sqlx.DB) *ProfileEmail { return &ProfileEmail{db} }

const emailState = `SELECT u.user_id::text, u.first_name, u.last_name, u.email, u.password,
    u.two_fa, u.two_fa_secret, COALESCE(c.pending_email,'') AS pending_email, COALESCE(c.digest,'') AS digest,
    c.expires_at, COALESCE(c.attempts,0) AS attempts, c.last_sent_at, c.window_started_at,
    COALESCE(c.request_count,0) AS request_count, c.recovery_generation::text
    FROM bakney_user u LEFT JOIN account_email_change c ON c.user_id=u.user_id
    WHERE u.user_id=$1 AND u.is_active AND NOT u.deleted`

func readProfileEmail(ctx context.Context, db sqlx.QueryerContext, id string) (*domain.ProfileEmailState, error) {
	var state domain.ProfileEmailState
	err := sqlx.GetContext(ctx, db, &state, emailState, id)
	if errors.Is(err, sql.ErrNoRows) {
		return nil, domain.ErrAccountNotFound
	}
	return &state, err
}

func (r *ProfileEmail) ReadProfileEmail(ctx context.Context, id string) (*domain.ProfileEmailState, error) {
	return readProfileEmail(ctx, r.db, id)
}

func (r *ProfileEmail) UpdateProfileEmail(ctx context.Context, id string, audit domain.LoginAuditContext, now time.Time, mutate domain.ProfileEmailMutation) error {
	tx, err := beginOwnedTransaction(ctx, r.db, &sql.TxOptions{Isolation: sql.LevelReadCommitted})
	if err != nil {
		return err
	}
	defer tx.Rollback()
	// Lock the account before reading its challenge. An absent challenge row
	// must serialize identically to an existing one in Django and Go.
	var locked string
	if err = tx.tx.GetContext(ctx, &locked, `SELECT user_id::text FROM bakney_user WHERE user_id=$1 AND is_active AND NOT deleted FOR UPDATE`, id); err != nil {
		if errors.Is(err, sql.ErrNoRows) {
			return domain.ErrAccountNotFound
		}
		return err
	}
	state, err := readProfileEmail(ctx, tx.tx, id)
	if err != nil {
		return err
	}
	previous := state.Email
	available := func(email string, lock bool) (bool, error) {
		if lock {
			if _, err := tx.tx.ExecContext(ctx, `SELECT pg_advisory_xact_lock(hashtextextended($1, 2741))`, email); err != nil {
				return false, err
			}
		}
		var free bool
		err := tx.tx.GetContext(ctx, &free, `SELECT NOT EXISTS(SELECT 1 FROM bakney_user
            WHERE NOT deleted AND UPPER(TRIM(email))=UPPER($1))`, email)
		return free, err
	}
	if err = mutate(state, available); err != nil {
		return err
	}
	if state.Email != previous {
		if _, err = tx.tx.ExecContext(ctx, `UPDATE bakney_user SET email=$2 WHERE user_id=$1`, id, state.Email); err != nil {
			return err
		}
		audit.ActorID, audit.ActorEmail = &id, &previous
		entry := modelAuditEntry{Model: "user", Key: id, Representation: "name: " + state.FirstName + " " + state.LastName, Action: 1,
			Changes: map[string][2]string{"email": {previous, state.Email}}, Context: audit, At: now}
		if err = userIndex(ctx, tx.tx, id, "user.sport_association", &entry); err != nil {
			return err
		}
		if err = appendModelAudit(ctx, tx.tx, entry); err != nil {
			return err
		}
	}
	_, err = tx.tx.ExecContext(ctx, `INSERT INTO account_email_change
        (user_id,pending_email,digest,expires_at,attempts,last_sent_at,window_started_at,request_count,recovery_generation)
        VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9)
        ON CONFLICT (user_id) DO UPDATE SET
          pending_email=EXCLUDED.pending_email,digest=EXCLUDED.digest,expires_at=EXCLUDED.expires_at,
          attempts=EXCLUDED.attempts,last_sent_at=EXCLUDED.last_sent_at,window_started_at=EXCLUDED.window_started_at,
          request_count=EXCLUDED.request_count,recovery_generation=EXCLUDED.recovery_generation`,
		id, state.PendingEmail, state.Digest, state.ExpiresAt, state.Attempts, state.LastSentAt, state.WindowStartedAt, state.RequestCount, state.RecoveryGeneration)
	if err != nil {
		return err
	}
	return tx.Commit()
}
