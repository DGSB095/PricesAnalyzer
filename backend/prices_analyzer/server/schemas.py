from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class Card(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = None
    price: str | None = None
    currency: str | None = None
    article: str | None = None
    description: str | None = None
    quantity: str | None = None
    availability_status: str | None = None
    price_unit: str | None = None
    minimum_order_quantity: str | None = None
    manufacturer: str | None = None
    old_price: str | None = None
    discount_percent: str | None = None
    delivery_cost: str | None = None
    image_url: str | None = None
    card_bbox: tuple[float, float, float, float] | None = None
    confidence: float | None = Field(None, ge=0, le=1)

    @field_validator("card_bbox")
    @classmethod
    def valid_bbox(cls, value):
        if value is not None and not (
            0 <= value[0] < value[2] <= 1 and 0 <= value[1] < value[3] <= 1
        ):
            raise ValueError("Bounding box must be normalized x1,y1,x2,y2 in [0,1]")
        return value


class Recognition(BaseModel):
    model_config = ConfigDict(extra="forbid")
    blocked: bool = False
    products: list[Card] = Field(default_factory=list, max_length=100)


class SourceInput(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    url: str = Field(max_length=2048)
    is_active: bool = True
    mode: Literal["basic", "extended"] = "extended"

    @field_validator("name")
    @classmethod
    def clean_name(cls, value):
        if not value.strip():
            raise ValueError("Name must not be blank")
        return value.strip()


class WatchInput(BaseModel):
    product_id: str | None = None
    offer_id: str | None = None
    target_price: Decimal | None = Field(None, ge=0, max_digits=28, decimal_places=8)
    target_currency: str | None = Field(None, pattern=r"^[A-Z]{3}$")
    monitoring_interval: int = Field(86400, ge=60, le=31536000)
    is_active: bool = True

    @model_validator(mode="after")
    def check_target(self):
        if bool(self.offer_id) == bool(self.product_id):
            raise ValueError("Specify exactly one offer_id or product_id")
        if self.target_price is not None and self.target_currency is None:
            raise ValueError("target_currency is required for target_price")
        return self


class SearchInput(BaseModel):
    name: str = Field(min_length=1, max_length=250)
    article: str | None = Field(None, max_length=120)
    manufacturer: str | None = Field(None, max_length=150)
    description: str | None = Field(None, max_length=500)
    source_ids: list[str] = Field(min_length=1, max_length=10)
    scan_if_empty: bool = False

    @field_validator("name")
    @classmethod
    def clean_search_name(cls, value):
        if not value.strip():
            raise ValueError("Search name must not be blank")
        return value.strip()


class SearchMatch(BaseModel):
    offer_id: str
    relevance: float
    reasons: list[str]
    offer: dict


class SearchResult(BaseModel):
    id: str
    created_at: str
    status: Literal["pending", "completed", "partial", "failed"]
    query: SearchInput
    results: list[SearchMatch]
    runs: list[dict]
    submission_errors: dict[str, str]


class PricePoint(BaseModel):
    date: str
    price: str


class ForecastMetrics(BaseModel):
    mae: float
    mse: float
    rmse: float
    mape: float | None
    smape: float
    test_observations: int
    training_observations: int
    horizon: int
    test_dates: list[str]


class MethodForecast(BaseModel):
    method: str
    parameters: dict
    observations_used: int
    generated_at: str
    horizon: int
    metrics: ForecastMetrics | None
    limitations: list[str]
    forecast: list[PricePoint]


class ForecastResult(BaseModel):
    offer_id: str
    generated_at: str
    observations_used: int
    history_days: int
    history_ended_at: str | None
    currency: str | None
    price_unit: str | None
    algorithm_version: str
    horizon: int
    history: list[PricePoint]
    available_methods: list[str]
    unavailable_methods: dict[str, str]
    forecast: list[PricePoint]
    forecasts: list[MethodForecast]
    metrics: dict[str, ForecastMetrics] | None
    warnings: list[str]
    method: str | None = None
    message: str | None = None
    selection_reason: str | None = None


class SourceResponse(BaseModel):
    id: str
    name: str
    url: str
    domain: str
    parser_type: str
    mode: str
    is_active: int
    created_at: str
    updated_at: str
    last_parsed_at: str | None
    product_count: int | None = None
    last_status: str | None = None


class ObservationResponse(BaseModel):
    id: str
    offer_id: str
    parsing_run_id: str | None
    observed_at: str
    price: str | None
    currency: str | None
    quantity: str | None
    availability_status: str | None
    price_unit: str | None
    minimum_order_quantity: str | None
    old_price: str | None
    discount_percent: str | None
    delivery_cost: str | None
    raw_price: str | None
    price_kind: str
    provenance: str


class RunResponse(BaseModel):
    id: str
    source_id: str
    status: Literal["pending", "running", "completed", "partial", "failed", "cancelled"]
    started_at: str
    finished_at: str | None
    pages_processed: int
    products_found: int
    products_created: int
    products_updated: int
    errors_count: int
    error_message: str | None
    errors: list[dict] | None = None
    source_name: str | None = None
    task_type: str | None = None
    stage: str | None = None
