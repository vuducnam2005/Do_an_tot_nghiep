FROM node:24-alpine AS deps

WORKDIR /app
COPY apps/web/package.json apps/web/package-lock.json ./
RUN npm ci

FROM node:24-alpine AS builder

WORKDIR /app
COPY --from=deps /app/node_modules ./node_modules
COPY apps/web ./
ENV NEXT_TELEMETRY_DISABLED=1
ARG API_INTERNAL_BASE_URL=http://127.0.0.1:8000
ENV API_INTERNAL_BASE_URL=${API_INTERNAL_BASE_URL}
RUN npm run build

FROM node:24-alpine AS runtime

WORKDIR /app
ENV NODE_ENV=production \
    NEXT_TELEMETRY_DISABLED=1 \
    HOSTNAME=0.0.0.0 \
    PORT=3000

RUN addgroup -S appgrp && adduser -S appusr -G appgrp
COPY --from=builder --chown=appusr:appgrp /app/package.json ./package.json
COPY --from=builder --chown=appusr:appgrp /app/package-lock.json ./package-lock.json
COPY --from=builder --chown=appusr:appgrp /app/next.config.ts ./next.config.ts
COPY --from=builder --chown=appusr:appgrp /app/node_modules ./node_modules
COPY --from=builder --chown=appusr:appgrp /app/.next ./.next
COPY --from=builder --chown=appusr:appgrp /app/public ./public

USER appusr
EXPOSE 3000

HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=3 \
  CMD node -e "fetch('http://127.0.0.1:3000/health').then((r) => process.exit(r.status === 200 ? 0 : 1)).catch(() => process.exit(1))"

CMD ["./node_modules/.bin/next", "start", "-H", "0.0.0.0", "-p", "3000"]
