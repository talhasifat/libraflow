import { generateKeyPairSync, randomUUID } from 'node:crypto'
import bcrypt from 'bcrypt'
import supertest from 'supertest'
import { describe, expect, it } from 'vitest'
import { createApp } from '../src/app.js'

const keys = generateKeyPairSync('rsa', { modulusLength: 2048 })
const settings = {
  ...keys, tokenMinutes: 30, internalToken: 'service-test-credential-for-users', issuer: 'libraflow', audience: 'libraflow-web',
  origins: [], logLevel: 'silent',
}
const credentials = { email: 'Reader@Example.test', password: 'reading-together' }
function fakeDb() {
  const rows = []
  return {
    rows,
    user: {
      findFirst: async () => rows[0] || null,
      create: async ({ data, select }) => {
        if (rows.some(row => row.email === data.email)) throw Object.assign(new Error(), { code: 'P2002' })
        const item = { id: randomUUID(), is_active: true, ...data }
        rows.push(item)
        return Object.fromEntries(Object.keys(select).map(field => [field, item[field]]))
      },
      findUnique: async ({ where, select }) => {
        const item = rows.find(row => Object.entries(where).every(([field, value]) => row[field] === value))
        return item && select ? Object.fromEntries(Object.keys(select).map(field => [field, item[field]])) : item
      },
    },
  }
}

describe('account API with a mocked Prisma repository', () => {
  it('creates a member, hashes the password, normalizes email and rejects duplicates', async () => {
    const db = fakeDb()
    const http = supertest(createApp(db, settings).app)
    const input = { full_name: 'Libra Reader', ...credentials }
    const created = await http.post('/api/v1/auth/register').send(input).expect(201)
    expect(created.body.data.user).toMatchObject({ email: 'reader@example.test', role: 'MEMBER' })
    expect(created.body.data.user).not.toHaveProperty('password_hash')
    expect(await bcrypt.compare(credentials.password, db.rows[0].password_hash)).toBe(true)
    await http.post('/api/v1/auth/register').send(input).expect(409)
    await http.post('/api/v1/auth/register').send({ ...input, role: 'LIBRARIAN' }).expect(422)
  })

  it('verifies credentials, rejects inactive accounts and blocks members from administration', async () => {
    const db = fakeDb()
    const http = supertest(createApp(db, settings).app)
    await http.post('/api/v1/auth/register').send({ full_name: 'Libra Reader', ...credentials }).expect(201)
    const loggedIn = await http.post('/api/v1/auth/login').send(credentials).expect(200)
    const token = 'Bearer ' + loggedIn.body.data.access_token
    await http.get('/api/v1/users/me').set('Authorization', token).expect(200)
    await http.get('/api/v1/users').set('Authorization', token).expect(403)
    await http.get('/internal/users/' + db.rows[0].id + '/validate').expect(401)
    await http.get('/internal/users/' + db.rows[0].id + '/validate').set('X-Internal-Token', settings.internalToken).expect(200)
    await http.post('/api/v1/auth/login').send({ ...credentials, password: 'different' }).expect(401)
    db.rows[0].is_active = false
    await http.post('/api/v1/auth/login').send(credentials).expect(403)
  })

  it('serves backend health and API documentation', async () => {
    const http = supertest(createApp(fakeDb(), settings).app)
    await http.get('/health/live').expect(200)
    await http.get('/health/ready').expect(200)
    const result = await http.get('/openapi.json').expect(200)
    expect(result.body.paths).toHaveProperty('/api/v1/auth/login')
  })
})
