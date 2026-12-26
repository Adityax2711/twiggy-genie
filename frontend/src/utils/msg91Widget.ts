// Official MSG91 OTP Widget Web SDK wrapper (Custom UI via exposeMethods: true)
// Uses ONLY public widget credentials: VITE_MSG91_WIDGET_ID and VITE_MSG91_TOKEN_AUTH.
// NEVER put MSG91_AUTH_KEY in frontend code or frontend/.env.

const MSG91_SCRIPT_URLS = [
  'https://verify.msg91.com/otp-provider.js',
  'https://verify.phone91.com/otp-provider.js',
]

declare global {
  interface Window {
    initSendOTP?: (config: {
      widgetId: string
      tokenAuth: string
      identifier?: string
      exposeMethods: boolean
      captchaRenderId?: string
      success?: (data: unknown) => void
      failure?: (error: unknown) => void
    }) => void
    sendOtp?: (
      identifier: string,
      success?: (data: unknown) => void,
      failure?: (error: unknown) => void,
    ) => void
    retryOtp?: (
      channel: string | null,
      success?: (data: unknown) => void,
      failure?: (error: unknown) => void,
    ) => void
    verifyOtp?: (
      otp: string | number,
      success?: (data: unknown) => void,
      failure?: (error: unknown) => void,
    ) => void
  }
}

let runtimeWidgetConfig: {
  widgetId: string
  tokenAuth: string
  configured: boolean
} | null = null

export function getMsg91WidgetConfig(): {
  widgetId: string
  tokenAuth: string
  configured: boolean
} {
  if (runtimeWidgetConfig?.configured) {
    return runtimeWidgetConfig
  }
  const widgetId = ((import.meta.env.VITE_MSG91_WIDGET_ID as string | undefined) || '').trim()
  const tokenAuth = ((import.meta.env.VITE_MSG91_TOKEN_AUTH as string | undefined) || '').trim()
  return {
    widgetId,
    tokenAuth,
    configured: Boolean(widgetId && tokenAuth),
  }
}

export async function loadMsg91WidgetConfig(): Promise<{
  widgetId: string
  tokenAuth: string
  configured: boolean
}> {
  const local = getMsg91WidgetConfig()
  if (local.configured) {
    return local
  }
  const apiBase = ((import.meta.env.VITE_API_BASE_URL as string | undefined) || '').trim()
  try {
    const res = await fetch(`${apiBase}/api/auth/otp/config`)
    if (!res.ok) return local
    const data = (await res.json()) as {
      widget_id?: string
      token_auth?: string
      configured?: boolean
    }
    const widgetId = (data.widget_id || '').trim()
    const tokenAuth = (data.token_auth || '').trim()
    runtimeWidgetConfig = {
      widgetId,
      tokenAuth,
      configured: Boolean(widgetId && tokenAuth),
    }
    return runtimeWidgetConfig
  } catch {
    return local
  }
}

function extractErrorMessage(err: unknown, fallback: string): string {
  if (!err) return fallback
  if (typeof err === 'string' && err.trim()) return err
  if (typeof err === 'object') {
    const obj = err as Record<string, unknown>
    for (const key of ['message', 'error', 'detail']) {
      if (typeof obj[key] === 'string' && (obj[key] as string).trim()) {
        return obj[key] as string
      }
    }
  }
  return fallback
}

function extractAccessToken(data: unknown): string | null {
  if (!data) return null
  if (typeof data === 'string' && data.trim().length >= 10) return data.trim()
  if (typeof data === 'object') {
    const obj = data as Record<string, unknown>
    for (const key of ['access-token', 'accessToken', 'token', 'message']) {
      const val = obj[key]
      if (typeof val === 'string' && val.trim().length >= 10) {
        return val.trim()
      }
    }
    if (obj.data && typeof obj.data === 'object') {
      return extractAccessToken(obj.data)
    }
  }
  return null
}

let sdkReadyPromise: Promise<void> | null = null

function loadScript(src: string): Promise<void> {
  return new Promise((resolve, reject) => {
    const existing = document.querySelector(`script[src="${src}"]`)
    if (existing && typeof window.initSendOTP === 'function') {
      resolve()
      return
    }
    const script = document.createElement('script')
    script.src = src
    script.async = true
    script.onload = () => resolve()
    script.onerror = () => reject(new Error(`Failed to load MSG91 SDK from ${src}`))
    document.head.appendChild(script)
  })
}

export async function ensureMsg91WidgetReady(): Promise<void> {
  const { widgetId, tokenAuth, configured } = await loadMsg91WidgetConfig()
  if (!configured) {
    throw new Error(
      'MSG91 OTP Widget is not configured. Set VITE_MSG91_WIDGET_ID and VITE_MSG91_TOKEN_AUTH in frontend/.env.',
    )
  }

  if (typeof window.sendOtp === 'function' && typeof window.verifyOtp === 'function') {
    return
  }

  if (!sdkReadyPromise) {
    sdkReadyPromise = (async () => {
      let loaded = false
      for (const url of MSG91_SCRIPT_URLS) {
        try {
          await loadScript(url)
          loaded = true
          break
        } catch {
          // Try fallback MSG91 CDN URL
        }
      }
      if (!loaded || typeof window.initSendOTP !== 'function') {
        sdkReadyPromise = null
        throw new Error('Unable to load MSG91 OTP Widget SDK. Check your internet connection.')
      }

      window.initSendOTP({
        widgetId,
        tokenAuth,
        identifier: '',
        exposeMethods: true,
        captchaRenderId: '',
        success: () => {},
        failure: () => {},
      })

      // Wait briefly for window.sendOtp / verifyOtp to attach
      const deadline = Date.now() + 5000
      while (Date.now() < deadline) {
        if (typeof window.sendOtp === 'function' && typeof window.verifyOtp === 'function') {
          return
        }
        await new Promise((r) => setTimeout(r, 80))
      }
      sdkReadyPromise = null
      throw new Error('MSG91 OTP Widget failed to initialize custom UI methods.')
    })()
  }

  return sdkReadyPromise
}

export async function sendMsg91Otp(phone10Digits: string): Promise<void> {
  await ensureMsg91WidgetReady()
  const identifier = `91${phone10Digits}`
  return new Promise((resolve, reject) => {
    window.sendOtp!(
      identifier,
      () => resolve(),
      (err) => reject(new Error(extractErrorMessage(err, 'Failed to send OTP via MSG91.'))),
    )
  })
}

export async function retryMsg91Otp(): Promise<void> {
  await ensureMsg91WidgetReady()
  return new Promise((resolve, reject) => {
    if (typeof window.retryOtp !== 'function') {
      reject(new Error('MSG91 retryOtp method is unavailable.'))
      return
    }
    // Channel "11" = SMS in MSG91 OTP Widget
    window.retryOtp(
      '11',
      () => resolve(),
      (err) => reject(new Error(extractErrorMessage(err, 'Failed to resend OTP via MSG91.'))),
    )
  })
}

export async function verifyMsg91Otp(otp: string): Promise<string> {
  await ensureMsg91WidgetReady()
  return new Promise((resolve, reject) => {
    window.verifyOtp!(
      otp,
      (data) => {
        const token = extractAccessToken(data)
        if (!token) {
          reject(new Error('MSG91 verification succeeded but did not return an access token.'))
          return
        }
        resolve(token)
      },
      (err) => reject(new Error(extractErrorMessage(err, 'Invalid or expired OTP.'))),
    )
  })
}
