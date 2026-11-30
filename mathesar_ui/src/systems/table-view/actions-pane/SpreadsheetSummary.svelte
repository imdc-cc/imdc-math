<script lang="ts">
  import { _ } from 'svelte-i18n';

  import { api } from '@mathesar/api/rpc';
  import { getTabularDataStoreFromContext } from '@mathesar/stores/table-data';
  import { getErrorMessage } from '@mathesar/utils/errors';
  import { Button, Dropdown } from '@mathesar-component-library';

  const tabularData = getTabularDataStoreFromContext();
  export let footer = false;
  export let totalCount: number | undefined = undefined;
  export let refreshVersion = 0;
  let open = false;
  let offsets = [0];
  const operations = { count: 'COUNT(*)', sum: 'SUM', avg: 'AVG' };

  function previousPage() {
    offsets = offsets.slice(0, -1);
  }

  function nextPage(next: number | null) {
    if (next !== null) offsets = [...offsets, next];
  }
  $: ({ table, processedColumns, meta } = $tabularData);
  $: ({ filtering, grouping, summaryMeasure } = meta);
  $: numericColumns = [...$processedColumns.values()].filter(
    (c) =>
      c.currentRolePrivileges.has('SELECT') &&
      c.abstractType.cellInfo.type === 'number',
  );
  $: params = {
    database_id: table.schema.database.id,
    table_oid: table.oid,
    ...$filtering.recordsRequestParams(),
    ...$grouping.recordsRequestParams(),
    measure: $summaryMeasure,
  };
  // A changed filter or grouping starts a fresh list of result groups.
  $: params, (offsets = [0]);
  $: offset = offsets[offsets.length - 1];
  $: needsAggregate =
    $summaryMeasure !== undefined || $grouping.entries.length > 0;
  $: result =
    (open || (footer && needsAggregate)) && refreshVersion >= 0
      ? api.records.summarize({ ...params, offset }).run()
      : undefined;

  function refreshSummary() {
    result = api.records.summarize({ ...params, offset }).run();
  }
</script>

{#if footer}
  {#if !needsAggregate}
    <div
      class="footer-summary"
      role="region"
      aria-label="Filtered table summary"
    >
      Count <strong>{totalCount ?? '—'}</strong>
    </div>
  {:else}
    <div
      class="footer-summary"
      role="region"
      aria-label="Filtered table summary"
      tabindex="0"
    >
      {#if $summaryMeasure !== undefined}<b
          >{$processedColumns.get(String($summaryMeasure))?.column.name}</b
        >{/if}
      {#await result}
        <span>{$_('loading')}</span>
      {:then data}
        {#each data?.groups ?? [] as group}
          <span class="summary-group">
            {#if group.keys.length}<b
                >{group.keys.map((key) => key ?? 'NULL').join(' / ')}</b
              >{/if}
            Count <strong>{group.count}</strong>
            {#if $summaryMeasure !== undefined}
              · Sum
              <strong>{group.sum ?? '—'}</strong>
              · Avg
              <strong
                >{group.avg?.replace(/(\.\d*?[1-9])0+$|\.0+$/, '$1') ??
                  '—'}</strong
              >
            {/if}
          </span>
        {/each}
        {#if !data?.groups.length}<span>{$_('no_records_found')}</span>{/if}
        {#if offset}<button on:click={previousPage}
            >{$_('previous_groups')}</button
          >{/if}
        {#if data?.next_offset != null}<button
            on:click={() => nextPage(data?.next_offset ?? null)}
            >{$_('next_groups')}</button
          >{/if}
      {:catch e}<span role="status">{getErrorMessage(e)}</span>{/await}
    </div>
  {/if}
{:else}
  <Dropdown bind:isOpen={open} triggerAppearance="secondary" autoReposition>
    <span slot="trigger">{$_('spreadsheet_summary')}</span>
    <div slot="content" class="summary">
      <label>
        {$_('measure_column')}
        <select aria-label={$_('measure_column')} bind:value={$summaryMeasure}>
          <option value={undefined}>{$_('count_rows_only')}</option>
          {#each numericColumns as pc (pc.id)}
            <option value={pc.column.id}>{pc.column.name}</option>
          {/each}
        </select>
      </label>
      {#if result}
        {#await result}
          <span>{$_('loading')}</span>
        {:then response}
          <table>
            <thead
              ><tr>
                {#each $grouping.entries as entry}
                  <th
                    >{$processedColumns.get(entry.columnId)?.column.name ??
                      entry.columnId}</th
                  >
                {/each}
                <th>{operations.count}</th>
                {#if $summaryMeasure !== undefined}<th>{operations.sum}</th><th
                    >{operations.avg}</th
                  >{/if}
              </tr></thead
            >
            <tbody>
              {#each response.groups as group}
                <tr>
                  {#each group.keys as key}<td>{key ?? 'NULL'}</td>{/each}
                  <td>{group.count}</td>
                  {#if $summaryMeasure !== undefined}<td>{group.sum ?? '—'}</td
                    ><td>{group.avg ?? '—'}</td>{/if}
                </tr>
              {/each}
            </tbody>
          </table>
          {#if !response.groups.length}<span>{$_('no_records_found')}</span
            >{/if}
          <div class="controls">
            {#if offset}<Button on:click={previousPage}
                >{$_('previous_groups')}</Button
              >{/if}
            {#if response.next_offset !== null}
              <Button on:click={() => nextPage(response.next_offset)}
                >{$_('next_groups')}</Button
              >
            {/if}
          </div>
        {:catch e}
          <span role="alert">{getErrorMessage(e)}</span>
        {/await}
        <Button on:click={refreshSummary}>{$_('refresh')}</Button>
      {/if}
    </div>
  </Dropdown>
{/if}

<style>
  .footer-summary {
    display: flex;
    align-items: center;
    gap: 0.75rem;
    min-width: 0;
    overflow-x: auto;
    white-space: nowrap;
    font-size: 0.85em;
    font-variant-numeric: tabular-nums;
  }
  .summary-group {
    border-inline-start: 1px solid var(--color-border);
    padding-inline-start: 0.65rem;
  }
  .summary-group b {
    margin-right: 0.45rem;
  }

  .summary {
    display: grid;
    gap: 0.6rem;
    padding: 0.75rem;
    max-height: 65vh;
    max-width: 80vw;
    overflow: auto;
  }
  table {
    border-collapse: collapse;
    font-variant-numeric: tabular-nums;
  }
  th,
  td {
    padding: 0.3rem 0.6rem;
    text-align: end;
    border-bottom: 1px solid var(--color-border-grid);
  }
  .controls {
    display: flex;
    gap: 0.5rem;
  }
</style>
