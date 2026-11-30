import { get } from 'svelte/store';

import Pagination, { tablePageSizes } from '@mathesar/utils/Pagination';

import { Filtering } from './filtering';
import { Grouping } from './grouping';
import { HiddenColumns } from './hiddenColumns';
import { Meta } from './meta';
import { Sorting } from './sorting';

test('named configurations restore grid operations and bounded page size', () => {
  const filtering = new Filtering({
    type: 'group',
    operator: 'and',
    args: [
      {
        type: 'individual',
        columnId: '2',
        conditionId: 'equal',
        value: 'Aster',
      },
    ],
  });
  const view = new Meta({
    filtering,
    summaryMeasure: 4,
    grouping: new Grouping({
      entries: [{ columnId: '3', preprocFnId: 'truncate_to_year' }],
    }),
    sorting: new Sorting([['2', 'DESCENDING']]),
    hiddenColumns: new HiddenColumns(['4']),
    pagination: new Pagination({ page: 2, size: 1000 }),
  });
  const saved = get(view.serialization);
  const recalled = Meta.fromSerialization(saved);
  expect(get(recalled.summaryMeasure)).toBe(4);
  expect(get(recalled.serialization)).toEqual(saved);
  expect(get(recalled.filtering).sqlExpr).toEqual(filtering.sqlExpr);
  expect(get(recalled.pagination).recordsRequestParams()).toEqual({
    limit: 1000,
    offset: 1000,
  });
  recalled.filtering.set(new Filtering());
  expect(get(recalled.pagination).page).toBe(1);
  view.destroy();
  recalled.destroy();
});

test('table and bookmarked page sizes stay bounded', () => {
  for (const size of tablePageSizes) {
    expect(Pagination.fromTerse([1, size]).size).toBe(size);
  }
  for (const size of [0, -1, 3000, Infinity]) {
    expect(Pagination.fromTerse([1, size]).size).toBe(500);
  }
});
