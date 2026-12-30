export interface HttpErrorOptions {
  status: number
  message: string
  body?: unknown
  isNetworkError?: boolean
}

export class ApiError extends Error {
  readonly status: number
  readonly body: unknown
  readonly isNetworkError: boolean

  constructor({ status, message, body, isNetworkError = false }: HttpErrorOptions) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.body = body
    this.isNetworkError = isNetworkError
  }
}

interface HttpRequestOptions extends Omit<RequestInit, 'body'> {
  body?: unknown
  accessToken?: string
}

async function responseBody(response: Response): Promise<unknown> {
  if (response.status === 204) return undefined

  const text = await response.text()
  if (!text) return undefined

  try {
    return JSON.parse(text) as unknown
  } catch {
    return text
  }
}

function errorMessage(body: unknown, fallback: string): string {
  if (typeof body === 'string' && body) return body
  if (body && typeof body === 'object' && 'detail' in body) {
    const detail = body.detail
    if (typeof detail === 'string') return detail
  }
  if (body && typeof body === 'object' && 'message' in body) {
    const message = body.message
    if (typeof message === 'string') return message
  }
  return fallback
}

export async function request<T>(url: string, options: HttpRequestOptions = {}): Promise<T> {
  const { accessToken, body, headers, ...init } = options
  const requestHeaders = new Headers(headers)
  if (body !== undefined) requestHeaders.set('Content-Type', 'application/json')
  if (accessToken) requestHeaders.set('Authorization', `Bearer ${accessToken}`)

  let response: Response
  try {
    response = await fetch(url, {
      ...init,
      headers: requestHeaders,
      body: body === undefined ? undefined : JSON.stringify(body),
      signal: init.signal ?? AbortSignal.timeout(30_000),
    })
  } catch (error) {
    throw new ApiError({
      status: 0,
      message: error instanceof Error ? error.message : 'Network request failed',
      isNetworkError: true,
    })
  }

  const data = await responseBody(response)
  if (!response.ok) {
    throw new ApiError({
      status: response.status,
      message: errorMessage(data, response.statusText || 'Request failed'),
      body: data,
    })
  }

  return data as T
}