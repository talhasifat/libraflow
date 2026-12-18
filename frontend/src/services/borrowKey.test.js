import assert from 'node:assert/strict'
import { test } from 'node:test'
import { createBorrowKey, shouldResetBorrowKey } from './borrowKey.js'

test('uses native randomUUID when available', () => {
  const uuid = '07831796-7314-454a-b21a-15317eeb3e58'
  const crypto = { randomUUID: () => uuid }
  assert.equal(createBorrowKey(crypto), uuid)
})

test('formats secure random bytes as a UUID v4 when randomUUID is unavailable', () => {
  const crypto = {
    getRandomValues(bytes) {
      assert(bytes instanceof Uint8Array)
      assert.equal(bytes.length, 16)
      bytes.set([0x00, 0x11, 0x22, 0x33, 0x44, 0x55, 0xf6, 0x77, 0xff, 0x99, 0xaa, 0xbb, 0xcc, 0xdd, 0xee, 0xff])
      return bytes
    },
  }
  assert.equal(createBorrowKey(crypto), '00112233-4455-4677-bf99-aabbccddeeff')
})

test('generates a fresh key on each fallback call using Web Crypto', () => {
  const crypto = { getRandomValues: globalThis.crypto.getRandomValues.bind(globalThis.crypto) }
  const first = createBorrowKey(crypto)
  const second = createBorrowKey(crypto)
  const uuidV4 = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/
  assert.match(first, uuidV4)
  assert.match(second, uuidV4)
  assert.notEqual(first, second)
})

test('keeps the borrow key when a successful response cannot be read', () => {
  for (const status of [200, 201, 202, 503, undefined]) {
    assert.equal(shouldResetBorrowKey(status), false)
  }
})

test('clears the borrow key on a client error', () => {
  for (const status of [400, 403, 404, 409, 422]) {
    assert.equal(shouldResetBorrowKey(status), true)
  }
})
