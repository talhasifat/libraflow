import { generateKeyPairSync, randomBytes } from 'node:crypto'
import { writeFileSync } from 'node:fs'

const { privateKey, publicKey } = generateKeyPairSync('rsa', {
  modulusLength: 2048,
  privateKeyEncoding: { type: 'pkcs8', format: 'pem' },
  publicKeyEncoding: { type: 'spki', format: 'pem' },
})

const secretNames = [
  'LIBRAFLOW_POSTGRES_PASSWORD',
  'LIBRAFLOW_MONGO_PASSWORD',
  'LIBRAFLOW_RABBITMQ_PASSWORD',
  'LIBRA_USERS_DB_PASSWORD',
  'LIBRA_LOANS_DB_PASSWORD',
  'LIBRA_BOOKS_DB_PASSWORD',
  'LIBRA_NOTIFICATIONS_DB_PASSWORD',
  'LIBRAFLOW_INTERNAL_TOKEN',
]
const lines = [
  '# Local Docker Compose configuration',
  'LIBRAFLOW_WEB_PORT=8080',
  ...secretNames.map(name => `${name}=${randomBytes(24).toString('hex')}`),
  `LIBRAFLOW_JWT_PRIVATE_KEY='${privateKey.trimEnd()}'`,
  `LIBRAFLOW_JWT_PUBLIC_KEY='${publicKey.trimEnd()}'`,
  '',
]

try {
  writeFileSync(new URL('../.env', import.meta.url), lines.join('\n'), { flag: 'wx', mode: 0o600 })
  console.log('Created local Docker Compose configuration in .env.')
} catch (error) {
  if (error.code !== 'EEXIST') throw error
  console.log('Using the existing root .env.')
}
