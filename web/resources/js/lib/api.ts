/** Memanggil REST API /api/v1 dengan sesi login dan token CSRF Laravel. */
export async function api<T>(path: string, options: { method?: string; body?: unknown; signal?: AbortSignal } = {}): Promise<T> {
    const xsrf = document.cookie.match(/(?:^|; )XSRF-TOKEN=([^;]+)/)?.[1];
    const response = await fetch(`/api/v1/${path}`, {
        method: options.method ?? 'GET',
        signal: options.signal,
        credentials: 'same-origin',
        headers: {
            Accept: 'application/json',
            ...(options.body !== undefined && { 'Content-Type': 'application/json' }),
            ...(xsrf && { 'X-XSRF-TOKEN': decodeURIComponent(xsrf) }),
        },
        body: options.body !== undefined ? JSON.stringify(options.body) : undefined,
    });
    if (response.status === 401 || response.status === 419) {
        window.location.reload(); // sesi habis: Laravel mengarahkan ke halaman login
        throw new Error('Sesi berakhir. Silakan masuk lagi.');
    }
    const data = await response.json().catch(() => null);
    if (!response.ok) {
        throw new ApiError(data?.message ?? `Permintaan gagal (HTTP ${response.status}).`, data?.errors ?? {});
    }
    return data as T;
}

export class ApiError extends Error {
    constructor(
        message: string,
        public errors: Record<string, string[]>,
    ) {
        super(message);
    }
}
