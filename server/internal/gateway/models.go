package gateway

import "time"

type sourceRow struct {
	ID           string  `json:"id"`
	Name         string  `json:"name"`
	URL          string  `json:"url"`
	Mode         string  `json:"mode"`
	Active       int     `json:"is_active"`
	Status       string  `json:"last_status"`
	Count        int     `json:"product_count"`
	LastParsedAt *string `json:"last_parsed_at"`
}

type source struct {
	ID           string  `json:"id"`
	Name         string  `json:"name"`
	URL          string  `json:"url"`
	Mode         string  `json:"mode"`
	Active       bool    `json:"isActive"`
	Status       string  `json:"status"`
	ProductCount int     `json:"productCount"`
	UpdatedAt    *string `json:"updatedAt"`
}

func adaptSource(row sourceRow) source {
	status := runStatus(row.Status)
	if row.Active == 0 {
		status = "disabled"
	}
	return source{row.ID, row.Name, row.URL, row.Mode, row.Active != 0, status, row.Count, utcPointer(row.LastParsedAt)}
}

type offerRow struct {
	ID              string  `json:"id"`
	ProductID       *string `json:"product_id"`
	SourceID        string  `json:"source_id"`
	SourceName      string  `json:"source_name"`
	Name            *string `json:"name"`
	Article         *string `json:"article"`
	Description     *string `json:"description"`
	Manufacturer    *string `json:"manufacturer"`
	URL             *string `json:"product_url"`
	Currency        *string `json:"currency"`
	Unit            *string `json:"price_unit"`
	Price           *string `json:"price"`
	PriceObservedAt *string `json:"price_observed_at"`
	Quantity        *string `json:"quantity"`
	Availability    *string `json:"availability_status"`
	CreatedAt       string  `json:"created_at"`
	LastSeenAt      string  `json:"last_seen_at"`
}

type observation struct {
	ObservedAt   string  `json:"observedAt"`
	Price        *string `json:"price"`
	Quantity     *string `json:"quantity"`
	Availability *string `json:"availability"`
	Currency     *string `json:"currency"`
	Unit         *string `json:"unit"`
}

type offer struct {
	ID              string        `json:"id"`
	ProductID       *string       `json:"productId"`
	SourceID        string        `json:"sourceId"`
	SourceName      string        `json:"sourceName"`
	Name            string        `json:"name"`
	Article         *string       `json:"article"`
	Description     *string       `json:"description"`
	Manufacturer    *string       `json:"manufacturer"`
	URL             *string       `json:"url"`
	Currency        *string       `json:"currency"`
	Unit            *string       `json:"unit"`
	CreatedAt       string        `json:"createdAt"`
	PriceObservedAt *string       `json:"priceObservedAt"`
	Current         observation   `json:"current"`
	History         []observation `json:"history"`
}

func adaptOffer(row offerRow) offer {
	name := "Без названия"
	if row.Name != nil && *row.Name != "" {
		name = *row.Name
	}
	return offer{
		ID: row.ID, ProductID: row.ProductID, SourceID: row.SourceID, SourceName: row.SourceName, Name: name,
		Article: row.Article, Description: row.Description, Manufacturer: row.Manufacturer, URL: row.URL,
		Currency: row.Currency, Unit: row.Unit, CreatedAt: utc(row.CreatedAt), PriceObservedAt: utcPointer(row.PriceObservedAt),
		Current: observation{utc(row.LastSeenAt), row.Price, row.Quantity, row.Availability, row.Currency, row.Unit},
		History: []observation{},
	}
}

type historyRow struct {
	ObservedAt   string  `json:"observed_at"`
	Price        *string `json:"price"`
	Quantity     *string `json:"quantity"`
	Availability *string `json:"availability_status"`
	Currency     *string `json:"currency"`
	Unit         *string `json:"price_unit"`
}

func adaptHistory(row historyRow) observation {
	return observation{utc(row.ObservedAt), row.Price, row.Quantity, row.Availability, row.Currency, row.Unit}
}

type runRow struct {
	ID           string  `json:"id"`
	SourceID     string  `json:"source_id"`
	SourceName   string  `json:"source_name"`
	TaskType     string  `json:"task_type"`
	StartedAt    string  `json:"started_at"`
	FinishedAt   *string `json:"finished_at"`
	Status       string  `json:"status"`
	Stage        string  `json:"stage"`
	Pages        int     `json:"pages_processed"`
	Count        int     `json:"products_found"`
	Created      int     `json:"products_created"`
	Updated      int     `json:"products_updated"`
	ErrorCount   int     `json:"errors_count"`
	ErrorMessage string  `json:"error_message"`
	Errors       []struct {
		Stage   string `json:"stage"`
		Message string `json:"message"`
	} `json:"errors"`
}

type run struct {
	ID              string   `json:"id"`
	SourceID        string   `json:"sourceId"`
	SourceName      string   `json:"sourceName"`
	TaskType        string   `json:"taskType"`
	StartedAt       string   `json:"startedAt"`
	FinishedAt      *string  `json:"finishedAt"`
	Status          string   `json:"status"`
	Stage           string   `json:"stage"`
	DurationSeconds *float64 `json:"durationSeconds"`
	Pages           int      `json:"pagesProcessed"`
	ProductCount    int      `json:"productCount"`
	Created         int      `json:"productsCreated"`
	Updated         int      `json:"productsUpdated"`
	ErrorCount      int      `json:"errorCount"`
	Message         *string  `json:"message"`
	Details         *string  `json:"details"`
}

func runStatus(status string) string {
	switch status {
	case "completed":
		return "success"
	case "failed":
		return "error"
	case "running", "partial", "cancelled":
		return status
	default:
		return "pending"
	}
}

func utc(value string) string {
	if parsed, err := time.Parse(time.RFC3339Nano, value); err == nil {
		return parsed.UTC().Format("2006-01-02T15:04:05.000000Z")
	}
	return value
}

func utcPointer(value *string) *string {
	if value == nil {
		return nil
	}
	result := utc(*value)
	return &result
}

func adaptRun(row runRow) run {
	result := run{ID: row.ID, SourceID: row.SourceID, SourceName: row.SourceName, TaskType: row.TaskType,
		StartedAt: utc(row.StartedAt), FinishedAt: utcPointer(row.FinishedAt), Status: runStatus(row.Status), Stage: row.Stage,
		Pages: row.Pages, ProductCount: row.Count, Created: row.Created, Updated: row.Updated, ErrorCount: row.ErrorCount}
	if row.FinishedAt != nil {
		start, startErr := time.Parse(time.RFC3339Nano, row.StartedAt)
		end, endErr := time.Parse(time.RFC3339Nano, *row.FinishedAt)
		if startErr == nil && endErr == nil && !end.Before(start) {
			duration := end.Sub(start).Seconds()
			result.DurationSeconds = &duration
		}
	}
	if row.ErrorMessage != "" {
		message := readableError(row.ErrorMessage)
		result.Message = &message
	}
	if len(row.Errors) > 0 {
		detail := ""
		for _, item := range row.Errors {
			if detail != "" {
				detail += " · "
			}
			detail += readableError(item.Message)
		}
		result.Details = &detail
	}
	return result
}
