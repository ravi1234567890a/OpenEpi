import { useEffect, useState } from 'react'

export async function call<T>(path: string, method = 'GET', body?: unknown): Promise<T> {
  let r: Response
  try {
    r = await fetch(`/api${path}`, {
      method,
      headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
      body: body === undefined ? undefined : JSON.stringify(body),
    })
  } catch {
    throw new Error('Could not reach the OpenEpi server. Check that it is running, then try again.')
  }
  if (r.status === 204) return undefined as T
  const data = await r.json().catch(() => null)
  if (!r.ok) {
    const d = data?.detail
    throw new Error(typeof d === 'string' ? d
      : Array.isArray(d) ? d.map((x) => `${x.loc?.slice(1).join('.')}: ${x.msg}`).join('; ')
      : `The server returned an error (${r.status}).`)
  }
  return data as T
}

const cache = new Map<string, Promise<unknown>>()
/** Load once and reuse; for data that does not change while the page is open. */
export function once<T>(path: string): Promise<T> {
  if (!cache.has(path)) {
    const p = call<T>(path)
    p.catch(() => cache.delete(path))
    cache.set(path, p)
  }
  return cache.get(path) as Promise<T>
}
export const forget = (path: string) => cache.delete(path)

export function useLoad<T>(load: () => Promise<T>, deps: unknown[]) {
  const [state, set] = useState<{ data?: T; error?: string }>({})
  useEffect(() => {
    let live = true
    set({})
    load().then((data) => live && set({ data }), (e: Error) => live && set({ error: e.message }))
    return () => { live = false }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps)
  return state
}

export function download(name: string, text: string, type = 'text/csv') {
  const a = document.createElement('a')
  a.href = URL.createObjectURL(new Blob([text], { type }))
  a.download = name
  a.click()
  setTimeout(() => URL.revokeObjectURL(a.href), 1000)
}
