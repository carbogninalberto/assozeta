package main

import (
	"database/sql"
	"time"
)

const (
	apiMaxOpenConns    = 25
	apiConnMaxLifetime = 30 * time.Minute
)

// configureAPIPool keeps every connection the API opens instead of closing
// all but a few once a burst of requests is over. A new PostgreSQL backend
// starts with empty catalog caches, so its first queries spend ~10 ms planning
// (a dashboard load runs several requests at once and used to pay that on
// every burst); a reused backend plans the same queries in under 1 ms.
func configureAPIPool(db *sql.DB) {
	db.SetMaxOpenConns(apiMaxOpenConns)
	db.SetMaxIdleConns(apiMaxOpenConns)
	db.SetConnMaxLifetime(apiConnMaxLifetime)
}
