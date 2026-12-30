import { env } from '@/lib/env'
import { ApiError, request } from '@/lib/http'
import { supabase } from '@/lib/supabase'

type ApiRequestOptions = Omit<RequestInit, 'body'> & { body?: unknown }

async function accessToken(): Promise<string> {
  const { data, error } = await supabase.auth.getSession()
  if (error) {
    throw new ApiError({ status: 0, message: error.message })
  }

  return data.session?.access_token ?? ''
}

async function apiRequest<T>(path: string, options: ApiRequestOptions = {}): Promise<T> {
  const token = await accessToken()
  return request<T>(`${env.apiBaseUrl}${path}`, {
    ...options,
    accessToken: token,
  })
}

export const api = {
  get<T>(path: string, options?: Omit<RequestInit, 'method' | 'body'>): Promise<T> {
    return apiRequest<T>(path, { ...options, method: 'GET' })
  },

  post<T>(path: string, body?: unknown, options?: Omit<RequestInit, 'method' | 'body'>): Promise<T> {
    return apiRequest<T>(path, { ...options, method: 'POST', body })
  },

  put<T>(path: string, body?: unknown, options?: Omit<RequestInit, 'method' | 'body'>): Promise<T> {
    return apiRequest<T>(path, { ...options, method: 'PUT', body })
  },

  patch<T>(path: string, body?: unknown, options?: Omit<RequestInit, 'method' | 'body'>): Promise<T> {
    return apiRequest<T>(path, { ...options, method: 'PATCH', body })
  },

  delete<T>(path: string, options?: Omit<RequestInit, 'method' | 'body'>): Promise<T> {
    return apiRequest<T>(path, { ...options, method: 'DELETE' })
  },
}