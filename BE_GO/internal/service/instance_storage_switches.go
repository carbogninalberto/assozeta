package service

import (
	"context"
	"net/http"

	"github.com/carbogninalberto/assozeta/BE_GO/internal/domain"
	"github.com/carbogninalberto/assozeta/BE_GO/internal/dto"
)

// StorageSwitch is the owner-only POST /instance/admin/storage-switches. The
// runner owns the copy, verification and activation transaction.
func (s *InstanceBackupActions) StorageSwitch(ctx context.Context, request BackupActionsRequest, body any) (*BackupActionsReply, error) {
	object, ok := body.(domain.RequestObject)
	if !ok {
		return backupActionsError(400, backupActionsBadRequest), nil
	}
	exact, err := dto.InstanceAdminKeysExactly(object, "request_id", "target", "password")
	if err != nil || !exact || len(object) != 3 {
		return backupActionsError(400, backupActionsBadRequest), nil
	}
	requestID, err := dto.InstanceAdminRestartValue(object)
	if err != nil {
		return backupActionsError(400, backupActionsBadRequest), nil
	}
	targetValue, _ := object.Lookup("target")
	target, ok := targetValue.(string)
	if !ok || (target != "garage" && target != "minio") {
		return backupActionsError(400, backupActionsBadRequest), nil
	}
	if refusal, err := s.passwordConfirmation(ctx, request.Actor, body); refusal != nil || err != nil {
		return refusal, err
	}
	payload := domain.RequestObject{{Name: "request_id", Value: requestID}, {Name: "actor_id", Value: request.Actor},
		{Name: "target", Value: target}}
	return s.runtimeRelay(ctx, http.MethodPost, "/storage-switches", dto.PythonJSONDumps(payload))
}
