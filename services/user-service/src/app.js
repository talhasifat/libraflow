import bcrypt from 'bcrypt'
import jwt from 'jsonwebtoken'
import { rateLimit } from 'express-rate-limit'
import { ApiError, httpService, ok, page } from './http.js'
import { paths } from './openapi.js'
import * as schema from './schemas.js'

export const publicUser = {
  id: true, full_name: true, email: true, role: true, is_active: true, created_at: true, updated_at: true,
}
export const passwordCost = 12
const fallbackHash = bcrypt.hash('libraflow-password-timing-placeholder', passwordCost)

export function createApp(db, settings) {
  const check = () => db.user.findFirst({ select: { id: true } })
  const { app, authenticate, internal, finish, logger } = httpService('user-service', settings, check, paths)
  const prefix = '/api/v1'
  const sign = user => jwt.sign({ role: user.role }, settings.privateKey, {
    algorithm: 'RS256', subject: user.id, issuer: settings.issuer, audience: settings.audience,
    expiresIn: settings.tokenMinutes * 60,
  })
  const session = user => ({ user, access_token: sign(user), expires_in: settings.tokenMinutes * 60 })
  const rateLimiter = (limit, message) => rateLimit({
    windowMs: 15 * 60 * 1000, limit, standardHeaders: 'draft-8', legacyHeaders: false,
    handler: (_req, _res, next) => next(new ApiError(429, 'RATE_LIMITED', message)),
  })
  async function active(req, _res, next) {
    const user = await db.user.findUnique({ where: { id: req.actor.id }, select: publicUser })
    if (!user?.is_active || user.role !== req.actor.role) throw new ApiError(403, 'ACCOUNT_INACTIVE', 'This account cannot access the library.')
    req.user = user
    next()
  }
  function librarian(req, _res, next) {
    if (req.user.role !== 'LIBRARIAN') throw new ApiError(403, 'FORBIDDEN', 'Librarian access is required.')
    next()
  }
  const admin = [authenticate, active, librarian]

  app.post(prefix + '/auth/register', rateLimiter(15, 'Try registering again in a few minutes.'), async (req, res) => {
    const { full_name, email, password } = schema.register.parse(req.body)
    const password_hash = await bcrypt.hash(password, passwordCost)
    try {
      const user = await db.user.create({ data: { full_name, email, password_hash, role: 'MEMBER' }, select: publicUser })
      ok(res, session(user), 201)
    } catch (error) {
      if (error.code === 'P2002') throw new ApiError(409, 'EMAIL_EXISTS', 'This email is already registered.')
      throw error
    }
  })
  app.post(prefix + '/auth/login', rateLimiter(20, 'Too many sign-in attempts. Try again in a few minutes.'), async (req, res) => {
    const { email, password } = schema.login.parse(req.body)
    const record = await db.user.findUnique({ where: { email } })
    const matches = await bcrypt.compare(password, record?.password_hash || await fallbackHash)
    if (!record || !matches) throw new ApiError(401, 'INVALID_CREDENTIALS', 'The email or password is incorrect.')
    if (!record.is_active) throw new ApiError(403, 'ACCOUNT_INACTIVE', 'This account is inactive. Contact the library.')
    const { password_hash, ...user } = record
    ok(res, session(user))
  })
  app.get(prefix + '/users/me', authenticate, active, (req, res) => ok(res, req.user))
  app.patch(prefix + '/users/me', authenticate, active, async (req, res) => {
    const data = schema.profile.parse(req.body)
    ok(res, await db.user.update({ where: { id: req.user.id }, data, select: publicUser }))
  })
  app.get(prefix + '/users', ...admin, async (req, res) => {
    const query = schema.list.parse(req.query)
    const where = { role: 'MEMBER' }
    if (query.is_active) where.is_active = query.is_active === 'true'
    if (query.search) where.OR = ['full_name', 'email'].map(field => ({ [field]: { contains: query.search, mode: 'insensitive' } }))
    const [users, total] = await Promise.all([
      db.user.findMany({ where, select: publicUser, skip: (query.page - 1) * query.limit, take: query.limit, orderBy: [{ created_at: 'desc' }, { id: 'asc' }] }),
      db.user.count({ where }),
    ])
    page(res, users, total, query)
  })
  app.get(prefix + '/users/:id', ...admin, async (req, res) => {
    const user = await db.user.findUnique({ where: { id: schema.id.parse(req.params.id), role: 'MEMBER' }, select: publicUser })
    if (!user) throw new ApiError(404, 'USER_NOT_FOUND', 'Member not found.')
    ok(res, user)
  })
  app.patch(prefix + '/users/:id/status', ...admin, async (req, res) => {
    const id = schema.id.parse(req.params.id)
    const data = schema.status.parse(req.body)
    try {
      ok(res, await db.user.update({ where: { id, role: 'MEMBER' }, data, select: publicUser }))
    } catch (error) {
      if (error.code === 'P2025') throw new ApiError(404, 'USER_NOT_FOUND', 'Member not found.')
      throw error
    }
  })
  app.get('/internal/users/:id/validate', internal, async (req, res) => {
    const user = await db.user.findUnique({
      where: { id: schema.id.parse(req.params.id) }, select: { id: true, role: true, is_active: true },
    })
    if (!user) throw new ApiError(404, 'USER_NOT_FOUND', 'User not found.')
    ok(res, user)
  })
  return { app: finish(), logger }
}
