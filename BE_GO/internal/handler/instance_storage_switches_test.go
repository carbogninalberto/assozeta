package handler

import (
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"

	"github.com/carbogninalberto/assozeta/BE_GO/internal/domain"
	"github.com/carbogninalberto/assozeta/BE_GO/internal/paymentcategorylifecycle"
	"github.com/carbogninalberto/assozeta/BE_GO/internal/service"
	"github.com/labstack/echo/v4"
)

func TestStorageSwitchesRouteUsesOwnerAdmissionBeforeValidation(t *testing.T) {
	const actor = "d1000000-0000-4000-8000-000000000001"
	const path = "/instance/admin/storage-switches"
	accounts := messageReadsAccountsTest{actor: {ID: actor, Role: domain.RoleAssociation, Active: true}}
	runner := &reclaimRunner{}
	for _, tc := range []struct {
		name, method, auth, body string
		owner                    bool
		want                     int
	}{
		{"anonymous", http.MethodPost, "", `{}`, false, 401},
		{"denied", http.MethodPost, "Bearer valid", `{}`, false, 403},
		{"extra key", http.MethodPost, "Bearer valid", `{"request_id":"d1000000-0000-4000-8000-000000000002","target":"garage","password":"right","extra":true}`, true, 400},
		{"invalid target", http.MethodPost, "Bearer valid", `{"request_id":"d1000000-0000-4000-8000-000000000002","target":"minIO","password":"right"}`, true, 400},
		{"invalid request id", http.MethodPost, "Bearer valid", `{"request_id":"retry","target":"garage","password":"right"}`, true, 400},
		{"options", http.MethodOptions, "Bearer valid", "", true, 200},
	} {
		t.Run(tc.name, func(t *testing.T) {
			admin := service.NewInstanceAdmin(nil, reclaimAccess{owner: tc.owner}, service.InstanceAdminEnvironment{}, nil)
			actors := service.NewActorAuthentication(accounts, &messageReadsTokensTest{sub: actor})
			identities := service.NewIdentityResolver(accounts, nil, nil, service.NewPermissions(), nil)
			audit := func(*http.Request) (domain.LoginAuditContext, error) { return domain.LoginAuditContext{}, nil }
			actions := service.NewInstanceBackupActions(nil, runner, nil, nil, nil, service.BackupActionsLimits{})
			h := NewInstanceBackupActionsHandler(
				NewInstanceAdminHandler(admin, actors, identities, audit, paymentcategorylifecycle.New()), actions)
			router := echo.New()
			router.Any(path, h.StorageSwitches)
			req := httptest.NewRequest(tc.method, path, strings.NewReader(tc.body))
			req.Header.Set("Authorization", tc.auth)
			req.Header.Set("Content-Type", "application/json")
			rec := httptest.NewRecorder()
			router.ServeHTTP(rec, req)
			if rec.Code != tc.want {
				t.Fatalf("got %d %s, want %d", rec.Code, rec.Body.String(), tc.want)
			}
			if rec.Header().Get("Cache-Control") != "no-store" {
				t.Fatalf("Cache-Control %q", rec.Header().Get("Cache-Control"))
			}
			if tc.want == http.StatusOK {
				if rec.Header().Get("Allow") != "POST, OPTIONS" {
					t.Fatalf("Allow %q", rec.Header().Get("Allow"))
				}
			} else if runner.method != "" {
				t.Fatalf("request reached the runner: %s %s %s", runner.method, runner.path, runner.body)
			}
		})
	}
}

func TestStorageSwitchesRejectsGet(t *testing.T) {
	const actor = "d1000000-0000-4000-8000-000000000001"
	accounts := messageReadsAccountsTest{actor: {ID: actor, Role: domain.RoleAssociation, Active: true}}
	admin := service.NewInstanceAdmin(nil, reclaimAccess{owner: true}, service.InstanceAdminEnvironment{}, nil)
	actions := service.NewInstanceBackupActions(nil, &reclaimRunner{}, nil, nil, nil, service.BackupActionsLimits{})
	h := NewInstanceBackupActionsHandler(NewInstanceAdminHandler(admin,
		service.NewActorAuthentication(accounts, &messageReadsTokensTest{sub: actor}),
		service.NewIdentityResolver(accounts, nil, nil, service.NewPermissions(), nil),
		func(*http.Request) (domain.LoginAuditContext, error) { return domain.LoginAuditContext{}, nil },
		paymentcategorylifecycle.New()), actions)
	router := echo.New()
	router.Any("/instance/admin/storage-switches", h.StorageSwitches)
	req := httptest.NewRequest(http.MethodGet, "/instance/admin/storage-switches", nil)
	req.Header.Set("Authorization", "Bearer valid")
	rec := httptest.NewRecorder()
	router.ServeHTTP(rec, req)
	if rec.Code != http.StatusMethodNotAllowed {
		t.Fatalf("got %d %s", rec.Code, rec.Body.String())
	}
}
