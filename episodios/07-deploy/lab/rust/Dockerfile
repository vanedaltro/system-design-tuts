FROM rust:1.88-bookworm AS build
WORKDIR /src
COPY Cargo.toml Cargo.lock ./
COPY src ./src
RUN cargo build --release --locked
FROM debian:bookworm-slim
COPY --from=build /src/target/release/seats /usr/local/bin/seats
ARG LAB_RELEASE=local
ENV LAB_RELEASE=$LAB_RELEASE
USER 65532:65532
EXPOSE 8080
ENTRYPOINT ["/usr/local/bin/seats"]
