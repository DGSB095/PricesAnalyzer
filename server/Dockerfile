FROM node:22-alpine AS frontend
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ .
RUN npm run build

FROM golang:1.27.4-bookworm AS gateway
WORKDIR /build
COPY server/ ./
RUN CGO_ENABLED=0 go build -trimpath -o /pricesanalyzer ./cmd/server

FROM scratch
COPY --from=gateway /etc/ssl/certs/ca-certificates.crt /etc/ssl/certs/
COPY --from=gateway /pricesanalyzer /pricesanalyzer
COPY --from=frontend /build/dist /web
USER 65532:65532
EXPOSE 8080
ENTRYPOINT ["/pricesanalyzer"]
