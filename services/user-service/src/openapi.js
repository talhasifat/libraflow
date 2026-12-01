import { z } from 'zod'
import * as schema from './schemas.js'

const id = { name: 'id', in: 'path', required: true, schema: { type: 'string', format: 'uuid' } }
function route(summary, { auth, body, query, withId, created } = {}) {
  const response = (description, shape) => ({ description, content: { 'application/json': { schema: shape } } })
  const success = { type: 'object', required: ['success', 'data'], properties: { success: { const: true }, data: {} } }
  const error = { type: 'object', properties: {
    success: { const: false }, error: { type: 'object', properties: {
      code: { type: 'string' }, message: { type: 'string' }, request_id: { type: 'string', format: 'uuid' },
    } },
  } }
  const result = { summary, responses: { [created ? '201' : '200']: response('Successful response', success), default: response('Error response', error) } }
  if (auth) result.security = [{ [auth]: [] }]
  if (body) result.requestBody = { required: true, content: { 'application/json': { schema: z.toJSONSchema(body, { io: 'input', unrepresentable: 'any' }) } } }
  if (withId || query) result.parameters = [
    ...(withId ? [id] : []),
    ...Object.entries(query || {}).map(([name, field]) => ({ name, in: 'query', schema: field })),
  ]
  return result
}
const bearer = { auth: 'bearer' }
const memberId = { ...bearer, withId: true }
export const paths = {
  '/api/v1/auth/register': { post: route('Register a member', { body: schema.register, created: true }) },
  '/api/v1/auth/login': { post: route('Sign in', { body: schema.login }) },
  '/api/v1/users/me': {
    get: route('Read your profile', bearer),
    patch: route('Edit your display name', { ...bearer, body: schema.profile }),
  },
  '/api/v1/users': { get: route('Search members (librarian)', { ...bearer, query: {
    page: { type: 'integer' }, limit: { type: 'integer' }, search: { type: 'string' }, is_active: { type: 'boolean' },
  } }) },
  '/api/v1/users/{id}': { get: route('Read a member account (librarian)', memberId) },
  '/api/v1/users/{id}/status': { patch: route('Change a member account status (librarian)', { ...memberId, body: schema.status }) },
  '/internal/users/{id}/validate': { get: route('Validate a user for another service', { auth: 'internal', withId: true }) },
  '/health/live': { get: { summary: 'Process liveness', responses: { 200: { description: 'Process is live' } } } },
  '/health/ready': { get: { summary: 'Database readiness', responses: { 200: { description: 'Ready' }, 503: { description: 'Unavailable' } } } },
  '/metrics': { get: { summary: 'Prometheus metrics', responses: { 200: { description: 'Metrics' } } } },
}
