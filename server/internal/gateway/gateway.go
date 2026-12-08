package gateway

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"io/fs"
	"log/slog"
	"mime"
	"net"
	"net/http"
	"net/url"
	"path"
	"regexp"
	"strconv"
	"strings"
	"time"
	"unicode/utf8"
)

type gateway struct {
	origin string
	client *http.Client
	log    *slog.Logger
}

type failure struct {
	Status  int
	Code    string
	Message string
}

func (f *failure) Error() string { return f.Message }

type route struct {
	pattern string
	adapt   func([]byte) (any, error)
	body    string
}

func New(origin string, client *http.Client, assets fs.FS, log *slog.Logger) http.Handler {
	g := &gateway{origin, client, log}
	api := http.NewServeMux()
	for _, spec := range []route{
		{"GET /api/sources", arrayAdapter(adaptSource), ""},
		{"GET /api/sources/{id}", oneAdapter(adaptSource), ""},
		{"POST /api/sources", oneAdapter(adaptSource), "source"},
		{"PATCH /api/sources/{id}", oneAdapter(adaptSource), "source"},
		{"DELETE /api/sources/{id}", nil, ""},
		{"POST /api/sources/{id}/runs", oneAdapter(adaptRun), ""},
		{"GET /api/runs", arrayAdapter(adaptRun), ""},
		{"GET /api/runs/{id}", oneAdapter(adaptRun), ""},
		{"GET /api/products", nil, ""},
		{"GET /api/products/{id}", nil, ""},
		{"GET /api/products/{id}/comparison", nil, ""},
		{"GET /api/products/{id}/candidates", nil, ""},
		{"GET /api/offers", arrayAdapter(adaptOffer), ""},
		{"GET /api/offers/{id}", oneAdapter(adaptOffer), ""},
		{"GET /api/offers/{id}/history", arrayAdapter(adaptHistory), ""},
		{"GET /api/offers/{id}/analytics", nil, ""},
		{"GET /api/offers/{id}/forecast", nil, ""},
		{"GET /api/offers/{id}/recommendations", nil, ""},
		{"PATCH /api/offers/{id}/product", oneAdapter(adaptOffer), "link"},
		{"GET /api/watchlist", sanitizeJobData, ""},
		{"POST /api/watchlist", sanitizeJobData, "watch"},
		{"PUT /api/watchlist/{id}", sanitizeJobData, "watch"},
		{"DELETE /api/watchlist/{id}", nil, ""},
		{"POST /api/watchlist/{id}/check", sanitizeJobData, ""},
		{"GET /api/watchlist/{id}/history", sanitizeJobData, ""},
		{"POST /api/monitoring/check", nil, ""},
		{"POST /api/searches", sanitizeJobData, "search"},
		{"GET /api/searches/{id}", sanitizeJobData, ""},
	} {
		api.HandleFunc(spec.pattern, g.forward(spec))
	}
	api.HandleFunc("GET /api/health", g.health)
	api.HandleFunc("GET /api/overview", g.overview)
	root := http.NewServeMux()
	root.HandleFunc("/api", func(w http.ResponseWriter, r *http.Request) {
		writeError(w, &failure{404, "not_found", "Маршрут API не найден."})
	})
	root.HandleFunc("/api/", func(w http.ResponseWriter, r *http.Request) {
		if r.Method != http.MethodGet && r.Method != http.MethodHead && r.Header.Get("Sec-Fetch-Site") == "cross-site" {
			writeError(w, &failure{403, "cross_site", "Операция доступна только из приложения."})
			return
		}
		_, pattern := api.Handler(r)
		if pattern == "" {
			writeError(w, &failure{404, "not_found", "Маршрут API не найден."})
			return
		}
		api.ServeHTTP(w, r)
	})
	root.Handle("/", spa(assets))
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		started := time.Now()
		w.Header().Set("X-Content-Type-Options", "nosniff")
		recorder := &statusWriter{ResponseWriter: w, status: 200}
		root.ServeHTTP(recorder, r)
		log.Info("request", "method", r.Method, "path", r.URL.Path, "status", recorder.status, "duration_ms", time.Since(started).Milliseconds())
	})
}

type statusWriter struct {
	http.ResponseWriter
	status int
}

func (w *statusWriter) WriteHeader(status int) {
	w.status = status
	w.ResponseWriter.WriteHeader(status)
}

func spa(assets fs.FS) http.Handler {
	files := http.FileServer(http.FS(assets))
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Method != http.MethodGet && r.Method != http.MethodHead {
			http.Error(w, "Метод не поддерживается", http.StatusMethodNotAllowed)
			return
		}
		filename := strings.TrimPrefix(path.Clean(r.URL.Path), "/")
		if info, err := fs.Stat(assets, filename); err == nil && !info.IsDir() {
			if strings.HasPrefix(filename, "assets/") {
				w.Header().Set("Cache-Control", "public, max-age=31536000, immutable")
			}
			files.ServeHTTP(w, r)
			return
		}
		if strings.HasPrefix(filename, "assets/") || path.Ext(filename) != "" {
			http.NotFound(w, r)
			return
		}
		index, err := fs.ReadFile(assets, "index.html")
		if err != nil {
			http.Error(w, "Интерфейс ещё не собран.", http.StatusServiceUnavailable)
			return
		}
		w.Header().Set("Cache-Control", "no-cache")
		http.ServeContent(w, r, "index.html", time.Time{}, bytes.NewReader(index))
	})
}

func respond(w http.ResponseWriter, status int, value any) {
	w.Header().Set("Content-Type", "application/json; charset=utf-8")
	w.Header().Set("Cache-Control", "no-store")
	w.WriteHeader(status)
	if status != http.StatusNoContent {
		_ = json.NewEncoder(w).Encode(value)
	}
}

func writeError(w http.ResponseWriter, f *failure) {
	respond(w, f.Status, map[string]string{"code": f.Code, "detail": f.Message})
}

func (g *gateway) problem(w http.ResponseWriter, err error) {
	var f *failure
	if errors.As(err, &f) {
		writeError(w, f)
		return
	}
	g.log.Warn("upstream request failed", "error", err)
	var networkError net.Error
	if errors.As(err, &networkError) && networkError.Timeout() {
		writeError(w, &failure{http.StatusGatewayTimeout, "upstream_timeout", "Внутренний сервис не ответил вовремя."})
		return
	}
	writeError(w, &failure{http.StatusBadGateway, "upstream_unavailable", "Внутренний сервис недоступен. Повторите позже."})
}

func readableError(message string) string {
	value := strings.ToLower(message)
	switch {
	case strings.Contains(value, "robots"):
		return "Правила robots.txt ограничивают сбор."
	case strings.Contains(value, "not allowed"), strings.Contains(value, "allowlist"), strings.Contains(value, "allowed_hosts"):
		return "Адрес или перенаправление не входит в список разрешённых."
	case strings.Contains(value, "redirect blocked"):
		return "Сайт перенаправляет запрос. Укажите его конечный разрешённый адрес."
	case strings.Contains(value, "private or non-public"):
		return "Сайт разрешается в непубличный сетевой адрес."
	case strings.Contains(value, "access restriction"), strings.Contains(value, "captcha"), strings.Contains(value, "page unavailable"):
		return "Сайт недоступен или ограничивает доступ."
	case strings.Contains(value, "ollama"):
		return "Ollama или выбранная модель недоступна. Проверьте раздел настроек."
	case strings.Contains(value, "structured json"):
		return "Модель вернула некорректный ответ."
	case strings.Contains(value, "no identifiable"):
		return "На страницах не найдены распознаваемые предложения."
	case strings.Contains(value, "application stopped"):
		return "Приложение было остановлено до завершения задания."
	case strings.Contains(value, "already running"), strings.Contains(value, "during parsing"):
		return "Дождитесь завершения активного задания."
	case strings.Contains(value, "disabled"), strings.Contains(value, "inactive"):
		return "Источник отключён."
	case strings.Contains(value, "timeout"):
		return "Время обработки истекло."
	default:
		return "Сервис не смог выполнить операцию. Проверьте параметры или журнал приложения."
	}
}

func (g *gateway) call(ctx context.Context, method, target string, body []byte) (int, []byte, error) {
	req, err := http.NewRequestWithContext(ctx, method, g.origin+target, bytes.NewReader(body))
	if err != nil {
		return 0, nil, err
	}
	req.Header.Set("Accept", "application/json")
	if len(body) != 0 {
		req.Header.Set("Content-Type", "application/json")
	}
	res, err := g.client.Do(req)
	if err != nil {
		return 0, nil, err
	}
	defer res.Body.Close()
	if res.StatusCode == http.StatusNoContent {
		return res.StatusCode, nil, nil
	}
	const limit = 32 << 20
	content, err := io.ReadAll(io.LimitReader(res.Body, limit+1))
	if err != nil {
		return 0, nil, err
	}
	if len(content) > limit {
		return 0, nil, errors.New("upstream response too large")
	}
	if res.StatusCode >= 400 && res.StatusCode < 500 {
		var detail struct {
			Detail string `json:"detail"`
		}
		_ = json.Unmarshal(content, &detail)
		messages := map[int]string{
			404: "Запись не найдена.",
			409: "Такая запись уже существует или задание уже выполняется.",
		}
		message := messages[res.StatusCode]
		if message == "" {
			message = readableError(detail.Detail)
		}
		return 0, nil, &failure{res.StatusCode, "request_rejected", message}
	}
	if res.StatusCode >= 300 || !json.Valid(content) {
		return 0, nil, fmt.Errorf("upstream HTTP %d or invalid JSON", res.StatusCode)
	}
	return res.StatusCode, content, nil
}

func oneAdapter[T, U any](adapt func(T) U) func([]byte) (any, error) {
	return func(raw []byte) (any, error) {
		var value T
		if err := json.Unmarshal(raw, &value); err != nil {
			return nil, err
		}
		return adapt(value), nil
	}
}

func arrayAdapter[T, U any](adapt func(T) U) func([]byte) (any, error) {
	return func(raw []byte) (any, error) {
		var values []T
		if err := json.Unmarshal(raw, &values); err != nil {
			return nil, err
		}
		result := make([]U, 0, len(values))
		for _, value := range values {
			result = append(result, adapt(value))
		}
		return result, nil
	}
}

func sanitizeJobData(raw []byte) (any, error) {
	decoder := json.NewDecoder(bytes.NewReader(raw))
	decoder.UseNumber()
	var value any
	if err := decoder.Decode(&value); err != nil {
		return nil, err
	}
	sanitizeErrors(value)
	return value, nil
}

func sanitizeErrors(value any) {
	switch entry := value.(type) {
	case []any:
		for _, element := range entry {
			sanitizeErrors(element)
		}
	case map[string]any:
		for key, element := range entry {
			switch key {
			case "error", "last_error", "error_message":
				if message, ok := element.(string); ok {
					entry[key] = readableError(message)
				}
			case "submission_errors":
				if failures, ok := element.(map[string]any); ok {
					for id, message := range failures {
						if message, ok := message.(string); ok {
							failures[id] = readableError(message)
						}
					}
				}
			case "runs":
				sanitizeErrors(element)
			}
		}
	}
}

var identifier = regexp.MustCompile(`^[a-zA-Z0-9_-]{1,160}$`)

func queryOK(values url.Values) bool {
	for _, key := range []string{"limit", "offset", "horizon", "window"} {
		if !values.Has(key) {
			continue
		}
		n, err := strconv.Atoi(values.Get(key))
		if err != nil || n < 0 || (key == "limit" && (n < 1 || n > 1000)) ||
			(key == "horizon" && n != 7 && n != 14 && n != 30) || (key == "window" && (n < 1 || n > 30)) {
			return false
		}
	}
	return true
}

func validatedBody(w http.ResponseWriter, r *http.Request, kind string) ([]byte, error) {
	if kind == "" {
		return nil, nil
	}
	bad := &failure{422, "invalid_input", "Проверьте заполнение полей."}
	contentType, _, _ := mime.ParseMediaType(r.Header.Get("Content-Type"))
	if contentType != "application/json" {
		return nil, &failure{415, "invalid_content_type", "Ожидается тело запроса в JSON."}
	}
	body, err := io.ReadAll(http.MaxBytesReader(w, r.Body, 32<<10))
	if err != nil {
		return nil, bad
	}
	var obj map[string]json.RawMessage
	if json.Unmarshal(body, &obj) != nil || obj == nil {
		return nil, bad
	}
	switch kind {
	case "source":
		var input struct {
			Name   string `json:"name"`
			URL    string `json:"url"`
			Mode   string `json:"mode"`
			Active *bool  `json:"isActive"`
		}
		if json.Unmarshal(body, &input) != nil {
			return nil, bad
		}
		input.Name = strings.TrimSpace(input.Name)
		u, e := url.Parse(input.URL)
		if e != nil || (u.Scheme != "http" && u.Scheme != "https") || u.Hostname() == "" || u.User != nil ||
			len(input.URL) > 2048 || input.Name == "" || utf8.RuneCountInString(input.Name) > 120 ||
			(input.Mode != "" && input.Mode != "basic" && input.Mode != "extended") {
			return nil, bad
		}
		if input.Mode == "" {
			input.Mode = "extended"
		}
		return json.Marshal(map[string]any{"name": input.Name, "url": input.URL, "mode": input.Mode, "is_active": input.Active == nil || *input.Active})
	case "watch":
		var input struct {
			Offer    *string `json:"offer_id"`
			Product  *string `json:"product_id"`
			Interval *int    `json:"monitoring_interval"`
		}
		if json.Unmarshal(body, &input) != nil || (input.Offer == nil) == (input.Product == nil) ||
			(input.Offer != nil && !identifier.MatchString(*input.Offer)) || (input.Product != nil && !identifier.MatchString(*input.Product)) ||
			(input.Interval != nil && (*input.Interval < 60 || *input.Interval > 31536000)) {
			return nil, bad
		}
	case "search":
		var input struct {
			Name    string   `json:"name"`
			Sources []string `json:"source_ids"`
		}
		if json.Unmarshal(body, &input) != nil || strings.TrimSpace(input.Name) == "" || len(input.Sources) < 1 || len(input.Sources) > 10 {
			return nil, bad
		}
		for _, id := range input.Sources {
			if !identifier.MatchString(id) {
				return nil, bad
			}
		}
	case "link":
		var input struct {
			Product string `json:"product_id"`
		}
		if json.Unmarshal(body, &input) != nil || !identifier.MatchString(input.Product) {
			return nil, bad
		}
	}
	return body, nil
}

func (g *gateway) forward(spec route) http.HandlerFunc {
	return func(w http.ResponseWriter, r *http.Request) {
		query, err := url.ParseQuery(r.URL.RawQuery)
		if err != nil || !queryOK(query) || (r.PathValue("id") != "" && !identifier.MatchString(r.PathValue("id"))) {
			writeError(w, &failure{422, "invalid_input", "Некорректные параметры запроса."})
			return
		}
		body, err := validatedBody(w, r, spec.body)
		if err != nil {
			g.problem(w, err)
			return
		}
		method := r.Method
		if method == http.MethodHead {
			method = http.MethodGet
		}
		status, raw, err := g.call(r.Context(), method, r.URL.RequestURI(), body)
		if err != nil {
			g.problem(w, err)
			return
		}
		var result any = json.RawMessage(raw)
		if spec.adapt != nil && status != http.StatusNoContent {
			result, err = spec.adapt(raw)
		}
		if err != nil {
			g.problem(w, err)
			return
		}
		respond(w, status, result)
	}
}

type componentState struct {
	Go               bool     `json:"go"`
	Python           bool     `json:"python"`
	SQLite           bool     `json:"sqlite"`
	Chromium         bool     `json:"chromium"`
	Ollama           bool     `json:"ollama"`
	Qwen             bool     `json:"qwen"`
	Worker           bool     `json:"worker"`
	Scheduler        bool     `json:"scheduler"`
	SchedulerEnabled bool     `json:"schedulerEnabled"`
	Model            string   `json:"model"`
	Demo             bool     `json:"demo"`
	AllowedHosts     []string `json:"allowedHosts"`
	MaxPages         int      `json:"maxPages"`
	MaxProducts      int      `json:"maxProducts"`
}

func (g *gateway) health(w http.ResponseWriter, r *http.Request) {
	result := componentState{Go: true}
	_, raw, err := g.call(r.Context(), "GET", "/api/components", nil)
	if err == nil && json.Unmarshal(raw, &result) == nil {
		result.Go = true
		result.Python = true
	}
	respond(w, 200, result)
}

type overviewData struct {
	Sources       int             `json:"sources_total"`
	ActiveSources int             `json:"sources"`
	Products      int             `json:"products"`
	Offers        int             `json:"offers"`
	Watches       int             `json:"watches"`
	LastUpdated   *string         `json:"last_updated_at"`
	Recent        []offerRow      `json:"recent_offers"`
	PriceChanges  json.RawMessage `json:"price_changes"`
	Demo          bool            `json:"demo"`
}

func (g *gateway) overview(w http.ResponseWriter, r *http.Request) {
	// The independent SQLite reads can complete concurrently.
	type reply struct {
		data []byte
		err  error
	}
	latest := make(chan reply, 1)
	go func() {
		_, data, err := g.call(r.Context(), "GET", "/api/runs?limit=5", nil)
		latest <- reply{data, err}
	}()
	_, raw, err := g.call(r.Context(), "GET", "/api/overview", nil)
	if err != nil {
		g.problem(w, err)
		return
	}
	var data overviewData
	if err = json.Unmarshal(raw, &data); err != nil {
		g.problem(w, err)
		return
	}
	runsReply := <-latest
	if runsReply.err != nil {
		g.problem(w, runsReply.err)
		return
	}
	runs, err := arrayAdapter(adaptRun)(runsReply.data)
	if err != nil {
		g.problem(w, err)
		return
	}
	recent := make([]offer, 0, len(data.Recent))
	for _, row := range data.Recent {
		recent = append(recent, adaptOffer(row))
	}
	respond(w, 200, map[string]any{
		"sources": data.Sources, "activeSources": data.ActiveSources, "products": data.Products, "offers": data.Offers,
		"watches": data.Watches, "updatedAt": utcPointer(data.LastUpdated), "recentOffers": recent,
		"recentRuns": runs, "priceChanges": data.PriceChanges, "demo": data.Demo,
	})
}
