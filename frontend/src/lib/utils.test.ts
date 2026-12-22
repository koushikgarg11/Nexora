import { describe, expect, it } from 'vitest';
import { ALLOWLISTED_ACTIONS, AGENT_LABELS, formatBytes, formatCurrency } from './utils';

describe('frontend utilities & contracts', () => {
  it('registers all 7 canonical agents', () => {
    expect(Object.keys(AGENT_LABELS).sort()).toEqual([
      'automation',
      'bi_analyst',
      'business_research',
      'data_analyst',
      'forecasting',
      'orchestrator',
      'reporting',
    ]);
  });

  it('registers only the 3 MVP allowlisted actions', () => {
    expect(ALLOWLISTED_ACTIONS.map((a) => a.action_type)).toEqual([
      'internal.create_notification',
      'internal.generate_report',
      'internal.flag_dataset_issue',
    ]);
  });

  it('formats bytes and currency deterministically', () => {
    expect(formatBytes(1024)).toBe('1.0 KB');
    expect(formatCurrency(642800)).toBe('$642,800');
  });
});
