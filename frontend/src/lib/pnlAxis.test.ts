import { describe, expect, it } from 'vitest'
import { axisFormatter, axisUnit } from './pnlAxis'

describe('axisUnit', () => {
  it('picks the unit that keeps ticks short', () => {
    expect(axisUnit([[500, -200]]).label).toBe('₹')
    expect(axisUnit([[1_07_855, -1_60_950]]).label).toBe('₹ thousand')
    expect(axisUnit([[25_00_000]]).label).toBe('₹ lakh')
    expect(axisUnit([[-3_00_00_000]]).label).toBe('₹ lakh')
    expect(axisUnit([[-30_00_00_000]]).label).toBe('₹ crore')
  })

  it('looks across every series given', () => {
    expect(axisUnit([[100], [-12_00_000]]).label).toBe('₹ lakh')
  })
})

describe('axisFormatter', () => {
  it('drops the decimals at ten units and above', () => {
    const f = axisFormatter({ div: 1e3, label: '₹ thousand' })
    expect(f(120000)).toBe('120')
    expect(f(-40000)).toBe('-40')
    expect(f(2500)).toBe('2.5')
  })
})
