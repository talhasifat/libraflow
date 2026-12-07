/* Run this file with mongosh using a database administrator.
   Set LIBRA_BOOKS_DB_PASSWORD and LIBRA_NOTIFICATIONS_DB_PASSWORD before running. */
const services = [
  { database: 'books_db', user: 'libra_books', password: process.env.LIBRA_BOOKS_DB_PASSWORD, setting: 'LIBRA_BOOKS_DB_PASSWORD' },
  { database: 'notifications_db', user: 'libra_notifications', password: process.env.LIBRA_NOTIFICATIONS_DB_PASSWORD, setting: 'LIBRA_NOTIFICATIONS_DB_PASSWORD' },
]
for (const { password, setting } of services) {
  if (!password || password.length < 12) throw new Error('Set ' + setting + ' to a password of at least 12 characters.')
}
for (const { database, user, password } of services) {
  const serviceDb = db.getSiblingDB(database)
  if (!serviceDb.getUser(user)) serviceDb.createUser({ user, pwd: password, roles: [{ role: 'readWrite', db: database }] })
}
