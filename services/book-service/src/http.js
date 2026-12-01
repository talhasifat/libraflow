import { createHash, randomUUID, timingSafeEqual } from 'node:crypto'
import cors from 'cors'
import express from 'express'
import helmet from 'helmet'
import jwt from 'jsonwebtoken'
import pino from 'pino'
import { Counter, Gauge, Histogram, Registry } from 'prom-client'
import swagger from 'swagger-ui-express'
import { z } from 'zod'

export class ApiError extends Error {
  constructor(status, code, message) {
    super(message)
    Object.assign(this, { status, code })
  }
}

export const ok = (res, data, status = 200) => res.status(status).json({ success: true, data })
export const page = (res, data, total, { page, limit }) =>
  res.json({ success: true, data, pagination: { page, limit, total, total_pages: Math.ceil(total / limit) } })
export const pagination = {
  page: z.coerce.number().int().min(1).max(100000).default(1),
  limit: z.coerce.number().int().min(1).max(100).default(20),
}
const validId = z.uuid()
const digest = value => createHash('sha256').update(value).digest()

export function httpService(name, settings, check, paths) {
  const app = express()
  const logger = pino({ name, level: settings.logLevel })
  const metrics = new Registry()
  const options = { registers: [metrics], labelNames: ['method', 'route', 'status'] }
  const count = new Counter({ ...options, name: 'libraflow_http_requests_total', help: 'HTTP requests' })
  const duration = new Histogram({ ...options, name: 'libraflow_http_duration_seconds', help: 'HTTP request duration' })
  const errors = new Counter({ ...options, name: 'libraflow_http_errors_total', help: 'HTTP errors' })
  const dependency = new Counter({ registers: [metrics], name: 'libraflow_dependency_failures_total', help: 'Dependency failures' })
  const info = new Gauge({ registers: [metrics], labelNames: ['service'], name: 'libraflow_app_info', help: 'Application information' })
  info.set({ service: name }, 1)

  app.disable('x-powered-by')
  app.use((req, res, next) => {
    const started = performance.now()
    req.requestId = randomUUID()
    const incoming = validId.safeParse(req.get('x-correlation-id'))
    req.correlationId = incoming.success ? incoming.data : req.requestId
    res.set({ 'X-Request-ID': req.requestId, 'X-Correlation-ID': req.correlationId })
    res.on('finish', () => {
      const duration_ms = performance.now() - started
      const labels = { method: req.method, route: req.route?.path || 'unmatched', status: String(res.statusCode) }
      count.inc(labels)
      duration.observe(labels, duration_ms / 1000)
      if (res.statusCode >= 400) errors.inc(labels)
      logger.info({
        service: name, timestamp: new Date().toISOString(), request_id: req.requestId,
        correlation_id: req.correlationId, duration_ms, status_code: res.statusCode, route: labels.route,
      }, 'request completed')
    })
    next()
  })
  app.use(helmet())
  app.use(cors({
    origin: (origin, done) => done(null, Boolean(origin && settings.origins.includes(origin))),
    allowedHeaders: ['Content-Type', 'Authorization', 'X-Correlation-ID'],
    exposedHeaders: ['X-Request-ID', 'X-Correlation-ID'],
  }))
  app.use(express.json({ limit: '32kb' }))
  app.get('/health/live', (_req, res) => res.json({ status: 'live', service: name }))
  app.get('/health/ready', async (_req, res) => {
    let timer
    try {
      await Promise.race([check(), new Promise((_, reject) => { timer = setTimeout(reject, 3000) })])
      res.json({ status: 'ready', service: name, checks: { database: 'up' } })
    } catch {
      dependency.inc()
      res.status(503).json({ status: 'not_ready', service: name, checks: { database: 'down' } })
    } finally {
      clearTimeout(timer)
    }
  })
  app.get('/metrics', async (_req, res) => res.type(metrics.contentType).send(await metrics.metrics()))
  const spec = {
    openapi: '3.1.0', info: { title: 'LibraFlow ' + name, version: '1.0.0' }, paths,
    components: { securitySchemes: {
      bearer: { type: 'http', scheme: 'bearer', bearerFormat: 'JWT' },
      internal: { type: 'apiKey', in: 'header', name: 'X-Internal-Token' },
    } },
  }
  app.get('/openapi.json', (_req, res) => res.json(spec))
  app.use('/docs', swagger.serve, swagger.setup(spec))

  function authenticate(req, _res, next) {
    try {
      const authorization = req.get('authorization') || ''
      if (!authorization.startsWith('Bearer ')) throw new Error()
      const claims = jwt.verify(authorization.slice(7), settings.publicKey, {
        algorithms: ['RS256'], issuer: settings.issuer, audience: settings.audience,
      })
      if (!validId.safeParse(claims.sub).success || !['MEMBER', 'LIBRARIAN'].includes(claims.role) ||
          !Number.isInteger(claims.exp) || !Number.isInteger(claims.iat)) throw new Error()
      req.actor = { id: claims.sub, role: claims.role }
      next()
    } catch {
      next(new ApiError(401, 'UNAUTHENTICATED', 'Sign in to continue.'))
    }
  }
  function internal(req, _res, next) {
    if (!timingSafeEqual(digest(req.get('x-internal-token') || ''), digest(settings.internalToken))) {
      return next(new ApiError(401, 'INVALID_SERVICE_CREDENTIAL', 'Invalid service credential.'))
    }
    next()
  }
  function finish() {
    app.use((_req, _res, next) => next(new ApiError(404, 'NOT_FOUND', 'This endpoint was not found.')))
    app.use((error, req, res, next) => {
      if (res.headersSent) return next(error)
      if (error instanceof z.ZodError) error = new ApiError(422, 'VALIDATION_ERROR', error.issues[0].message)
      if (error.type === 'entity.parse.failed') error = new ApiError(400, 'INVALID_JSON', 'Send valid JSON.')
      if (error.type === 'entity.too.large') error = new ApiError(413, 'BODY_TOO_LARGE', 'The request body is too large.')
      if (['MongoServerSelectionError', 'MongooseServerSelectionError', 'MongoNetworkError', 'MongoNetworkTimeoutError', 'MongoOperationTimeoutError', 'MongoNotConnectedError'].includes(error.name)) {
        dependency.inc()
        error = new ApiError(503, 'DATABASE_UNAVAILABLE', 'The database is temporarily unavailable.')
      }
      if (!(error instanceof ApiError)) {
        logger.error({ service: name, request_id: req.requestId, correlation_id: req.correlationId, error_type: error.name }, 'unhandled request error')
        error = new ApiError(500, 'INTERNAL_ERROR', 'Something went wrong.')
      }
      res.status(error.status).json({ success: false, error: { code: error.code, message: error.message, request_id: req.requestId } })
    })
    return app
  }
  return { app, authenticate, internal, finish, logger }
}

export function serve(app, settings, logger, close) {
  const server = app.listen(settings.port, settings.host, () => logger.info({ port: settings.port }, 'listening'))
  let stopping = false
  function stop() {
    if (stopping) return
    stopping = true
    const timer = setTimeout(() => process.exit(1), 10000).unref()
    server.close(async () => {
      try {
        await close()
        clearTimeout(timer)
      } catch {
        process.exitCode = 1
      }
    })
  }
  process.once('SIGINT', stop)
  process.once('SIGTERM', stop)
  return server
}
