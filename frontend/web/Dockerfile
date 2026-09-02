# syntax=docker/dockerfile:1.7
FROM node:24-bookworm-slim AS dependencies

ENV PNPM_HOME=/pnpm
ENV PATH="$PNPM_HOME:$PATH"
RUN corepack enable && corepack prepare pnpm@11.19.0 --activate

WORKDIR /app
COPY package.json pnpm-lock.yaml pnpm-workspace.yaml ./
RUN --mount=type=cache,id=pnpm,target=/pnpm/store \
    pnpm install --frozen-lockfile

FROM dependencies AS build
ARG NEXT_PUBLIC_API_URL=http://127.0.0.1:8000
ENV NEXT_PUBLIC_API_URL=$NEXT_PUBLIC_API_URL
COPY . .
RUN pnpm build

FROM node:24-bookworm-slim AS runtime

ENV NODE_ENV=production \
    PNPM_HOME=/pnpm \
    PATH="/pnpm:$PATH" \
    WRANGLER_WRITE_LOGS=false \
    MINIFLARE_REGISTRY_PATH=/tmp/wrangler-registry

RUN corepack enable \
    && corepack prepare pnpm@11.19.0 --activate \
    && useradd --create-home --uid 10001 medimatch

WORKDIR /app
COPY --from=build --chown=medimatch:medimatch /app/package.json /app/pnpm-lock.yaml /app/pnpm-workspace.yaml ./
COPY --from=build --chown=medimatch:medimatch /app/node_modules ./node_modules
COPY --from=build --chown=medimatch:medimatch /app/dist ./dist

USER medimatch
EXPOSE 3000

CMD ["pnpm", "start", "--ip", "0.0.0.0", "--port", "3000", "--persist-to", "/tmp/wrangler-state", "--show-interactive-dev-session", "false", "--log-level", "warn"]
