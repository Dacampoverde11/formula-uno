# --- Etapa 1: compilación ---------------------------------------------------
FROM rust:1-slim-bookworm AS builder
WORKDIR /app

# Cachear dependencias: primero solo el manifiesto con fuentes vacíos.
COPY Cargo.toml Cargo.lock* ./
RUN mkdir src && echo "fn main() {}" > src/main.rs && touch src/lib.rs \
    && cargo build --release && rm -rf src

COPY src ./src
COPY migrations ./migrations
# Tocar los fuentes para que cargo recompile el crate (no las dependencias).
# Los tests de negocio corren aquí: si una regla se rompe, la imagen no se construye.
RUN touch src/main.rs src/lib.rs && cargo test --release && cargo build --release

# --- Etapa 2: imagen mínima de ejecución ------------------------------------
FROM debian:bookworm-slim
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --system --uid 10001 appuser
COPY --from=builder /app/target/release/formula_uno_backend /usr/local/bin/formula_uno_backend
USER appuser
EXPOSE 8080
CMD ["formula_uno_backend"]
