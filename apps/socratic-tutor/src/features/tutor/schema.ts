import { PHASES } from "./types.ts"

export const TOOL_NAME = "record_skill_map"

const PHASE_ENUM = [...PHASES]

export function anthropicTool() {
  return {
    name: TOOL_NAME,
    description: "Mirror the student-facing message and the skill map for the app panel.",
    strict: true,
    input_schema: {
      type: "object",
      additionalProperties: false,
      required: ["message", "skills", "phase", "review_due", "review_note", "final_test"],
      properties: {
        message: { type: "string" },
        skills: {
          type: "array",
          items: {
            type: "object",
            additionalProperties: false,
            required: ["id", "name", "score", "focus"],
            properties: {
              id: { type: "string" },
              name: { type: "string" },
              score: { type: "integer" },
              focus: { type: "boolean" },
            },
          },
        },
        phase: { type: "string", enum: PHASE_ENUM },
        review_due: { type: "boolean" },
        review_note: { type: "string" },
        final_test: {
          type: "object",
          additionalProperties: false,
          required: ["active", "score", "summary"],
          properties: {
            active: { type: "boolean" },
            score: { type: "integer" },
            summary: { type: "string" },
          },
        },
      },
    },
  }
}

export function geminiResponseSchema() {
  return {
    type: "object",
    propertyOrdering: ["message", "skills", "phase", "review_due", "review_note", "final_test"],
    required: ["message", "skills", "phase", "review_due", "review_note", "final_test"],
    properties: {
      message: { type: "string" },
      skills: {
        type: "array",
        items: {
          type: "object",
          propertyOrdering: ["id", "name", "score", "focus"],
          required: ["id", "name", "score", "focus"],
          properties: {
            id: { type: "string" },
            name: { type: "string" },
            score: { type: "integer", minimum: 0, maximum: 5 },
            focus: { type: "boolean" },
          },
        },
      },
      phase: { type: "string", enum: PHASE_ENUM },
      review_due: { type: "boolean" },
      review_note: { type: "string" },
      final_test: {
        type: "object",
        propertyOrdering: ["active", "score", "summary"],
        required: ["active", "score", "summary"],
        properties: {
          active: { type: "boolean" },
          score: { type: "integer" },
          summary: { type: "string" },
        },
      },
    },
  }
}
