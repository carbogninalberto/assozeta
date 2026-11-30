package repository

import (
	"context"
	"database/sql"
	"errors"

	"github.com/carbogninalberto/assozeta/BE_GO/internal/domain"
	"github.com/jackc/pgx/v5/pgconn"
	"github.com/jmoiron/sqlx"
)

type MembershipCardConfigurations struct{ db *sqlx.DB }

func NewMembershipCardConfigurations(db *sqlx.DB) *MembershipCardConfigurations {
	return &MembershipCardConfigurations{db: db}
}

var _ domain.MembershipCardConfigurationStore = (*MembershipCardConfigurations)(nil)

func (r *MembershipCardConfigurations) BeginCardConfiguration(ctx context.Context) (domain.MembershipCardConfigurationTransaction, error) {
	tx, err := beginOwnedTransaction(ctx, r.db, &sql.TxOptions{Isolation: sql.LevelReadCommitted})
	if err != nil {
		return nil, cardConfigurationError(err)
	}
	return &cardConfigurationTransaction{ownedTransaction: tx}, nil
}

type cardConfigurationTransaction struct{ *ownedTransaction }

// ExistingConfiguration serves the usual login without row locks: a locking
// read assigns a transaction ID and makes the commit wait for a WAL flush.
func (t *cardConfigurationTransaction) ExistingConfiguration(ctx context.Context, owner, association string) (*domain.MembershipCardConfiguration, bool, error) {
	var row struct {
		ID                 sql.NullString `db:"sport_association_membership_card_configuration_id"`
		AssociationID      sql.NullString `db:"sport_association_id"`
		EmitOnlyOnApproval sql.NullBool   `db:"emit_only_on_approval"`
		CustomizedTemplate []byte         `db:"customized_template"`
	}
	err := t.tx.GetContext(ctx, &row, `SELECT c.sport_association_membership_card_configuration_id,c.sport_association_id,
 c.emit_only_on_approval,COALESCE(c.customized_template,'null'::jsonb) AS customized_template
 FROM application_sportassociation a LEFT JOIN LATERAL (
  SELECT sport_association_membership_card_configuration_id,sport_association_id,emit_only_on_approval,customized_template
  FROM application_sportassociationmembershipcardconfiguration WHERE sport_association_id=a.sport_association_id
  ORDER BY sport_association_membership_card_configuration_id LIMIT 1) c ON true
 WHERE a.sport_association_id=$1 AND a.user_id=$2 AND NOT a.deleted`, association, owner)
	if errors.Is(err, sql.ErrNoRows) {
		return nil, false, nil
	}
	if err != nil {
		return nil, false, cardConfigurationError(err)
	}
	if !row.ID.Valid {
		return nil, true, nil
	}
	return &domain.MembershipCardConfiguration{ID: row.ID.String, AssociationID: row.AssociationID.String,
		EmitOnlyOnApproval: row.EmitOnlyOnApproval.Bool, CustomizedTemplate: row.CustomizedTemplate}, true, nil
}
func (t *cardConfigurationTransaction) LockAssociation(ctx context.Context, owner, association string) error {
	var id string
	err := t.tx.GetContext(ctx, &id, `SELECT sport_association_id FROM application_sportassociation
 WHERE sport_association_id=$1 AND user_id=$2 AND NOT deleted FOR UPDATE`, association, owner)
	if errors.Is(err, sql.ErrNoRows) {
		return domain.ErrAssociationNotFound
	}
	return cardConfigurationError(err)
}
func (t *cardConfigurationTransaction) FirstConfiguration(ctx context.Context, association string) (*domain.MembershipCardConfiguration, error) {
	var row domain.MembershipCardConfiguration
	err := t.tx.GetContext(ctx, &row, `SELECT sport_association_membership_card_configuration_id,sport_association_id,
 emit_only_on_approval,COALESCE(customized_template,'null'::jsonb) AS customized_template
 FROM application_sportassociationmembershipcardconfiguration WHERE sport_association_id=$1
 ORDER BY sport_association_membership_card_configuration_id LIMIT 1`, association)
	if errors.Is(err, sql.ErrNoRows) {
		return nil, nil
	}
	if err != nil {
		return nil, cardConfigurationError(err)
	}
	return &row, nil
}

// CreateDefault runs after LockAssociation; its fresh statement snapshot sees a
// configuration another caller committed while this one waited for the lock.
func (t *cardConfigurationTransaction) CreateDefault(ctx context.Context, id, association string) (bool, error) {
	result, err := t.tx.ExecContext(ctx, `INSERT INTO application_sportassociationmembershipcardconfiguration
 (sport_association_membership_card_configuration_id,sport_association_id,emit_only_on_approval,customized_template)
 SELECT $1::uuid,$2::uuid,false,NULL WHERE NOT EXISTS (SELECT 1 FROM application_sportassociationmembershipcardconfiguration WHERE sport_association_id=$2::uuid)`, id, association)
	if err != nil {
		return false, cardConfigurationError(err)
	}
	n, err := result.RowsAffected()
	return n == 1, cardConfigurationError(err)
}
func (t *cardConfigurationTransaction) AppendConfigurationAudit(ctx context.Context, event domain.MembershipCardConfigurationAudit) error {
	path := "direct"
	return cardConfigurationError(appendModelAudit(ctx, t.tx, modelAuditEntry{
		Model: "sportassociationmembershipcardconfiguration", Key: event.ID,
		Representation: "SportAssociationMembershipCardConfiguration object (" + event.ID + ")", Action: 0,
		Changes: event.Changes, Context: event.Context, AssociationID: &event.AssociationID, ResolutionPath: &path, At: event.At,
	}))
}
func (t *cardConfigurationTransaction) Commit() error {
	return cardConfigurationError(t.ownedTransaction.Commit())
}
func (t *cardConfigurationTransaction) Rollback() error { return t.ownedTransaction.Rollback() }
func cardConfigurationError(err error) error {
	var pg *pgconn.PgError
	if errors.As(err, &pg) && (pg.Code == "40001" || pg.Code == "40P01") {
		return errors.Join(domain.ErrCardConfigurationConflict, err)
	}
	return err
}
