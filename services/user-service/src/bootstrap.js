import 'dotenv/config'
import bcrypt from 'bcrypt'
import { PrismaClient } from '@prisma/client'
import { passwordCost } from './app.js'
import { register } from './schemas.js'

const parsed = register.safeParse({
  full_name: process.env.LIBRARIAN_NAME,
  email: process.env.LIBRARIAN_EMAIL,
  password: process.env.LIBRARIAN_PASSWORD,
})
if (!parsed.success || parsed.data.password.length < 12) {
  console.error('Set LIBRARIAN_NAME, LIBRARIAN_EMAIL and a LIBRARIAN_PASSWORD of 12–72 characters.')
  process.exit(1)
}
const db = new PrismaClient()
try {
  const { full_name, email, password } = parsed.data
  const existing = await db.user.findUnique({ where: { email } })
  if (existing?.role === 'LIBRARIAN') {
    console.log('A librarian account already exists for this email.')
  } else if (existing) {
    console.error('That email belongs to an existing member. Choose a different email.')
    process.exitCode = 1
  } else {
    await db.user.create({ data: { full_name, email, role: 'LIBRARIAN', password_hash: await bcrypt.hash(password, passwordCost) } })
    console.log('Librarian account created.')
  }
} catch {
  console.error('Could not create the librarian. Check the database configuration and migrations.')
  process.exitCode = 1
} finally {
  await db.$disconnect()
}
