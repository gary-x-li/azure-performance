FROM mcr.microsoft.com/oss/go/microsoft/golang:1.24-bookworm AS build
WORKDIR /src
COPY main.go .
RUN CGO_ENABLED=0 GOOS=linux go build -ldflags="-s -w" -o /health-probe main.go

FROM scratch
COPY --from=build /health-probe /health-probe
EXPOSE 8080
ENTRYPOINT ["/health-probe"]
