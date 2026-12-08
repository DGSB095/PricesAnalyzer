package gateway

import (
	"encoding/json"
	"io"
	"log/slog"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
	"testing/fstest"
)

func TestOfferPrecisionAndRouting(t *testing.T) {
	backend := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Method != "GET" || r.URL.RequestURI() != "/api/offers?limit=1" {
			t.Errorf("unexpected upstream route: %s %s", r.Method, r.URL)
		}
		io.WriteString(w, `[{"id":"offer-1","name":null,"price":"9007199254740993.125","quantity":null,"currency":"GBP","last_seen_at":"2026-01-02T03:04:05+03:00"}]`)
	}))
	defer backend.Close()
	assets := fstest.MapFS{"index.html": &fstest.MapFile{Data: []byte("<html>PricesAnalyzer</html>")}}
	handler := New(backend.URL, backend.Client(), assets, slog.New(slog.NewTextHandler(io.Discard, nil)))

	response := httptest.NewRecorder()
	handler.ServeHTTP(response, httptest.NewRequest("GET", "/api/offers?limit=1", nil))
	var offers []offer
	if err := json.Unmarshal(response.Body.Bytes(), &offers); err != nil || len(offers) != 1 {
		t.Fatalf("unreadable gateway response: %s", response.Body)
	}
	current := offers[0].Current
	if current.Price == nil || *current.Price != "9007199254740993.125" || current.Quantity != nil ||
		current.ObservedAt != "2026-01-02T00:04:05.000000Z" {
		t.Fatalf("offer lost precision or null: %+v", current)
	}

	for _, test := range []struct {
		path   string
		status int
	}{
		{"/api/offers?limit=0", 422}, {"/api/components", 404}, {"/api/offers/a%2Fb", 422},
		{"/products/offer-1", 200}, {"/assets/missing.js", 404},
	} {
		response = httptest.NewRecorder()
		handler.ServeHTTP(response, httptest.NewRequest("GET", test.path, nil))
		if response.Code != test.status {
			t.Errorf("%s: got %d, want %d", test.path, response.Code, test.status)
		}
	}
}

func TestUnavailableUpstreamAndInvalidBody(t *testing.T) {
	backend := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
		w.WriteHeader(500)
		io.WriteString(w, `{"stack":"internal secret"}`)
	}))
	defer backend.Close()
	handler := New(backend.URL, backend.Client(), fstest.MapFS{}, slog.New(slog.NewTextHandler(io.Discard, nil)))
	for _, test := range []struct {
		method, path, body string
		status             int
	}{
		{"GET", "/api/offers", "", 502},
		{"GET", "/api/health", "", 200},
		{"POST", "/api/sources", `{"name":"Book","url":"file:///internal"}`, 422},
		{"POST", "/api/watchlist", `{"offer_id":"o1","product_id":"p1"}`, 422},
	} {
		req := httptest.NewRequest(test.method, test.path, strings.NewReader(test.body))
		req.Header.Set("Content-Type", "application/json")
		response := httptest.NewRecorder()
		handler.ServeHTTP(response, req)
		if response.Code != test.status || strings.Contains(response.Body.String(), "secret") {
			t.Errorf("%v: %d %s", test, response.Code, response.Body)
		}
	}
}
