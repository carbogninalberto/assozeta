package main

import (
	"context"
	"database/sql"
	"database/sql/driver"
	"errors"
	"sync/atomic"
	"testing"
)

type poolCountingDriver struct{ opened atomic.Int64 }

func (d *poolCountingDriver) Open(string) (driver.Conn, error) {
	d.opened.Add(1)
	return poolCountingConn{}, nil
}

type poolCountingConn struct{}

func (poolCountingConn) Prepare(string) (driver.Stmt, error) { return nil, errors.New("unused") }
func (poolCountingConn) Close() error                        { return nil }
func (poolCountingConn) Begin() (driver.Tx, error)           { return nil, errors.New("unused") }

// A dashboard load runs several requests at once. Their connections must stay
// open afterwards, or the next load starts cold PostgreSQL backends again.
func TestAPIPoolReusesBurstConnections(t *testing.T) {
	counting := &poolCountingDriver{}
	db := sql.OpenDB(poolConnector{counting})
	defer db.Close()
	configureAPIPool(db)
	if got := db.Stats().MaxOpenConnections; got != apiMaxOpenConns {
		t.Fatalf("MaxOpenConnections = %d, want %d", got, apiMaxOpenConns)
	}

	const burst = 12
	ctx := context.Background()
	for round := 0; round < 3; round++ {
		conns := make([]*sql.Conn, 0, burst)
		for range burst {
			conn, err := db.Conn(ctx)
			if err != nil {
				t.Fatal(err)
			}
			conns = append(conns, conn)
		}
		for _, conn := range conns {
			if err := conn.Close(); err != nil {
				t.Fatal(err)
			}
		}
		if idle := db.Stats().Idle; idle != burst {
			t.Fatalf("round %d: %d idle connections after a burst of %d, want all kept", round, idle, burst)
		}
	}
	if opened := counting.opened.Load(); opened != burst {
		t.Fatalf("opened %d connections over three bursts of %d, want %d", opened, burst, burst)
	}
}

type poolConnector struct{ d *poolCountingDriver }

func (c poolConnector) Connect(context.Context) (driver.Conn, error) { return c.d.Open("") }
func (c poolConnector) Driver() driver.Driver                        { return c.d }
