import mongoose from 'mongoose'

const reservation = new mongoose.Schema({
  loan_id: { type: String, required: true },
  reserved_at: { type: Date, required: true },
  released_at: { type: Date, default: null },
  rejected: { type: Boolean, default: false },
  book_title: { type: String },
}, { _id: false })

const schema = new mongoose.Schema({
  isbn: { type: String, required: true, unique: true },
  title: { type: String, required: true },
  authors: { type: [String], required: true },
  category: { type: String, required: true },
  description: { type: String, default: '' },
  publisher: { type: String, default: '' },
  publication_year: { type: Number, default: null },
  cover_url: { type: String, default: null },
  total_copies: { type: Number, required: true, min: 0 },
  available_copies: { type: Number, required: true, min: 0 },
  is_active: { type: Boolean, default: true },
  reservations: { type: [reservation], select: false, default: [] },
}, { timestamps: { createdAt: 'created_at', updatedAt: 'updated_at' }, versionKey: false, writeConcern: { w: 1, j: true } })

schema.index({ is_active: 1, category: 1, title: 1 })
schema.index({ is_active: 1, created_at: -1 })
export const Book = mongoose.model('Book', schema)

export function connect(uri) {
  mongoose.set('bufferCommands', false)
  return mongoose.connect(uri, { maxPoolSize: 5, serverSelectionTimeoutMS: 2500, connectTimeoutMS: 2000, socketTimeoutMS: 4000 })
}

export function publicBook(doc) {
  const { _id, reservations, ...fields } = doc.toObject ? doc.toObject() : doc
  return { id: _id.toString(), ...fields }
}
