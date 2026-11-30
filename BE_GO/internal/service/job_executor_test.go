package service

import (
	"context"
	"errors"
	"fmt"
	"io"
	"sync"
	"testing"
	"time"

	"github.com/carbogninalberto/assozeta/BE_GO/internal/domain"
	"github.com/google/uuid"
	"github.com/jackc/pgx/v5/pgconn"
)

type scriptedJobStore struct {
	mu     sync.Mutex
	claims []error
	job    domain.Job
	done   bool
}

func (s *scriptedJobStore) Claim(context.Context, []string, string, int, time.Duration) ([]domain.Job, error) {
	s.mu.Lock()
	defer s.mu.Unlock()
	if len(s.claims) > 0 {
		err := s.claims[0]
		s.claims = s.claims[1:]
		return nil, err
	}
	if s.done || s.job.ID == uuid.Nil {
		return nil, nil
	}
	return []domain.Job{s.job}, nil
}

func (s *scriptedJobStore) Renew(context.Context, uuid.UUID, uuid.UUID, time.Duration) error {
	return nil
}

func (s *scriptedJobStore) Fail(context.Context, uuid.UUID, uuid.UUID, string, bool, time.Duration) error {
	return nil
}

func (s *scriptedJobStore) Get(context.Context, uuid.UUID, uuid.UUID) (domain.Job, error) {
	s.mu.Lock()
	defer s.mu.Unlock()
	job := s.job
	if s.done {
		job.State = "completed"
	}
	return job, nil
}

type openAdmission struct{}

func (openAdmission) Acquire(context.Context) (io.Closer, *time.Time, error) { return nil, nil, nil }

func scriptedExecutor(t *testing.T, store *scriptedJobStore, run func(context.Context, domain.Job) error) *JobExecutor {
	t.Helper()
	executor, err := NewJobExecutor(store, openAdmission{}, map[string]JobDefinition{
		"contract.execute": {Version: 1, Timeout: time.Second, Run: run},
	}, JobExecutorOptions{Owner: "test", Concurrency: 2, Lease: time.Second, RenewInterval: 100 * time.Millisecond,
		StoreTimeout: 50 * time.Millisecond, PollInterval: time.Millisecond, MaintenanceInterval: time.Millisecond, DrainTimeout: time.Second})
	if err != nil {
		t.Fatal(err)
	}
	return executor
}

// A slow database used to stop the whole worker process on the first store
// timeout; the slot now backs off and the queued job still runs.
func TestJobExecutorRunSurvivesTransientStoreFailures(t *testing.T) {
	store := &scriptedJobStore{
		claims: []error{
			fmt.Errorf("claim: %w", context.DeadlineExceeded),
			&pgconn.PgError{Code: "08006"},
			&pgconn.PgError{Code: "57014"},
		},
		job: domain.Job{ID: uuid.New(), Kind: "contract.execute", Version: 1, State: "running", Attempts: 1, LeaseToken: uuid.New()},
	}
	ctx, stop := context.WithTimeout(context.Background(), 5*time.Second)
	defer stop()
	ran := make(chan struct{})
	executor := scriptedExecutor(t, store, func(context.Context, domain.Job) error {
		store.mu.Lock()
		store.done = true
		store.mu.Unlock()
		close(ran)
		return nil
	})
	result := make(chan error, 1)
	go func() { result <- executor.Run(ctx) }()
	select {
	case <-ran:
	case err := <-result:
		t.Fatalf("worker stopped on a transient store failure: %v", err)
	case <-ctx.Done():
		t.Fatal("job never ran after the store recovered")
	}
	stop()
	if err := <-result; err != nil {
		t.Fatal(err)
	}
}

func TestJobExecutorRunStopsOnInvalidStoreState(t *testing.T) {
	store := &scriptedJobStore{claims: []error{errors.Join(domain.ErrJobInvalid, context.DeadlineExceeded)}}
	ctx, stop := context.WithTimeout(context.Background(), 5*time.Second)
	defer stop()
	executor := scriptedExecutor(t, store, func(context.Context, domain.Job) error { return nil })
	if err := executor.Run(ctx); !errors.Is(err, domain.ErrJobInvalid) {
		t.Fatalf("invalid store state did not stop the worker: %v", err)
	}
}

func TestJobErrorReasonIsFixedVocabulary(t *testing.T) {
	for err, want := range map[error]string{
		fmt.Errorf("x: %w", context.DeadlineExceeded):     "timeout",
		&pgconn.PgError{Code: "40001", Message: "secret"}: "sqlstate_40001",
		io.ErrUnexpectedEOF:                               "connection",
		domain.ErrJobLeaseLost:                            "lease_lost",
		errors.New("unexpected text"):                     "other",
	} {
		if got := JobErrorReason(err); got != want {
			t.Fatalf("JobErrorReason(%v) = %q, want %q", err, got, want)
		}
	}
	if RecoverableJobError(errors.New("unexpected text")) || RecoverableJobError(&pgconn.PgError{Code: "23505"}) {
		t.Fatal("unknown or constraint failures must stay fatal")
	}
	// Ownership moving away from Go surfaces as lease loss and must stop intake.
	if RecoverableJobError(errors.Join(domain.ErrJobLeaseLost, context.DeadlineExceeded)) {
		t.Fatal("lease or ownership loss must stay fatal")
	}
}
