export const googleDirect = import.meta.env.VITE_GOOGLE_DIRECT === 'true'
export const providerLabel = googleDirect ? 'Google Gemini' : 'OpenRouter'
