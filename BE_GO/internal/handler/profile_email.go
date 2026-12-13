package handler

import (
	"context"
	"mime"
	"net/http"

	"github.com/carbogninalberto/assozeta/BE_GO/internal/paymentcategorylifecycle"
	"github.com/carbogninalberto/assozeta/BE_GO/internal/service"
	"github.com/labstack/echo/v4"
)

type ProfileEmailHandler struct {
	change     *service.ProfileEmail
	actors     *service.ActorAuthentication
	identities *service.IdentityResolver
	audit      LoginAuditReader
	operations *paymentcategorylifecycle.Lifecycle
}

func NewProfileEmailHandler(change *service.ProfileEmail, actors *service.ActorAuthentication, identities *service.IdentityResolver,
	audit LoginAuditReader, operations *paymentcategorylifecycle.Lifecycle) *ProfileEmailHandler {
	return &ProfileEmailHandler{change, actors, identities, audit, operations}
}

func (h *ProfileEmailHandler) Handle(c echo.Context) error {
	c.Response().Header().Set("Cache-Control", "no-store")
	identity, err := authenticatedRESTIdentity(c, h.actors, h.identities, "GET, POST", "profile_email")
	if identity == nil {
		return err
	}
	for _, field := range []string{"user_id", "user", "actor_id", "target_id"} {
		if c.QueryParams().Has(field) {
			return c.JSON(http.StatusBadRequest, map[string]string{"detail": "Richiesta non valida."})
		}
	}
	switch c.Request().Method {
	case http.MethodOptions:
		return c.JSON(200, map[string]any{"name": "Profile Email", "description": "",
			"renders": []string{"application/json"}, "parses": []string{"application/json"}})
	case http.MethodGet:
		answer, err := h.change.Status(c.Request().Context(), *identity)
		return oauthAnswer(c, answer, err)
	case http.MethodPost:
		if r := c.Request(); r.ContentLength != 0 {
			media, _, _ := mime.ParseMediaType(r.Header.Get("Content-Type"))
			if media != "application/json" {
				return restError(c, &restInputError{Status: 415, Detail: restText(r, "media")})
			}
		}
		write, release, err := admitRESTWrite(c, h.operations, h.audit)
		if write == nil {
			return err
		}
		defer release()
		answer, err := h.change.Submit(write.Context, *identity, write.Body, write.Audit)
		return oauthAnswer(c, answer, err)
	default:
		return restError(c, &restInputError{Status: 405, Detail: restText(c.Request(), "method")})
	}
}

// SendAccountMail uses the same server and TLS configuration as the system
// email probe. Verification codes never enter the task queue.
func (h *InstanceOutboundHandler) SendAccountMail(ctx context.Context, recipient, subject, body string) error {
	return h.outbound.SendAccountMail(ctx, recipient, subject, body)
}
