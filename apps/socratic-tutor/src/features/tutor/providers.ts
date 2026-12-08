import type { GeminiContent, ProviderMessage } from "./parse.ts"
import { anthropicTool, geminiResponseSchema } from "./schema.ts"

export const DEFAULT_ANTHROPIC_MODEL = "claude-sonnet-4-5"
export const DEFAULT_GEMINI_MODEL = "gemini-3.8-flash"

export function buildAnthropicRequest(args: { model: string; system: string; messages: ProviderMessage[] }) {
  return {
    model: args.model,
    max_tokens: 1500,
    system: args.system,
    tools: [anthropicTool()],
    tool_choice: { type: "auto" as const },
    messages: args.messages,
  }
}

export function buildGeminiRequest(args: { system: string; contents: GeminiContent[] }) {
  return {
    systemInstruction: { parts: [{ text: args.system }] },
    contents: args.contents,
    generationConfig: {
      responseMimeType: "application/json",
      responseSchema: geminiResponseSchema(),
      maxOutputTokens: 1500,
    },
  }
}
