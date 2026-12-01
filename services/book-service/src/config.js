import 'dotenv/config'
import { createPublicKey } from 'node:crypto'
import { readFileSync } from 'node:fs'

export function config() {
  const mongoUri = process.env.MONGODB_URI
  const internalToken = process.env.INTERNAL_SERVICE_TOKEN
  const key = process.env.JWT_PUBLIC_KEY_FILE
    ? readFileSync(process.env.JWT_PUBLIC_KEY_FILE, 'utf8')
    : process.env.JWT_PUBLIC_KEY?.replace(/\\n/g, '\n')
  if (!mongoUri || mongoUri.includes('REPLACE_')) throw new Error('Configure MONGODB_URI')
  if (!internalToken || internalToken.length < 32 || internalToken.includes('REPLACE_')) throw new Error('Configure INTERNAL_SERVICE_TOKEN with at least 32 random characters')
  if (!key) throw new Error('Configure JWT_PUBLIC_KEY or JWT_PUBLIC_KEY_FILE')
  const publicKey = createPublicKey(key)
  if (publicKey.asymmetricKeyType !== 'rsa' || publicKey.asymmetricKeyDetails.modulusLength < 2048) throw new Error('Configure an RSA public key of at least 2048 bits')
  const port = Number(process.env.PORT || 3002)
  if (!Number.isInteger(port) || port < 1 || port > 65535) throw new Error('Invalid PORT')
  return {
    host: process.env.HOST || '127.0.0.1', port, mongoUri, internalToken, publicKey,
    issuer: process.env.JWT_ISSUER || 'libraflow', audience: process.env.JWT_AUDIENCE || 'libraflow-web',
    origins: (process.env.CORS_ORIGINS || 'http://localhost:5173,http://127.0.0.1:5173').split(',').map(s => s.trim()),
    logLevel: process.env.LOG_LEVEL || 'info',
  }
}
