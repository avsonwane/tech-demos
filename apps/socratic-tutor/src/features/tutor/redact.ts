export function redact(text: string, secrets: string[]): string {
  let out = text
  for (const secret of secrets) {
    const value = secret.trim()
    if (value.length < 8) continue
    out = out.split(value).join("[redacted]")
  }
  return out
}
