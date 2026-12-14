import { ApiError } from './http.js'

const missingBook = () => new ApiError(404, 'BOOK_NOT_FOUND', 'Book not found.')
const unavailable = () => new ApiError(409, 'BOOK_UNAVAILABLE', 'No copies are currently available.')

export async function reserveCopy(books, id, loanId) {
  // A rejected attempt is final for this loan ID. A late retry cannot take a copy
  // after Loan Service has recorded the loan as failed.
  const hasCopy = { $gt: ['$available_copies', 0] }
  const recorded = await books.findOneAndUpdate({
    _id: id, is_active: true, 'reservations.loan_id': { $ne: loanId },
  }, [{ $set: {
    available_copies: { $subtract: ['$available_copies', { $cond: [hasCopy, 1, 0] }] },
    reservations: { $concatArrays: [
      { $ifNull: ['$reservations', []] },
      [{ loan_id: loanId, reserved_at: '$$NOW', released_at: null, rejected: { $not: [hasCopy] }, book_title: '$title' }],
    ] },
  } }], { returnDocument: 'after', updatePipeline: true }).select('title is_active available_copies +reservations').lean()
  const current = recorded || await books.findById(id).select('title is_active available_copies +reservations').lean()
  if (!current) throw missingBook()
  const previous = current.reservations?.find(reservation => reservation.loan_id === loanId)
  if (previous?.rejected) throw unavailable()
  if (previous?.released_at) throw new ApiError(409, 'RESERVATION_RELEASED', 'This reservation was already released.')
  if (previous) return { book_title: previous.book_title || current.title, available_copies: current.available_copies }
  if (!current.is_active) throw missingBook()
  throw new ApiError(503, 'INVENTORY_UNAVAILABLE', 'Could not confirm the inventory operation.')
}

export async function releaseCopy(books, id, loanId) {
  const released = await books.findOneAndUpdate({
    _id: id, reservations: { $elemMatch: { loan_id: loanId, released_at: null, rejected: { $ne: true } } },
  }, {
    $inc: { available_copies: 1 }, $set: { 'reservations.$.released_at': new Date() },
  }, { new: true }).select('available_copies').lean()
  if (released) return { available_copies: released.available_copies }

  const current = await books.findById(id).select('available_copies +reservations').lean()
  if (!current) throw missingBook()
  if (current.reservations?.some(reservation => reservation.loan_id === loanId && reservation.released_at)) {
    return { available_copies: current.available_copies }
  }
  throw new ApiError(409, 'RESERVATION_NOT_FOUND', 'No reservation exists for this loan.')
}
