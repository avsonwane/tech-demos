import { expect, test } from "bun:test"
import { formatInr, formatMoney, groupIndian } from "./format"

test("indian digit grouping", () => {
  expect(groupIndian(123456789)).toBe("12,34,56,789")
  expect(groupIndian(12345)).toBe("12,345")
})

test("lakh, crore, lakh crore, negatives, and small rupee amounts", () => {
  expect(formatInr(1e5)).toBe("₹1 lakh")
  expect(formatInr(1e7)).toBe("₹1 crore")
  expect(formatInr(2.5e12)).toBe("₹2.5 lakh crore")
  expect(formatInr(12345 * 1e7)).toBe("₹12,345 crore")
  expect(formatInr(-1e7)).toBe("-₹1 crore")
  expect(formatInr(2608)).toBe("₹2,608.00")
  expect(formatInr(12.5)).toBe("₹12.50")
})

test("usd keeps million and billion", () => {
  expect(formatMoney(1e9, "USD")).toBe("USD 1.0B")
  expect(formatMoney(91.82, "USD")).toBe("USD 91.82")
  expect(formatMoney(2.5e12, "INR")).toBe("₹2.5 lakh crore")
})
