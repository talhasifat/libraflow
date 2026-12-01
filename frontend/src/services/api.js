const base = {
  users: import.meta.env.VITE_USER_API_URL ?? '/users-api',
  books: import.meta.env.VITE_BOOK_API_URL ?? '/books-api',
  loans: import.meta.env.VITE_LOAN_API_URL ?? '/loans-api',
  notifications: import.meta.env.VITE_NOTIFICATION_API_URL ?? '/notifications-api',
}

const messages = {
  401: 'Sign in to continue.',
  403: 'Your account does not have access to this action.',
  404: 'We could not find this item.',
  409: 'This action conflicts with the current library records.',
  422: 'Check the values you entered.',
  429: 'Too many requests. Try again in a few minutes.',
  503: 'This part of the library is temporarily unavailable.',
}

export class ApiError extends Error {
  constructor(status, code, message) {
    super(message || messages[status] || 'The request could not be completed. Please try again.')
    Object.assign(this, { status, code })
  }
}

export async function api(service, path, { query, method = 'GET', token, body, signal, key } = {}) {
  const search = new URLSearchParams()
  for (const [name, value] of Object.entries(query || {})) {
    if (value !== '' && value !== undefined && value !== null) search.set(name, value)
  }
  const suffix = search.size ? '?' + search : ''
  const headers = { Accept: 'application/json' }
  if (token) headers.Authorization = 'Bearer ' + token
  if (body !== undefined) headers['Content-Type'] = 'application/json'
  if (key) headers['Idempotency-Key'] = key

  let response
  try {
    response = await fetch(base[service].replace(/\/$/, '') + '/api/v1' + path + suffix, {
      method, headers, signal, body: body === undefined ? undefined : JSON.stringify(body),
    })
  } catch (error) {
    if (error.name === 'AbortError') throw error
    throw new ApiError(503, 'NETWORK_ERROR')
  }

  const payload = await response.json().catch(() => null)
  if (!response.ok || !payload?.success) {
    const status = [502, 504].includes(response.status) || (response.status === 500 && !payload) ? 503 : response.status
    throw new ApiError(status, payload?.error?.code, payload?.error?.message)
  }
  return payload
}
