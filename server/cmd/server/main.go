package main

import (
	"context"
	"errors"
	"log/slog"
	"net/http"
	"net/url"
	"os"
	"os/signal"
	"strconv"
	"strings"
	"syscall"
	"time"

	"pricesanalyzer/server/internal/gateway"
)

func env(name, fallback string) string {
	if value := os.Getenv(name); value != "" {
		return value
	}
	return fallback
}

func run(log *slog.Logger) error {
	backend, err := url.Parse(os.Getenv("PYTHON_BACKEND_URL"))
	if err != nil || backend.Hostname() == "" || (backend.Scheme != "http" && backend.Scheme != "https") ||
		backend.User != nil || backend.RawQuery != "" || backend.Fragment != "" || strings.Trim(backend.Path, "/") != "" {
		return errors.New("PYTHON_BACKEND_URL must be an HTTP(S) origin")
	}
	seconds, err := strconv.Atoi(env("PYTHON_TIMEOUT_SECONDS", "12"))
	if err != nil || seconds < 1 || seconds > 60 {
		return errors.New("PYTHON_TIMEOUT_SECONDS must be between 1 and 60")
	}
	client := &http.Client{
		Timeout:       time.Duration(seconds) * time.Second,
		CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse },
	}
	defer client.CloseIdleConnections()
	srv := &http.Server{
		Addr:              env("APP_LISTEN", "127.0.0.1:8080"),
		Handler:           gateway.New(strings.TrimRight(backend.String(), "/"), client, os.DirFS(env("FRONTEND_DIR", "../frontend/dist")), log),
		ReadHeaderTimeout: 5 * time.Second,
		ReadTimeout:       10 * time.Second,
		WriteTimeout:      time.Duration(seconds+5) * time.Second,
		IdleTimeout:       60 * time.Second,
	}
	ctx, cancel := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer cancel()
	done := make(chan error, 1)
	go func() {
		log.Info("server started", "address", srv.Addr)
		done <- srv.ListenAndServe()
	}()
	select {
	case err := <-done:
		return err
	case <-ctx.Done():
		ctx, cancel := context.WithTimeout(context.Background(), 10*time.Second)
		defer cancel()
		return srv.Shutdown(ctx)
	}
}

func main() {
	var level slog.Level
	configuredLevel := strings.ToUpper(env("LOG_LEVEL", "INFO"))
	if configuredLevel == "WARNING" {
		configuredLevel = "WARN"
	}
	if err := level.UnmarshalText([]byte(configuredLevel)); err != nil {
		slog.Error("invalid LOG_LEVEL", "error", err)
		os.Exit(1)
	}
	log := slog.New(slog.NewJSONHandler(os.Stdout, &slog.HandlerOptions{Level: level}))
	if err := run(log); err != nil && !errors.Is(err, http.ErrServerClosed) {
		log.Error("server stopped", "error", err)
		os.Exit(1)
	}
}
