import { config as loadEnv } from 'dotenv'
import { createPrivateKey, createPublicKey } from 'node:crypto'
import { readFileSync } from 'node:fs'

loadEnv({ quiet: true })

function required(name) {
  const value = process.env[name]
  if (!value || value.includes('REPLACE_')) throw new Error('Configure ' + name)
  return value
}

function key(name) {
  return process.env[name + '_FILE']
    ? readFileSync(process.env[name + '_FILE'], 'utf8')
    : required(name).replace(/\\n/g, '\n')
}

export function config() {
  required('DATABASE_URL')
  const tokenMinutes = Number(process.env.JWT_EXPIRATION_MINUTES || 30)
  const port = Number(process.env.PORT || 3001)
  if (!Number.isInteger(tokenMinutes) || tokenMinutes < 1 || tokenMinutes > 1440) throw new Error('Invalid JWT_EXPIRATION_MINUTES')
  if (!Number.isInteger(port) || port < 1 || port > 65535) throw new Error('Invalid PORT')
  const privateKey = createPrivateKey(key('JWT_PRIVATE_KEY'))
  const publicKey = createPublicKey(key('JWT_PUBLIC_KEY'))
  if (privateKey.asymmetricKeyType !== 'rsa' || privateKey.asymmetricKeyDetails.modulusLength < 2048 ||
      !createPublicKey(privateKey).equals(publicKey)) throw new Error('Configure a matching RSA key pair of at least 2048 bits')
  const internalToken = required('INTERNAL_SERVICE_TOKEN')
  if (internalToken.length < 32) throw new Error('INTERNAL_SERVICE_TOKEN requires at least 32 characters')
  return {
    host: process.env.HOST || '127.0.0.1', port, tokenMinutes, privateKey, publicKey, internalToken,
    issuer: process.env.JWT_ISSUER || 'libraflow',
    audience: process.env.JWT_AUDIENCE || 'libraflow-web',
    origins: (process.env.CORS_ORIGINS || 'http://localhost:5173,http://127.0.0.1:5173').split(',').map(s => s.trim()),
    logLevel: process.env.LOG_LEVEL || 'info',
  }
}
