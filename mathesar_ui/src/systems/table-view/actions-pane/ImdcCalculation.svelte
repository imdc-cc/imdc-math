<script lang="ts">
  import Cookies from 'js-cookie';

  import type { SqlExpr } from '@mathesar/api/rpc/records';
  import { getTabularDataStoreFromContext } from '@mathesar/stores/table-data';
  import { Button, IndependentModal } from '@mathesar-component-library';

  type Mode = 'calculate' | 'seed' | 'mapping' | 'source';
  type Filter = { type: string; value?: unknown; args?: Filter[] };
  interface Grid {
    schema: string;
    table: string;
    release_id: string;
    visible: string[];
    hidden: string[];
    groups: string[];
    filters: Filter | null;
  }
  interface Result {
    rows?: Record<string, unknown>[];
    sql?: string;
    truncated?: boolean;
    proposal?: Record<string, string>;
    review_url?: string;
    source_row?: number;
  }

  const data = getTabularDataStoreFromContext();
  $: ({ table, meta, processedColumns, displayedColumns, isLoading } = $data);
  $: ({ filtering, grouping, joining, searchFuzzy } = meta);
  $: schemaName = table.schema.name;

  let isOpen = false;
  let busy = false;
  let error = '';
  let mode: Mode = 'calculate';
  let grid: Grid | undefined;
  let prompt = '';
  let result: Result | undefined;
  let sequence = 0;

  function namedFilter(expression: SqlExpr): Filter {
    if (expression.type === 'attnum') {
      const name = $processedColumns.get(String(expression.value))?.column.name;
      if (!name) throw Error('Refresh the grid to resolve its filter columns.');
      return { type: 'column', value: name };
    }
    if ('args' in expression)
      return { type: expression.type, args: expression.args.map(namedFilter) };
    return expression;
  }

  function describe(f: Filter): string {
    if (!f.args)
      return f.type === 'column' ? String(f.value) : JSON.stringify(f.value);
    return f.type + '(' + f.args.map(describe).join(', ') + ')';
  }

  async function request<T>(fields: Record<string, unknown>): Promise<T> {
    const response = await fetch('/api/imdc/calculation/', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'X-CSRFToken': Cookies.get('csrftoken') ?? '',
      },
      body: JSON.stringify({
        database_id: table.schema.database.id,
        table_oid: table.oid,
        ...fields,
      }),
    });
    if (!response.headers.get('content-type')?.includes('application/json')) {
      throw Error(
        'The Mathesar session or calculation service is unavailable. Reload and sign in.',
      );
    }
    const body = await response.json();
    if (!response.ok)
      throw Error(body.error || 'The calculation request failed.');
    return body as T;
  }

  function resetPrompt() {
    result = undefined;
    if (!grid) return;
    const tasks = {
      calculate:
        'Count matching records' + (grid.groups.length ? ' per group.' : '.'),
      seed: 'Propose a terminology correction. Specify the concept, delivered term and canonical term.',
      mapping:
        'Propose a staging normalization. Specify the column and how to interpret its delivered values.',
    };
    if (mode === 'source') {
      prompt = '';
      return;
    }
    prompt = [
      tasks[mode],
      'Table: ' + grid.schema + '.' + grid.table,
      'Scope: all matching rows across all pages',
      'Visible columns: ' + grid.visible.join(', '),
      'Hidden columns: ' + (grid.hidden.join(', ') || 'none'),
      'Filters: ' + (grid.filters ? describe(grid.filters) : 'none'),
      'Group by: ' + (grid.groups.join(', ') || 'none'),
    ].join('\n');
  }

  async function open() {
    const ticket = ++sequence;
    isOpen = true;
    busy = true;
    error = '';
    mode = 'calculate';
    grid = undefined;
    result = undefined;
    try {
      if (
        $searchFuzzy.size ||
        $joining.terse().length ||
        $grouping.entries.some((g) => g.preprocFnId)
      ) {
        throw Error(
          'Use a single table with ordinary column groups. Clear fuzzy search, joins and group transformations first.',
        );
      }
      const visible = [...$displayedColumns.keys()].map(
        (k) => $processedColumns.get(k)?.column.name,
      );
      if (visible.some((v) => !v))
        throw Error('Remove joined columns before calculating.');
      const hidden = [...$processedColumns]
        .filter(([k]) => !$displayedColumns.has(k))
        .map(([, c]) => c.column.name);
      const groups = $grouping.entries.map(
        (g) => $processedColumns.get(g.columnId)?.column.name,
      );
      if (groups.some((v) => !v || !visible.includes(v)))
        throw Error('Show each grouping column before calculating.');
      const filters = $filtering.sqlExpr
        ? namedFilter($filtering.sqlExpr)
        : null;
      const id = await request<Pick<Grid, 'schema' | 'table' | 'release_id'>>({
        mode: 'context',
      });
      if (ticket !== sequence) return;
      grid = {
        ...id,
        visible: visible as string[],
        hidden,
        groups: groups as string[],
        filters,
      };
      resetPrompt();
    } catch (e) {
      if (ticket === sequence)
        error = e instanceof Error ? e.message : 'Could not open this view.';
    } finally {
      if (ticket === sequence) busy = false;
    }
  }

  async function run() {
    if (!grid || busy) return;
    const ticket = ++sequence;
    busy = true;
    error = '';
    result = undefined;
    try {
      const value = await request<Result>({ mode, grid, prompt });
      if (ticket === sequence) result = value;
    } catch (e) {
      if (ticket === sequence)
        error = e instanceof Error ? e.message : 'Request failed.';
    } finally {
      if (ticket === sequence) busy = false;
    }
  }
</script>

{#if $schemaName === 'release_raw' || $schemaName === 'release_staged'}
  <Button on:click={open} disabled={$isLoading}>Local DeepSeek</Button>
{/if}
<IndependentModal
  bind:isOpen
  title="Local DeepSeek"
  size="medium"
  closeOn={['button', 'esc']}
  on:close={() => {
    sequence += 1;
  }}
>
  <div class="calculation">
    {#if grid}
      <small>{grid.schema}.{grid.table} · Release {grid.release_id}</small>
      <label
        >Action
        <select bind:value={mode} on:change={resetPrompt} disabled={busy}>
          <option value="calculate">Calculate over this view</option>
          <option value="seed">Propose a seed correction</option>
          <option value="mapping">Propose a staging rule</option>
          <option value="source">Correct a reviewed source row</option>
        </select>
      </label>
      {#if mode === 'source'}
        <label
          >Release row ID<input
            inputmode="numeric"
            bind:value={prompt}
            disabled={busy}
          /></label
        >
      {:else}
        <label
          >Editable prompt<textarea
            rows="7"
            maxlength="12000"
            bind:value={prompt}
            disabled={busy}
          /></label
        >
      {/if}
      <div>
        <Button
          appearance="primary"
          disabled={busy || !prompt.trim()}
          on:click={run}
        >
          {mode === 'source'
            ? 'Find source row'
            : mode === 'calculate'
              ? 'Calculate'
              : 'Generate proposal'}
        </Button>
      </div>
    {/if}
    <div aria-live="polite">
      {#if busy}<p>
          {grid ? 'Working on this view…' : 'Checking the release…'}
        </p>{/if}
      {#if error}<p role="alert">{error}</p>{/if}
      {#if result?.rows}
        <p>
          {result.truncated
            ? 'Showing a bounded preview of the result.'
            : result.rows.length + ' result rows'}
        </p>
        {#if result.rows.length}
          <div class="result-table">
            <table>
              <thead
                ><tr
                  >{#each Object.keys(result.rows[0]) as key}<th>{key}</th
                    >{/each}</tr
                ></thead
              >
              <tbody
                >{#each result.rows as row}<tr
                    >{#each Object.keys(result.rows[0]) as key}<td
                        >{row[key] == null
                          ? 'NULL'
                          : typeof row[key] === 'object'
                            ? JSON.stringify(row[key])
                            : row[key]}</td
                      >{/each}</tr
                  >{/each}</tbody
              >
            </table>
          </div>
        {/if}
        <details>
          <summary>Executed SQL</summary>
          <pre>{result.sql}</pre>
        </details>
      {/if}
      {#if result?.proposal}
        <dl>
          {#each Object.entries(result.proposal) as [key, value]}<dt>{key}</dt>
            <dd>{value || '—'}</dd>{/each}
        </dl>
      {/if}
      {#if result?.review_url}
        <a href={result.review_url} target="_blank" rel="noreferrer">
          {mode === 'source'
            ? 'Open source reviewer at row ' + result.source_row
            : 'Review suggested change in Operations'} ↗
        </a>
      {/if}
    </div>
  </div>
</IndependentModal>

<style>
  .calculation {
    display: grid;
    gap: 1rem;
    padding: 1rem;
    min-width: 0;
  }
  label {
    display: grid;
    gap: 0.35rem;
  }
  textarea,
  select,
  input {
    width: 100%;
    box-sizing: border-box;
    font: inherit;
  }
  textarea {
    resize: vertical;
    padding: 0.5rem;
  }
  pre {
    white-space: pre-wrap;
    overflow-wrap: anywhere;
  }
  .result-table {
    overflow: auto;
    max-height: 18rem;
  }
  table {
    border-collapse: collapse;
    width: 100%;
  }
  td,
  th {
    text-align: left;
    padding: 0.35rem 0.6rem;
    border-bottom: 1px solid var(--color-border);
  }
  details {
    margin-top: 0.75rem;
  }
  dl {
    display: grid;
    grid-template-columns: auto 1fr;
    gap: 0.3rem 0.8rem;
  }
  dd {
    margin: 0;
    overflow-wrap: anywhere;
  }
</style>
