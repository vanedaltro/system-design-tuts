FROM golang:1.24-alpine AS build
WORKDIR /src
COPY go.mod go.sum ./
RUN go mod download
COPY main.go .
RUN CGO_ENABLED=0 go build -buildvcs=false -trimpath -o /seats .
FROM alpine:3.22
COPY --from=build /seats /usr/local/bin/seats
ARG LAB_RELEASE=local
ENV LAB_RELEASE=$LAB_RELEASE
USER 65532:65532
EXPOSE 8080
ENTRYPOINT ["/usr/local/bin/seats"]
