import { generateKeyPairSync, randomBytes } from 'node:crypto'
import { mkdirSync, writeFileSync } from 'node:fs'

const directory = new URL('../.env.keys/', import.meta.url)
mkdirSync(directory, { recursive: true, mode: 0o700 })
const keys = generateKeyPairSync('rsa', {
  modulusLength: 2048,
  publicKeyEncoding: { type: 'spki', format: 'pem' },
  privateKeyEncoding: { type: 'pkcs8', format: 'pem' },
})
writeFileSync(new URL('private.pem', directory), keys.privateKey, { mode: 0o600, flag: 'wx' })
writeFileSync(new URL('public.pem', directory), keys.publicKey, { mode: 0o644, flag: 'wx' })
writeFileSync(new URL('internal-token', directory), randomBytes(32).toString('hex') + '\n', { mode: 0o600, flag: 'wx' })
console.log('Created local JWT keys and internal token in .env.keys.')
