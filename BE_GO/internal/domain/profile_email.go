package domain

import (
	"context"
	"time"
)

// ProfileEmailState is private persistence state. Return only the explicit
// status projection to callers, never the challenge or account credentials.
type ProfileEmailState struct {
	ID                 string     `db:"user_id" json:"-"`
	FirstName          string     `db:"first_name" json:"-"`
	LastName           string     `db:"last_name" json:"-"`
	Email              string     `db:"email" json:"-"`
	Password           string     `db:"password" json:"-"`
	TwoFA              bool       `db:"two_fa" json:"-"`
	TwoFASecret        *string    `db:"two_fa_secret" json:"-"`
	PendingEmail       string     `db:"pending_email" json:"-"`
	Digest             string     `db:"digest" json:"-"`
	ExpiresAt          *time.Time `db:"expires_at" json:"-"`
	Attempts           int        `db:"attempts" json:"-"`
	LastSentAt         *time.Time `db:"last_sent_at" json:"-"`
	WindowStartedAt    *time.Time `db:"window_started_at" json:"-"`
	RequestCount       int        `db:"request_count" json:"-"`
	RecoveryGeneration *string    `db:"recovery_generation" json:"-"`
}

type EmailAvailable func(email string, lock bool) (bool, error)
type ProfileEmailMutation func(*ProfileEmailState, EmailAvailable) error

type ProfileEmailStore interface {
	ReadProfileEmail(context.Context, string) (*ProfileEmailState, error)
	UpdateProfileEmail(context.Context, string, LoginAuditContext, time.Time, ProfileEmailMutation) error
}
