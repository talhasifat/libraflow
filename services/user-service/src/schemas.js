import { z } from 'zod'
import { pagination } from './http.js'

export const id = z.uuid()
export const fullName = z.string().trim().min(2).max(120)
export const email = z.string().trim().toLowerCase().max(254).pipe(z.email())
export const password = z.string().min(8).refine(value => Buffer.byteLength(value, 'utf8') <= 72, 'Password must fit within 72 UTF-8 bytes.')
export const register = z.strictObject({ full_name: fullName, email, password })
export const login = z.strictObject({ email, password: z.string().min(1).refine(value => Buffer.byteLength(value, 'utf8') <= 72) })
export const profile = z.strictObject({ full_name: fullName })
export const status = z.strictObject({ is_active: z.boolean() })
export const list = z.strictObject({
  ...pagination,
  search: z.string().trim().max(120).default(''),
  is_active: z.enum(['true', 'false']).optional(),
})
