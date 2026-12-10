import { get, writable } from 'svelte/store';
import { vi } from 'vitest';

import type {
  RecordsListParams,
  RecordsResponse,
} from '@mathesar/api/rpc/records';
import Pagination from '@mathesar/utils/Pagination';

import type { ColumnsDataStore } from './columns';
import { Meta } from './meta';
import { RecordsData } from './records';
import { buildGrouping } from './utils';

type Pending = Promise<RecordsResponse> & { cancel: () => void };
const list = vi.fn<[RecordsListParams], Pending>();
vi.mock('@mathesar/api/rpc', () => ({
  api: {
    records: {
      list: (params: RecordsListParams) => ({ run: () => list(params) }),
    },
  },
}));

function page(offset: number, total: number): RecordsResponse {
  return {
    count: total,
    results: Array.from({ length: Math.min(500, total - offset) }, (_, i) => ({
      1: offset + i,
    })),
    grouping: null,
    download_links: {},
    linked_record_summaries: {},
    joined_record_summaries: {},
    record_summaries: {},
  };
}

function deferredRequest() {
  let succeed!: (response: RecordsResponse) => void;
  let fail!: (error: Error) => void;
  const request = Object.assign(
    new Promise<RecordsResponse>((resolve, reject) => {
      succeed = resolve;
      fail = reject;
    }),
    { cancel: vi.fn() },
  );
  return { resolve: succeed, reject: fail, request };
}

test('scrolls beyond 5000 in server batches, retries faults and ignores obsolete responses', async () => {
  const meta = new Meta();
  const total = 5532;
  list.mockImplementation(({ offset }: RecordsListParams) =>
    Object.assign(Promise.resolve(page(offset ?? 0, total)), {
      cancel: vi.fn(),
    }),
  );
  const records = new RecordsData({
    database: { id: 1 },
    table: { oid: 1 },
    meta,
    columnsDataStore: {
      pkColumn: writable(undefined),
    } as unknown as ColumnsDataStore,
    contextualFilters: new Map(),
  });
  await new Promise((resolve) => {
    setTimeout(resolve, 0);
  });
  expect(get(records.error)).toBeUndefined();
  expect(get(records.nextBatch)).toBe('ready');
  const fault = deferredRequest();
  list.mockReturnValueOnce(fault.request);
  const failed = records.loadNextBatch();
  await records.loadNextBatch();
  expect(list).toHaveBeenCalledTimes(2);
  fault.reject(new Error('synthetic error'));
  await failed;
  expect(get(records.nextBatch)).toBe('error');
  expect(get(records.fetchedRecordRows)).toHaveLength(500);
  for (let batch = 0; batch < 11; batch += 1) {
    // The next offset is only available after the preceding batch completes.
    // eslint-disable-next-line no-await-in-loop
    await records.loadNextBatch();
  }
  expect(get(records.nextBatch)).toBe('end');
  expect(get(records.fetchedRecordRows).map((row) => row.record['1'])).toEqual(
    Array.from({ length: total }, (_, i) => i),
  );
  expect(list.mock.calls.map(([arg]) => arg.offset)).toEqual([
    0, 500, 500, 1000, 1500, 2000, 2500, 3000, 3500, 4000, 4500, 5000, 5500,
  ]);
  await records.fetch();
  const obsolete = deferredRequest();
  list.mockReturnValueOnce(obsolete.request);
  const pending = records.loadNextBatch();
  meta.pagination.set(new Pagination({ page: 3 }));
  await new Promise((resolve) => {
    setTimeout(resolve, 0);
  });
  obsolete.resolve(page(500, total));
  await pending;
  expect(get(records.fetchedRecordRows)[0].record['1']).toBe(1000);
  expect(get(records.fetchedRecordRows)).toHaveLength(500);
  records.destroy();
  meta.destroy();
});

test('a group crossing a page boundary keeps one full count and aligned indices', () => {
  const header = { columns: [1], preproc: [] };
  const group = (key: string, indices: number[], count: number) => ({
    results_eq: { 1: key },
    result_indices: indices,
    count,
  });
  const first = buildGrouping({ ...header, groups: [group('A', [0, 1], 3)] });
  const merged = buildGrouping(
    { ...header, groups: [group('A', [0], 3), group('B', [1], 1)] },
    first,
    2,
  );
  expect(merged.groups.map((g) => [g.count, g.resultIndices])).toEqual([
    [3, [0, 1, 2]],
    [1, [3]],
  ]);
});
