export function stripFences(text: string): string {
  const trimmed = text.trim()
  const fenced = trimmed.match(/^```[A-Za-z0-9_-]*[ \t]*\r?\n([\s\S]*?)\r?\n```$/)
  if (fenced?.[1] !== undefined) return fenced[1]
  return text
}
