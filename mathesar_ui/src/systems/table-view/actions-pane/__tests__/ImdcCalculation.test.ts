import '@testing-library/jest-dom';
import { fireEvent, render, screen } from '@testing-library/svelte';
import { readable } from 'svelte/store';
import { vi } from 'vitest';

import ImdcCalculation from '../ImdcCalculation.svelte';

vi.mock('@mathesar/stores/table-data', () => ({
  getTabularDataStoreFromContext() {
    const cols = new Map(
      ['vendor', 'units', 'year'].map((name, i) => [
        String(i + 1),
        { column: { name } },
      ]),
    );
    return readable({
      table: {
        oid: 100,
        name: 'orders',
        schema: { database: { id: 1 }, name: readable('release_raw') },
      },
      processedColumns: readable(cols),
      displayedColumns: readable(new Map([...cols].slice(0, 2))),
      isLoading: readable(false),
      meta: {
        filtering: readable({
          sqlExpr: {
            type: 'equal',
            args: [
              { type: 'attnum', value: 3 },
              { type: 'literal', value: '2025' },
            ],
          },
        }),
        grouping: readable({ entries: [{ columnId: '1' }] }),
        searchFuzzy: readable(new Map()),
        joining: readable({ terse: () => [] }),
      },
    });
  },
}));

test('runs the edited prompt for the captured view and opens a seed review handoff', async () => {
  const execute = vi.fn(async (_url: string, options: { body: string }) => {
    const { mode } = JSON.parse(options.body) as { mode: string };
    const responses: Record<string, unknown> = {
      context: { schema: 'release_raw', table: 'orders', release_id: 'demo' },
      calculate: { rows: [{ vendor: 'Aster', total: 17 }], sql: 'SELECT ...' },
      seed: {
        proposal: { canonical_term: 'Aster' },
        review_url:
          'https://operations.example.test/review/mathesar/?draft=fixture',
      },
    };
    const data = responses[mode];
    return {
      ok: true,
      headers: { get: () => 'application/json' },
      json: async () => data,
    };
  });
  vi.stubGlobal('fetch', execute);
  render(ImdcCalculation);
  await fireEvent.click(
    screen.getByText('Local DeepSeek', { selector: 'button' }),
  );
  const field = await screen.findByLabelText('Editable prompt');
  if (!(field instanceof HTMLTextAreaElement)) {
    throw Error('Expected a prompt textarea');
  }
  expect(field.value).toContain('Hidden columns: year');
  expect(field.value).toContain('equal(year, "2025")');
  expect(field.value).toContain('Group by: vendor');
  await fireEvent.input(field, { target: { value: 'Sum units by vendor' } });
  await fireEvent.click(screen.getByRole('button', { name: 'Calculate' }));
  expect(await screen.findByText('17')).toBeVisible();
  expect(JSON.parse(execute.mock.calls[1][1].body)).toMatchObject({
    mode: 'calculate',
    prompt: 'Sum units by vendor',
    grid: {
      visible: ['vendor', 'units'],
      hidden: ['year'],
      groups: ['vendor'],
      release_id: 'demo',
    },
  });
  await fireEvent.change(screen.getByLabelText('Action'), {
    target: { value: 'seed' },
  });
  expect(field.value).toContain('Propose a terminology correction');
  await fireEvent.click(
    screen.getByRole('button', { name: 'Generate proposal' }),
  );
  expect(
    await screen.findByRole('link', { name: /review suggested change/i }),
  ).toHaveAttribute('href', expect.stringContaining('draft=fixture'));
});
